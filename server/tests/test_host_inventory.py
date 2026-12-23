from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

DEPLOY = Path(__file__).parents[1] / "deploy"
SPEC = spec_from_file_location("host_inventory", DEPLOY / "host-inventory.py")
inv = module_from_spec(SPEC)
SPEC.loader.exec_module(inv)


def test_timer_inventory_matches_templates():
    templates = list((DEPLOY / "systemd").glob("bookpile-*.timer.example"))
    assert len(templates) == len(inv.TIMERS) == 9
    for template in templates:
        name = template.name.removeprefix("bookpile-").removesuffix(".timer.example")
        lines = template.read_text().splitlines()
        assert "OnCalendar=" + inv.TIMERS[name][0] in lines
        assert "Unit=bookpile-" + name + ".service" in lines
        assert "Persistent=true" in lines


@pytest.mark.skipif(not Path("/usr/bin/systemd-analyze").is_file(), reason="requires systemd")
def test_systemd_normalizes_all_checked_in_calendars():
    for expression, _ in inv.TIMERS.values():
        result = inv.query("/usr/bin/systemd-analyze", "calendar", "--iterations=1", expression)
        assert result and "Normalized form:" in result


def test_wrong_checkout_and_environment_are_detected_without_disclosure(monkeypatch, capsys):
    def show(unit, fields):
        return {"WorkingDirectory": "/PRIVATE_SENTINEL", "ExecStart":
                "{ argv[]=/usr/bin/docker compose --env-file server/.env.staging -f config ; }"}
    monkeypatch.setattr(inv, "properties", show)
    assert dict(inv.jobs("staging"))["backup environment"] == "OK"
    checks = dict(inv.jobs("production"))
    assert checks["backup environment"] == checks["backup checkout"] == "REVIEW"
    inv.report([("Scheduled jobs", checks.items())])
    assert "PRIVATE_SENTINEL" not in capsys.readouterr().out


def test_effective_timer_and_last_result_are_independent(monkeypatch):
    monkeypatch.setattr(inv, "query", lambda *args: "Normalized form: *-*-* 02:17:00")
    timer = dict(LoadState="loaded", ActiveState="active", UnitFileState="enabled",
                 Unit="bookpile-backup.service", Persistent="yes",
                 TimersCalendar="{ OnCalendar=*-*-* 02:17:00 ; next_elapse=... }")
    assert inv.unit_state(timer) == "OK"
    assert inv.unit_state(dict(timer, UnitFileState="disabled")) == "REVIEW"
    assert inv.unit_state({"LoadState": "not-found"}) == "MISSING"
    assert inv.unit_state({}) == "UNKNOWN"
    assert inv.schedule(timer, "bookpile-backup", "daily") == "OK"
    assert inv.schedule(dict(timer, Persistent="no"), "bookpile-backup", "daily") == "REVIEW"
    assert inv.schedule(timer, "other", "daily") == "REVIEW"
    monkeypatch.setattr(inv.time, "monotonic", lambda: 7200)
    job = dict(Result="success", ExecMainStatus="0", ExecMainExitTimestampMonotonic="7100000000")
    assert inv.last_run(job, 35) == "OK"
    assert inv.last_run(job, 1) == "REVIEW"
    assert inv.last_run(dict(job, Result="exit-code"), 35) == "REVIEW"
    assert inv.last_run(dict(job, ExecMainExitTimestampMonotonic="0"), 35) == "UNKNOWN"


def test_metadata_never_follows_private_file_links():
    def check(mode, owner=7):
        info = SimpleNamespace(st_mode=mode, st_uid=owner)
        return inv.metadata(SimpleNamespace(lstat=lambda: info), stat.S_ISREG, 0o600, 7)

    assert check(stat.S_IFREG | 0o600) == "OK"
    assert check(stat.S_IFLNK | 0o600) == "REVIEW"
    assert check(stat.S_IFREG | 0o644) == "REVIEW"
    assert check(stat.S_IFREG | 0o600, 8) == "REVIEW"
    for error, expected in ((PermissionError, "UNKNOWN"), (FileNotFoundError, "MISSING")):
        def fail():
            raise error("private")
        assert inv.metadata(SimpleNamespace(lstat=fail), stat.S_ISREG, 0o600, 7) == expected


def test_sudo_is_opt_in_fixed_and_noninteractive(monkeypatch):
    calls = []
    monkeypatch.setattr(inv, "query", lambda *cmd: calls.append(cmd))
    assert set(dict(inv.security(False)).values()) == {"UNKNOWN"}
    assert calls == [("/usr/bin/ss", "-H", "-lnt")]
    calls.clear()
    assert set(dict(inv.security(True)).values()) == {"UNKNOWN"}
    assert calls[1:] == [
        ("/usr/bin/sudo", "-n", "--", "/usr/sbin/sshd", "-T"),
        ("/usr/bin/sudo", "-n", "--", "/usr/bin/fail2ban-client", "status"),
        ("/usr/bin/sudo", "-n", "--", "/usr/sbin/nft", "list", "tables"),
    ]


def test_container_health_and_bindings(monkeypatch):
    monkeypatch.setattr(inv, "query", lambda *args: (
        "web|running|Up|*:80->8080/tcp, *:443->8443/tcp\n"
        "db|running|Up (healthy)|*:8888->5432/tcp\n"
        "api|running|Up (unhealthy)|8080/tcp\n"
        "email-worker|running|Up|"
    ))
    assert [state for _, state in inv.containers()] == ["REVIEW", "REVIEW", "OK", "OK", "MISSING"]
    monkeypatch.setattr(inv, "query", lambda *args: None)
    assert set(dict(inv.containers()).values()) == {"UNKNOWN"}


def test_no_diagnostics_or_dynamic_labels_escape(monkeypatch, capsys):
    marker = "PRIVATE_SENTINEL"
    def stub(cmd, **kwargs):
        assert kwargs["stdin"] == inv.subprocess.DEVNULL
        assert kwargs["capture_output"] and kwargs["timeout"] > 0
        assert not kwargs.get("shell")
        if cmd[0] == "/usr/bin/systemctl":
            raise inv.subprocess.TimeoutExpired(cmd, 8, stderr=marker.encode())
        if cmd[0] == "/usr/bin/dpkg-query":
            return SimpleNamespace(returncode=0, stdout=("install ok installed 1.2-" + marker).encode())
        return SimpleNamespace(returncode=1, stdout=marker.encode(), stderr=marker.encode())

    monkeypatch.setattr(inv.subprocess, "run", stub)
    monkeypatch.setattr(inv.os, "getuid", lambda: 7, raising=False)
    monkeypatch.setattr(inv.sys, "platform", "linux")
    monkeypatch.setattr(inv.sys, "argv", ["inventory", "--target", "staging", "--sudo"])
    monkeypatch.setattr(inv, "metadata", lambda *args: "UNKNOWN")
    assert inv.main() in (1, 2)
    result = capsys.readouterr()
    assert "docker-ce 1.2" in result.out
    assert "UNKNOWN" in result.out and marker not in result.out and not result.err


@pytest.mark.parametrize("state,code", [("OK", 0), ("UNKNOWN", 2), ("MISSING", 1), ("REVIEW", 1)])
def test_exit_status(state, code):
    assert inv.report([("Host", [("check", state)])]) == code
