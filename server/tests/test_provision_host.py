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

    def run(*args, **kwargs):
        commands.append(args)
        if args[0] == "dpkg-query":
            return "\n".join(f"{p} installed" for p in packages)
        if args[0] == "dpkg":
            return "amd64" if args[1] == "--print-architecture" else ""
        if args[0] == "id":
            return " ".join(grants)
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
                           packages=packages, active=active, grants=grants)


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
    assert all(c[1] in ("list-units", "list-unit-files") for c in m.commands)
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
        def state(*cmd):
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
