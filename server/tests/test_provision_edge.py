"""Simulated bound hosts only. Never invoke a real installer."""

import importlib.util
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

DEPLOY = Path(__file__).parents[1] / "deploy"
spec = importlib.util.spec_from_file_location("edge", DEPLOY / "provision_edge.py")
edge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edge)


class Host:
    class Blocked(Exception):
        pass


@pytest.fixture
def simulated(tmp_path, monkeypatch):
    monkeypatch.setattr(edge, "ROOT", tmp_path)
    (tmp_path / "etc/bookpile").mkdir(parents=True)
    (tmp_path / "etc/os-release").write_bytes(b"ID=ubuntu\nVERSION_CODENAME=noble\n")
    marker = tmp_path / "etc/bookpile/host-environment"
    marker.write_bytes(b"production\n")
    log = tmp_path / "var/log/bookpile/defensive-events.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"event\n")
    original = Path.lstat

    def metadata(path):
        if path == marker:
            return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=0, st_gid=0,
                                   st_nlink=1, st_size=path.stat().st_size)
        if path in marker.parents[:2]:
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
        return original(path)

    monkeypatch.setattr(Path, "lstat", metadata)
    calls = []
    monkeypatch.setattr(edge, "checked", lambda *args, **kw: calls.append(args))
    monkeypatch.setattr(edge.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    return marker, log, calls


@pytest.mark.parametrize("target", ["production", "staging"])
def test_script_guards(simulated, target):
    marker, _, _ = simulated
    marker.write_bytes((target + "\n").encode())
    for action, (script, suffix) in edge.ACTIONS.items():
        assert "<TARGET>-D6-" + suffix in (DEPLOY / script).read_text()
        edge.guard(script, "--" + action, target.upper() + "-D6-" + suffix)
        other = "production" if target == "staging" else "staging"
        with pytest.raises(edge.Refused):
            edge.guard(script, "--" + action, edge.confirmation(other, action))
    with pytest.raises(edge.Refused):
        edge.guard(edge.OBSERVE, "--enable-live", edge.confirmation(target, "enable-live"))


def test_binding_and_log_required(simulated):
    marker, log, calls = simulated
    for target, action in [("staging", "install-observe"), ("production", "disable-all")]:
        with pytest.raises(Host.Blocked):
            edge.provision_edge(Host, "apply", target, action)
    assert not calls
    log.write_bytes(b"")
    with pytest.raises(edge.Refused):
        edge.guard(edge.OBSERVE, "--install-observe", "PRODUCTION-D6-OBSERVE-INSTALL")
    marker.write_bytes(b"production ")
    with pytest.raises(edge.Refused):
        edge.binding()


@pytest.mark.parametrize("action", edge.ACTIONS)
def test_dispatch(simulated, action, monkeypatch):
    _, _, calls = simulated
    for mode in ("plan", "inspect"):
        edge.provision_edge(Host, mode, "production", action)
    assert not any("--confirm" in call for call in calls)
    token = edge.confirmation("production", action)
    if action in edge.BLOCKING:
        assert calls[-1][-1] == "--check"
        monkeypatch.setattr("builtins.input", lambda _: token)
        with pytest.raises(Host.Blocked):
            edge.provision_edge(Host, "apply", "production", action)
        assert not any("--confirm" in call for call in calls)
    answers = iter(["OBSERVED", token] if action in edge.BLOCKING else [token])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    edge.provision_edge(Host, "apply", "production", action)
    script = str(DEPLOY / edge.ACTIONS[action][0])
    assert [c for c in calls if "--confirm" in c] == [
        ("/bin/bash", script, "--" + action, "--confirm", token)]
    assert calls[-1][-1] == ("--check-disabled" if action.endswith("-disabled") else "--check")


@pytest.mark.parametrize("code,data", [(1, b""), (0, b"private")])
def test_ipv6_fails_closed(monkeypatch, code, data):
    monkeypatch.setattr(edge.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=code, stdout=data))
    with pytest.raises(edge.Refused) as exc:
        edge.checked("ip", empty=True)
    assert "private" not in str(exc.value)


def test_checks_and_emergency_disables_remain_independent():
    for script, skip in [(edge.OBSERVE, "--check|--provenance-check|--disable-observe"),
                         (edge.ENFORCE, "--check|--check-disabled|--disable-*")]:
        source = (DEPLOY / script).read_text()
        assert source.index(skip + ") ;;") < source.index("provision_edge.py") < source.index("trap ")
        assert "Unable to verify IPv6 state." in source
