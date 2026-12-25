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
    expressions = {calendar for calendar, _ in inv.TIMERS.values()}
    expressions.update(inv.expected_calendar(target, key)
                       for target in ("staging", "production") for key in inv.TIMERS)
    for expression in expressions:
        result = inv.query("/usr/bin/systemd-analyze", "calendar", "--iterations=1", expression)
        assert result and "Normalized form:" in result
        first = inv.next_slot(expression, 1767225601)
        assert first and first == inv.next_slot(expression, 1767225602)
        assert first != inv.next_slot(expression, 1767398401)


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
    assert calls == [("/usr/bin/ss", "-H", "-lnt"),
                     ("ip", "-6", "-o", "address", "show", "scope", "global")]
    calls.clear()
    assert set(dict(inv.security(True)).values()) == {"UNKNOWN"}
    assert calls[2:] == [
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


@pytest.mark.parametrize("state,code", [
    ("OK", 0), ("UNKNOWN", 2), ("PENDING", 2), ("MISSING", 1), ("REVIEW", 1),
])
def test_exit_status(state, code):
    assert inv.report([("Host", [("check", state)])]) == code


def test_monitoring_only_escalates_fixed_metadata_queries(monkeypatch, capsys):
    calls = []
    responses = iter(["8180:0:0", "81a4:0:0", "a180:0:0", "8180:0:7", "PRIVATE_SENTINEL"] + ["8180:0:0"] * 7)

    def query(*args):
        calls.append(args)
        return next(responses)

    monkeypatch.setattr(inv, "query", query)
    monkeypatch.setattr(inv, "metadata", lambda *args: "UNKNOWN")
    assert set(dict(inv.monitoring(False)).values()) == {"UNKNOWN"}
    assert not calls
    checks = list(inv.monitoring(True))
    assert [state for _, state in checks] == ["OK", "REVIEW", "REVIEW", "REVIEW", "UNKNOWN"] + ["OK"] * 7
    assert calls == [
        ("/usr/bin/sudo", "-n", "--", "/usr/bin/stat", "--format=%f:%u:%g", "--",
         "/etc/bookpile/healthchecks-" + key + ".curl")
        for key in inv.MONITORS
    ] + [("/usr/bin/sudo", "-n", "--", "/usr/bin/stat", "--format=%f:%u:%g", "--",
          "/etc/bookpile/raw-evidence-hmac.key")]
    inv.report([("Files", checks)])
    assert "PRIVATE_SENTINEL" not in capsys.readouterr().out
    monkeypatch.setattr(inv, "metadata", lambda *args: "OK")
    assert set(dict(inv.monitoring(True)).values()) == {"OK"}


def test_failed_instances_are_counted_without_identifiers(monkeypatch, capsys):
    def query(*args):
        assert args[-1] == "bookpile-*" and "--failed" in args
        return "bookpile-console-evidence@PRIVATE.service loaded failed\nbookpile-backup.service failed"

    monkeypatch.setattr(inv, "query", query)
    monkeypatch.setattr(inv, "properties", lambda *args: {})
    assert inv.report([("Host", inv.system_checks())]) == 1
    output = capsys.readouterr().out
    assert "failed BOOKPILE units (2)" in output and "PRIVATE" not in output
    monkeypatch.setattr(inv, "query", lambda *args: None)
    assert next(inv.system_checks())[1] == "UNKNOWN"


def test_apt_timers_need_matching_service_and_next_run(monkeypatch):
    settings = dict(LoadState="loaded", ActiveState="active", UnitFileState="enabled",
                    NextElapseUSecRealtime="Thu 2026-12-24 06:57:00 UTC")
    monkeypatch.setattr(inv, "query", lambda *args: "")
    monkeypatch.setattr(inv, "properties", lambda unit, fields:
                        {"Unit": unit.replace(".timer", ".service"), **settings})
    assert list(dict(inv.system_checks()).values()) == ["OK", "OK", "OK"]
    for changes, expected in [
        ({"UnitFileState": "disabled"}, "REVIEW"), ({"Unit": "other.service"}, "REVIEW"),
        ({"NextElapseUSecRealtime": "n/a"}, "REVIEW"), ({"NextElapseUSecRealtime": ""}, "UNKNOWN"),
        ({"LoadState": "not-found"}, "MISSING"),
    ]:
        with monkeypatch.context() as patch:
            for key, value in changes.items():
                patch.setitem(settings, key, value)
            assert list(dict(inv.system_checks()).values())[1:] == [expected, expected]


def test_pending_requires_a_healthy_timer_before_first_slot(monkeypatch):
    timer = dict(LoadState="loaded", ActiveState="active", UnitFileState="enabled",
                 LastTriggerUSecMonotonic="0")
    job = dict(LoadState="loaded", ActiveState="inactive", Result="success",
               ExecMainStatus="0", ExecMainExitTimestampMonotonic="0")
    monkeypatch.setattr(inv, "properties", lambda unit, _: timer if unit.endswith(".timer") else job)
    monkeypatch.setattr(inv, "schedule", lambda *args: "OK")
    monkeypatch.setattr(inv.time, "time", lambda: 2000)
    monkeypatch.setattr(inv.time, "CLOCK_BOOTTIME", 7, raising=False)
    monkeypatch.setattr(inv.time, "clock_gettime", lambda _: 100, raising=False)
    slots = {1900: "tomorrow", 2000: "tomorrow"}
    monkeypatch.setattr(inv, "next_slot", lambda calendar, base: slots[base])

    def recent():
        return dict(inv.jobs("staging"))["backup recent success"]

    assert recent() == "PENDING"
    slots[1900] = "earlier"
    assert recent() == "UNKNOWN"
    slots[1900] = slots[2000] = None
    assert recent() == "UNKNOWN"
    slots[1900] = slots[2000] = "tomorrow"
    for target, key, value, expected in [
        (timer, "LastTriggerUSecMonotonic", "900", "UNKNOWN"),
        (timer, "UnitFileState", "disabled", "UNKNOWN"),
        (job, "Result", "exit-code", "REVIEW"),
        (job, "LoadState", "not-found", "MISSING"),
        (job, "ActiveState", "activating", "UNKNOWN"),
    ]:
        with monkeypatch.context() as patch:
            patch.setitem(target, key, value)
            assert recent() == expected


def test_generated_schedules_and_monitor_names_match_inventory():
    spec = spec_from_file_location("components", DEPLOY / "provision_host.py")
    installer = module_from_spec(spec)
    spec.loader.exec_module(installer)
    assert set(installer.JOBS) == set(inv.TIMERS)
    assert {p.name for p in DEPLOY.glob("healthchecks-*.curl.example")} == {
        "healthchecks-" + key + ".curl.example" for key in inv.MONITORS}
    for target in ("staging", "production"):
        files = {path: data.decode() for path, _, data in
                 installer.components(target, SimpleNamespace(name="operator"))}
        for job in inv.TIMERS:
            base = "etc/systemd/system/bookpile-" + job
            timer = files[base + ".timer"].splitlines()
            assert "OnCalendar=" + inv.expected_calendar(target, job) in timer
            assert "Unit=bookpile-" + job + ".service" in timer
            assert "Persistent=true" in timer
            assert base + ".service" in files
            if job in installer.PING_JOBS:
                assert "ExecStartPost=" in files[base + ".service.d/10-healthchecks.conf"]

@pytest.mark.parametrize("output,expected", [("", "OK"), (None, "UNKNOWN"), ("PRIVATE_SENTINEL", "REVIEW")])
def test_global_ipv6_is_reported_without_addresses(monkeypatch, output, expected):
    monkeypatch.setattr(inv, "query", lambda *cmd: output if cmd[0] == "ip" else None)
    rows = dict(inv.security(False))
    assert rows["no global IPv6 address"] == expected
    assert "PRIVATE_SENTINEL" not in str(rows)
