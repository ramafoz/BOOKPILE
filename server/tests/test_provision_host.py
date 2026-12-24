"""Foundation tests use synthetic files and command results, never host packages."""

from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

DEPLOY = Path(__file__).parents[1] / "deploy"
SPEC = spec_from_file_location("provision_host", DEPLOY / "provision_host.py")
host = module_from_spec(SPEC)
SPEC.loader.exec_module(host)


def entry(mode=0o755, uid=0, gid=0, kind=stat.S_IFDIR, size=0):
    return SimpleNamespace(st_mode=kind | mode, st_uid=uid, st_gid=gid,
                           st_size=size, st_nlink=1)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    user = host.Operator("operator", tmp_path / "home/operator", 1000, 1000)
    files = {tmp_path / key: entry() for key in
             ("etc", "home", "opt", "run", "var", "var/log", "var/lib", "etc/tmpfiles.d",
              "etc/apt", "etc/apt/sources.list.d")}
    files[user.home] = entry(0o750, 1000, 1000)
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/os-release").write_text("ID=ubuntu\nVERSION_CODENAME=noble\n")
    packages = {"dpkg"}
    grants = set()
    commands = []
    writes = []
    active = set()
    groups = ["root:x:0:"]

    def run(*args, **kwargs):
        commands.append(args)
        if args[0] == "dpkg-query":
            return "\n".join(f"{p} installed" for p in packages)
        if args[0] == "dpkg":
            return "amd64" if args[1] == "--print-architecture" else ""
        if args[0] == "id":
            return " ".join(grants)
        if args == ("getent", "passwd"):
            return "root:x:0:0::/root:/bin/bash"
        if args == ("getent", "group"):
            return "\n".join(groups)
        if args[0] == "getent":
            return ""
        if args[:2] in (("systemctl", "list-units"), ("systemctl", "list-unit-files")):
            return ""
        if args[:2] == ("systemctl", "is-enabled"):
            return "enabled" if args[-1] in active else "disabled"
        if args[:2] == ("systemctl", "is-active"):
            return "active" if args[-1] in active else "inactive"
        if args[0] == "/usr/bin/docker":
            return "fixture"
        writes.append(args[0])
        if args[0] == "apt-get":
            if "-y" in args:
                packages.update(args[args.index("install") + 1:])
        elif args[0] == "curl":
            return "-----BEGIN PGP PUBLIC KEY BLOCK-----\nfixture"
        elif args[:2] == ("systemctl", "enable"):
            active.add(args[-1])
        elif args[0] == "groupadd":
            assert args[1:] == ("--gid", "10001", "bookpile-console-evidence")
            groups.append("bookpile-console-evidence:x:10001:")
        elif args[0] == "usermod":
            grants.add("docker")
        else:
            pytest.fail("unexpected command")
        return ""

    def create(path, mode, content):
        assert path.is_relative_to(tmp_path) and path not in files
        writes.append("CREATE")
        files[path] = entry(mode, kind=stat.S_IFREG, size=len(content))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    execute = host.execute

    def apply(step):
        if step.kind == "MKDIR":
            path, mode, uid, gid = step.args
            assert path.is_relative_to(tmp_path) and path not in files
            path.mkdir(parents=True, exist_ok=True)
            files[path] = entry(mode, uid, gid)
            writes.append("MKDIR")
        else:
            execute(step)

    monkeypatch.setattr(host, "ROOT", tmp_path)
    monkeypatch.setattr(host, "info", files.get)
    monkeypatch.setattr(host, "run", run)
    monkeypatch.setattr(host, "execute", apply)
    monkeypatch.setattr(host, "create_file", create)
    monkeypatch.setattr(host.socket, "gethostname", lambda: "fixture")
    monkeypatch.setattr(host.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    return SimpleNamespace(user=user, files=files, writes=writes, commands=commands,
                           packages=packages, active=active, grants=grants, groups=groups)


@pytest.mark.parametrize("target", ["production", "staging"])
def test_preview_install_verify_repeat(machine, target, monkeypatch, capsys):
    m = machine
    answers = iter(["fixture", "PROVISION " + target.upper()])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    for mode in ("inspect", "plan"):
        host.provision(mode, target, m.user)
    assert not m.writes
    host.provision("apply", target, m.user)
    assert (host.ROOT / host.MARKER).read_bytes() == (target + "\n").encode()
    assert m.files[host.ROOT / host.MARKER].st_mode == stat.S_IFREG | 0o600
    root = m.user.home / "b" if target == "staging" else host.ROOT / "opt/bookpile"
    assert m.files[root].st_uid == 1000
    assert m.files[host.ROOT / "var/log/bookpile"].st_uid == 10001
    templates = host.ROOT / "etc/bookpile/templates"
    assert (templates / (".env." + target + ".example")).is_file()
    assert all(p.name.endswith(".example") for p in templates.iterdir())
    assert m.grants == {"docker"}
    assert m.active == {"docker", "unattended-upgrades"}
    assert all("--no-remove" in cmd and "--no-upgrade" in cmd
               for cmd in m.commands if cmd[0] == "apt-get" and "install" in cmd)
    m.writes.clear()
    host.provision("apply", target, m.user)
    assert not m.writes
    with pytest.raises(host.Blocked, match="marker"):
        host.provision("apply", "production" if target == "staging" else "staging", m.user)
    assert not m.writes
    assert "BEGIN PGP" not in capsys.readouterr().out


@pytest.mark.parametrize("file", [host.KEY, host.SOURCE, "var/lib/docker", "etc/bookpile",
                                  "var/log/bookpile", "opt/bookpile", "etc/tmpfiles.d"])
def test_unexpected_paths_block_before_writes(machine, file):
    machine.files[host.ROOT / file] = entry(kind=stat.S_IFLNK)
    with pytest.raises(host.Blocked):
        host.provision("apply", "production", machine.user)
    assert not machine.writes


@pytest.mark.parametrize("answers", [["wrong"], ["fixture", "PROVISION STAGING"]])
def test_first_binding_requires_host_and_target(machine, answers, monkeypatch):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    with pytest.raises(host.Blocked, match="not confirmed"):
        host.provision("apply", "production", machine.user)
    assert not machine.writes


def test_recheck_before_apply(machine, monkeypatch):
    def answer(prompt):
        if "hostname" in prompt:
            return "fixture"
        machine.files[host.ROOT / "var/log/bookpile"] = entry(0o700, 10001, 10001)
        return "PROVISION PRODUCTION"

    monkeypatch.setattr("builtins.input", answer)
    with pytest.raises(host.Blocked, match="plan changed"):
        host.provision("apply", "production", machine.user)
    assert not machine.writes


def test_existing_docker_is_not_reconfigured(machine):
    m = machine
    m.packages.update(host.BASE + host.DOCKER)
    m.active.update(("docker", "unattended-upgrades"))
    with pytest.raises(host.Blocked, match="access"):
        host.provision("apply", "staging", m.user)
    m.grants.add("docker")
    assert all(step.kind == "KEEP" for step in host.package_steps(m.user))
    m.active.remove("docker")
    with pytest.raises(host.Blocked, match="service"):
        host.provision("apply", "staging", m.user)
    assert not m.writes


@pytest.mark.parametrize("package", ["docker-ce", "docker.io", "runc"])
def test_conflicting_or_partial_install_is_preserved(machine, package):
    machine.packages.add(package)
    with pytest.raises(host.Blocked):
        host.provision("apply", "production", machine.user)
    assert not machine.writes


def test_dependency_upgrade_is_blocked(monkeypatch):
    calls = []

    def run(*cmd):
        calls.append(cmd)
        return "Inst existing [1] (2 Ubuntu)"

    monkeypatch.setattr(host, "run", run)
    with pytest.raises(host.Blocked, match="APT"):
        host.execute(host.Step("INSTALL", "base packages", ("git",)))
    assert not any("-y" in cmd for cmd in calls)


def test_interrupted_install_preserves_existing_marker_and_key(machine, monkeypatch):
    execute = host.execute

    def interrupt(step):
        execute(step)
        if step.kind == "REPOSITORY":
            raise OSError("interrupted")

    answers = iter(["fixture", "PROVISION PRODUCTION"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    monkeypatch.setattr(host, "execute", interrupt)
    with pytest.raises(OSError):
        host.provision("apply", "production", machine.user)
    machine.writes.clear()
    with pytest.raises(host.Blocked, match="existing Docker"):
        host.provision("apply", "production", machine.user)
    assert not machine.writes
    assert (host.ROOT / host.MARKER).read_bytes() == b"production\n"


def test_concurrent_file_creation_never_truncates(tmp_path):
    destination = tmp_path / "existing"
    destination.write_bytes(b"fixture")
    with pytest.raises(FileExistsError):
        host.create_file(destination, 0o600, b"replacement")
    assert destination.read_bytes() == b"fixture"


def test_failed_postcheck_does_not_report_success(machine, monkeypatch, capsys):
    answers = iter(["fixture", "PROVISION STAGING"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    execute = host.execute
    monkeypatch.setattr(host, "execute", lambda step: None if step.kind == "GRANT" else execute(step))
    with pytest.raises(host.Blocked):
        host.provision("apply", "staging", machine.user)
    assert "Foundation verified" not in capsys.readouterr().out


@pytest.mark.skipif(os.name != "posix", reason="POSIX descriptor permissions")
def test_real_exclusive_creation_in_disposable_directory(tmp_path):
    dest = tmp_path / "private"
    host.execute(host.Step("MKDIR", "fixture", (dest, 0o700, os.getuid(), os.getgid())))
    marker = dest / "marker"
    host.create_file(marker, 0o600, b"staging\n")
    assert stat.S_IMODE(dest.stat().st_mode) == 0o700
    assert stat.S_IMODE(marker.stat().st_mode) == 0o600
    assert marker.read_bytes() == b"staging\n"
    link = dest / "link"
    link.symlink_to(marker)
    with pytest.raises(FileExistsError):
        host.create_file(link, 0o600, b"production\n")
    assert marker.read_bytes() == b"staging\n"


def test_private_configuration_is_never_read_or_replaced(machine, monkeypatch):
    root = machine.user.home / "b"
    machine.files[root] = machine.files[root / "server"] = entry(0o750, 1000, 1000)
    private = root / "server/.env.staging"
    machine.files[private] = entry(0o600, 1000, 1000, stat.S_IFREG)
    steps = host.plan("staging", machine.user)
    assert not any(private in step.args for step in steps)
    machine.files[root / "server/.env.production"] = machine.files[private]
    with pytest.raises(host.Blocked, match="opposite"):
        host.plan("staging", machine.user)
    assert not machine.writes


def foundation(m, target, monkeypatch):
    for name in ("usr", "usr/local", "etc/systemd", "etc/systemd/system"):
        m.files[host.ROOT / name] = entry()
    replies = iter(["fixture", "PROVISION " + target.upper(), "COMPONENTS " + target.upper()])
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    host.provision("apply", target, m.user)
    m.writes.clear()
    m.commands.clear()


@pytest.mark.parametrize("target", ["production", "staging"])
def test_components_simulation_and_repeat(machine, target, monkeypatch):
    m = machine
    foundation(m, target, monkeypatch)
    for mode in ("inspect", "plan"):
        host.provision(mode, target, m.user, "components")
    assert not m.writes
    host.provision("apply", target, m.user, "components")
    assert m.writes.count("CREATE") == 35
    assert all(c[0] == "getent" or c[1] in ("list-units", "list-unit-files") for c in m.commands)
    m.writes.clear()
    host.provision("apply", target, m.user, "components")
    assert not m.writes
    checkout = "/home/operator/b" if target == "staging" else "/opt/bookpile"
    other = ".env.production" if target == "staging" else ".env.staging"
    backup = ".env.staging.backup" if target == "staging" else ".env.backup"
    for path, mode, content in host.components(target, m.user):
        dest = host.ROOT / path
        assert m.files[dest].st_mode == stat.S_IFREG | mode
        text = dest.read_text()
        assert other not in text and "/home/bookpileadmin/" not in text
        assert "\r" not in content.decode()
        if path.endswith(".py") or text.startswith("#!/usr/bin/env python"):
            compile(text, path, "exec")
        if path.endswith(".service"):
            assert len([line for line in text.splitlines() if line.startswith("ExecStart=")]) == 1
        if "WorkingDirectory=" in text:
            assert "WorkingDirectory=" + checkout + "\n" in text
        if path.endswith(("backup.service", "backup-check.service")):
            assert f"Environment=BOOKPILE_BACKUP_ENV_FILE={checkout}/server/{backup}" in text.splitlines()
        if path.endswith(("maintenance.service", "operations-check.service", "deep-check.service")):
            assert f"BOOKPILE_RUNTIME_ENV_FILE={checkout}/server/.env.{target}.runtime" in text
        if path.endswith("bookpile-admin-audit-verifier"):
            assert checkout in text and f"server/.env.{target}" in text
        if path.endswith("bookpile-defensive-metrics"):
            assert f"server/.env.{target}" in text


@pytest.mark.parametrize("conflict", ["missing", "wrong", "parent", "file", "override",
                                      "active", "enabled", "confirmation"])
def test_components_block_before_first_write(machine, monkeypatch, capsys, conflict):
    m = machine
    foundation(m, "production", monkeypatch)
    marker = host.ROOT / host.MARKER
    if conflict == "missing":
        del m.files[marker]
    elif conflict == "wrong":
        marker.write_bytes(b"staging\n")
    elif conflict == "parent":
        m.files[host.ROOT / "usr/local/libexec"] = entry(kind=stat.S_IFLNK)
    elif conflict == "file":
        dest = host.ROOT / "etc/systemd/journald.conf.d/60-bookpile-retention.conf"
        dest.parent.mkdir(parents=True)
        dest.write_text("PRIVATE_SENTINEL")
        m.files[dest] = entry(0o644, kind=stat.S_IFREG, size=16)
    elif conflict == "override":
        dest = host.ROOT / "etc/systemd/system/bookpile-maintenance.service.d"
        dest.mkdir(parents=True)
        m.files[dest] = entry()
        (dest / "custom.conf").write_text("PRIVATE_SENTINEL")
    elif conflict in ("active", "enabled"):
        original = host.run

        def state(*cmd):
            if cmd[0] == "getent":
                return original(*cmd)
            if cmd[1] == "list-units":
                return "PRIVATE_SENTINEL active" if conflict == "active" else ""
            return "bookpile-backup.timer enabled enabled"
        monkeypatch.setattr(host, "run", state)
    else:
        monkeypatch.setattr("builtins.input", lambda _: "COMPONENTS STAGING")
    with pytest.raises(host.Blocked) as error:
        host.provision("apply", "production", m.user, "components")
    assert not m.writes
    assert "PRIVATE_SENTINEL" not in str(error.value) + capsys.readouterr().out


def test_component_retry_preserves_installed_files(machine, monkeypatch):
    m = machine
    foundation(m, "staging", monkeypatch)
    execute = host.execute

    def interrupt(step):
        if step.label.endswith("backup.timer"):
            raise OSError("interrupted")
        execute(step)

    monkeypatch.setattr(host, "execute", interrupt)
    with pytest.raises(OSError):
        host.provision("apply", "staging", m.user, "components")
    monkeypatch.setattr(host, "execute", execute)
    monkeypatch.setattr("builtins.input", lambda _: "COMPONENTS STAGING")
    host.provision("apply", "staging", m.user, "components")
    assert m.writes.count("CREATE") == 35


@pytest.mark.parametrize("bad", ["other:x:10001:", "bookpile-console-evidence:x:20000:",
                                 "bookpile-console-evidence:x:10001:member", "primary"])
def test_console_group_conflict_preserves_host(machine, monkeypatch, bad):
    original = host.run
    if bad == "primary":
        def lookup(*args, **kwargs):
            if args == ("getent", "passwd"):
                return "member:x:1234:10001::/home/member:/bin/bash"
            return original(*args, **kwargs)
        monkeypatch.setattr(host, "run", lookup)
    else:
        machine.groups.append(bad)
    with pytest.raises(host.Blocked):
        host.provision("apply", "production", machine.user)
    assert not machine.writes


ACT = spec_from_file_location("activate_host", DEPLOY / "activate_host.py")
activation = module_from_spec(ACT)
ACT.loader.exec_module(activation)


@pytest.fixture(params=["staging", "production"])
def deployed(machine, monkeypatch, request):
    m = machine
    m.target = request.param
    foundation(m, m.target, monkeypatch)
    host.provision("apply", m.target, m.user, "components")
    assert m.groups.count("bookpile-console-evidence:x:10001:") == 1
    assert (host.ROOT / "etc/tmpfiles.d/bookpile-console-evidence.conf").read_bytes() == (
        b"d /run/bookpile-console-evidence 0755 root root -\n")
    root = m.user.home / "b" if m.target == "staging" else host.ROOT / "opt/bookpile"
    server = root / "server"
    server.mkdir(parents=True)
    m.files[server] = entry(0o750, 1000, 1000)
    manifest = server / "compose.production.yaml"
    manifest.write_bytes((host.SERVER / "compose.production.yaml").read_bytes())
    m.files[manifest] = entry(0o644, 1000, 1000, stat.S_IFREG)
    for name in (m.target, m.target + ".runtime", "staging.backup" if m.target == "staging"
                 else "backup", "admin-audit", "admin-audit-verifier", "admin-audit-retention",
                 "database-roles"):
        m.files[server / (".env." + name)] = entry(0o600, 1000, 1000, stat.S_IFREG, 100)
    for name in activation.INVENTORY["MONITORS"]:
        path = host.ROOT / "etc/bookpile" / ("healthchecks-" + name + ".curl")
        m.files[path] = entry(0o600, kind=stat.S_IFREG, size=32)
    m.files[host.ROOT / "etc/bookpile/raw-evidence-hmac.key"] = entry(0o600, kind=stat.S_IFREG, size=32)
    m.files[host.ROOT / "run/bookpile-admin-audit/audit.sock"] = entry(0o600, 10001, 10001, stat.S_IFSOCK)
    m.socket = host.ROOT / "run/bookpile-console-evidence/evidence.sock"
    m.enabled = set()
    m.active.clear()
    m.writes.clear()
    m.calls = []
    m.problem = None
    original = host.run

    def run(*cmd, **kwargs):
        if cmd[0] == "getent":
            return original(*cmd, **kwargs)
        if cmd[0] == "/usr/sbin/runuser":
            assert cmd[-2:] == ("config", "--images")
            assert str(server / (".env." + m.target)) in cmd
            return "fixture:1\nbackup:1"
        if cmd[:2] == activation.DOCKER:
            if cmd[2:4] == ("image", "inspect"):
                if m.problem == "images":
                    raise host.Blocked("missing image")
                return "id"
            assert cmd[2] == "inspect"
            if "config_files" in cmd[4]:
                return "\n".join(["other" if m.problem == "checkout" else str(manifest)] * 5)
            if ".Mounts" in cmd[4]:
                return ("" if m.problem == "mount" else
                        "/run/bookpile-console-evidence /run/bookpile-console-evidence false")
            return "127.0.0.1:8100/health/ready"
        assert cmd[0] == "systemctl"
        unit = cmd[-1]
        if cmd[1] == "show":
            base = "/etc/systemd/system/" + unit.replace("@probe.service", "@.service")
            drop = ""
            if unit.endswith(".service") and unit[9:-8] in host.PING_JOBS:
                drop = base + ".d/10-healthchecks.conf"
            if m.problem == "override":
                drop = "PRIVATE_SENTINEL"
            calendar = ""
            if unit.endswith(".timer"):
                calendar = activation.INVENTORY["expected_calendar"](m.target, unit[9:-6])
            if m.problem == "calendar":
                calendar = "unexpected"
            running = m.problem in ("busy", "orphan", "waiting") and "bookpile-backup.timer" in m.active
            busy_timer = running and unit == "bookpile-backup.timer"
            status = "active" if unit in m.active else "inactive"
            if running and unit == "bookpile-backup.service" and m.problem != "orphan":
                status = "activating"
            substate = "running" if busy_timer and m.problem != "waiting" else "waiting"
            return "\n".join(("TimersCalendar={ OnCalendar=" + calendar + " ; }", "LoadState=loaded", "FragmentPath=" + base, "DropInPaths=" + drop,
                              "NeedDaemonReload=no", "Persistent=yes", "SubState=" + substate,
                              "NextElapseUSecRealtime=" + ("infinity" if busy_timer else "soon"),
                              "Unit=" + unit.replace(".timer", ".service"),
                              "ActiveState=" + status,
                              "UnitFileState=" + ("enabled" if unit in m.enabled else "disabled")))
        m.calls.append(cmd[1:])
        if cmd[1] == "daemon-reload":
            return ""
        assert unit.endswith((".timer", ".socket"))
        if cmd[-2] == "enable":
            assert unit not in m.enabled
            m.enabled.add(unit)
        elif cmd[1] == "start":
            if unit == m.problem:
                raise host.Blocked("interrupted")
            assert unit in m.enabled and unit not in m.active
            m.active.add(unit)
            if unit == activation.SOCKET and m.problem != "socket":
                m.files[m.socket] = entry(0o660, 0, 10001, stat.S_IFSOCK)
        else:
            pytest.fail("unexpected action")
        return ""

    monkeypatch.setattr(host, "run", run)
    monkeypatch.setitem(activation.INVENTORY["schedule"].__globals__, "query",
                        lambda *args: "Normalized form: " + args[-1])
    monkeypatch.setitem(activation.INVENTORY, "containers",
                        lambda: [("api", "REVIEW" if m.problem == "api" else "OK")])
    monkeypatch.setattr("builtins.input", lambda _: "ACTIVATE " + m.target.upper())
    m.activate = lambda mode: activation.activate(host, mode, m.target, m.user)
    return m


def test_activation_recovery_and_repeat(deployed, capsys):
    m = deployed
    m.activate("inspect")
    m.activate("plan")
    assert not m.calls and not m.writes
    m.problem = "bookpile-maintenance.timer"
    with pytest.raises(host.Blocked, match="interrupted"):
        m.activate("apply")
    assert m.problem in m.enabled - m.active and activation.SOCKET in m.active
    assert m.writes == ["CREATE"]
    m.problem = None
    m.activate("apply")
    assert len(m.active) == 10 and m.active == m.enabled
    m.calls.clear()
    m.activate("apply")
    assert not m.calls and m.writes == ["CREATE"]
    assert "Check scheduled results separately" in capsys.readouterr().out


@pytest.mark.parametrize("problem", ["api", "images", "mount", "override", "existing", "calendar", "checkout",
                                     "confirmation", "monitor", "key", "changed"])
def test_activation_refuses_before_mutation(deployed, problem, monkeypatch, capsys):
    m = deployed
    m.problem = problem
    if problem == "existing":
        m.enabled.add("bookpile-backup.timer")
    if problem == "confirmation":
        monkeypatch.setattr("builtins.input", lambda _: "PROVISION " + m.target.upper())
    if problem == "monitor":
        del m.files[host.ROOT / "etc/bookpile/healthchecks-defensive-warning-open.curl"]
    if problem == "key":
        m.files[host.ROOT / "etc/bookpile/raw-evidence-hmac.key"].st_size = 0
    if problem == "changed":
        def change(_):
            m.problem = "api"
            return "ACTIVATE " + m.target.upper()
        monkeypatch.setattr("builtins.input", change)
    with pytest.raises(host.Blocked) as error:
        m.activate("apply")
    assert not m.calls and not m.writes
    assert "PRIVATE_SENTINEL" not in str(error.value) + capsys.readouterr().out


def test_bad_console_socket_stops_before_timers(deployed):
    deployed.problem = "socket"
    with pytest.raises(host.Blocked, match="evidence.sock"):
        deployed.activate("apply")
    assert deployed.enabled == {activation.SOCKET}


def test_first_binding_cannot_adopt_existing_checkout(machine):
    m = machine
    checkout = m.user.home / "b"
    m.files[checkout] = m.files[checkout / "server"] = entry(0o750, 1000, 1000)
    with pytest.raises(host.Blocked, match="adoption"):
        host.provision("apply", "staging", m.user)
    assert not m.writes


def test_existing_group_is_kept_and_unsafe_runtime_preserved(machine):
    m = machine
    m.groups.append("bookpile-console-evidence:x:10001:")
    assert host.evidence_group().kind == "KEEP"
    m.files[host.ROOT / "run/bookpile-console-evidence"] = entry(0o777)
    with pytest.raises(host.Blocked, match="console runtime"):
        host.provision("apply", "staging", m.user)
    assert not m.writes


def test_resume_during_running_backup(deployed):
    m = deployed
    m.problem = "bookpile-maintenance.timer"
    with pytest.raises(host.Blocked, match="interrupted"):
        m.activate("apply")
    assert "bookpile-backup.timer" in m.active
    m.problem = "busy"
    m.activate("apply")
    assert len(m.active) == 10 and m.calls.count(("start", "bookpile-backup.timer")) == 1
    for m.problem in ("orphan", "waiting"):
        with pytest.raises(host.Blocked, match="schedule"):
            m.activate("inspect")
