"""Synthetic Ubuntu layout and sshd/systemd responses. Never contact an SSH host."""

from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace

import pytest


def module(name):
    spec = spec_from_file_location(name, Path(__file__).parents[1] / "deploy" / (name + ".py"))
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


host = module("provision_host")
ssh = module("provision_ssh")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    etc = tmp_path / "etc"
    snippets = etc / "ssh/sshd_config.d"
    snippets.mkdir(parents=True)
    (etc / "bookpile").mkdir()
    (etc / "default").mkdir()
    (etc / "default/ssh").write_text("SSHD_OPTS=\n")
    (etc / "os-release").write_text("ID=ubuntu\nVERSION_CODENAME=noble\n")
    config = etc / "ssh/sshd_config"
    config.write_text("Include /etc/ssh/sshd_config.d/*.conf\nUsePAM yes\n")
    (snippets / "50-cloud-init.conf").write_text("PasswordAuthentication yes\n")
    m = SimpleNamespace(policy=snippets / ssh.DROP_IN, marker=tmp_path / host.MARKER,
                        config=config, calls=[], problem=None, writes=[])
    m.marker.write_bytes(b"staging\n")

    def info(path):
        if not path.exists():
            return None
        mode = 0o600 if path.parent.name == "bookpile" else 0o644
        kind = stat.S_IFDIR | 0o755 if path.is_dir() else stat.S_IFREG | mode
        return SimpleNamespace(st_mode=kind, st_uid=0, st_gid=0, st_nlink=1,
                               st_size=path.stat().st_size)

    def run(*cmd):
        m.calls.append(cmd)
        if cmd[0] == "systemctl":
            if cmd[1] == "is-active":
                return "active"
            if cmd[1] == "show":
                if cmd[2] == "--property=ExecStart":
                    return "{ argv[]=/usr/sbin/sshd -D $SSHD_OPTS ; }"
                return ""
            assert cmd == ("systemctl", "reload", "ssh.service")
            if m.problem == "reload":
                raise host.Blocked("reload failed")
            return ""
        assert cmd[0] == ssh.SSHD and cmd[1] in ("-t", "-T")
        if cmd[1] == "-t":
            if m.problem == "syntax":
                raise host.Blocked("syntax rejected")
            return ""
        if "-o" in cmd:
            assert cmd[2:] == tuple(arg for line in ssh.POLICY for arg in ("-o", line))
        if m.problem == "mfa":
            return "port 22\npubkeyauthentication yes\nauthenticationmethods publickey,password"
        if ("-o" in cmd or m.policy.exists()) and m.problem != "ineffective":
            return "port 22\n" + ssh.CONTENT.decode().lower()
        return "port 22\npubkeyauthentication yes\nauthenticationmethods any\npasswordauthentication yes"

    def write(path, mode, content):
        assert path.is_relative_to(tmp_path) and not path.exists()
        m.writes.append(path)
        path.write_bytes(content)

    monkeypatch.setattr(host, "ROOT", tmp_path)
    monkeypatch.setattr(host, "info", info)
    monkeypatch.setattr(host, "run", run)
    monkeypatch.setattr(host, "create_file", write)
    monkeypatch.setattr(ssh, "publish", lambda path: write(path, 0o644, ssh.CONTENT))
    monkeypatch.setattr(ssh.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setenv("SUDO_USER", "operator")
    m.answers = iter(["CONSOLE", "KEY SUDO", "SSH STAGING"])
    monkeypatch.setattr("builtins.input", lambda _: next(m.answers))
    m.invoke = lambda mode="apply", target="staging": ssh.provision_ssh(
        host, mode, target, SimpleNamespace(name="operator"))
    return m


@pytest.mark.parametrize("target", ["production", "staging"])
def test_preview_install_and_repeat(machine, target):
    m = machine
    m.marker.write_bytes((target + "\n").encode())
    m.answers = iter(["CONSOLE", "KEY SUDO", "SSH " + target.upper()])
    m.invoke("inspect", target)
    m.invoke("plan", target)
    assert not m.writes
    m.invoke("apply", target)
    assert m.policy.read_bytes() == ssh.CONTENT
    assert (m.policy.parent / "50-cloud-init.conf").read_text() == "PasswordAuthentication yes\n"
    m.invoke("apply", target)
    assert len(m.writes) == 2
    assert m.calls.count(("systemctl", "reload", "ssh.service")) == 1


@pytest.mark.parametrize("problem", ["marker", "unbound", "operator", "conflict", "earlier", "match",
                                     "include", "syntax", "mfa", "ineffective", "options", "console",
                                     "session", "target", "race", "tty"])
def test_refuse_before_write(machine, problem, monkeypatch, capsys):
    m = machine
    m.problem = problem
    if problem == "marker":
        m.marker.write_bytes(b"production\n")
    elif problem == "unbound":
        m.marker.unlink()
    elif problem == "operator":
        monkeypatch.setenv("SUDO_USER", "other")
    elif problem == "conflict":
        m.policy.write_text("PRIVATE_SENTINEL")
    elif problem == "earlier":
        (m.policy.parent / "00-a.conf").write_text("PasswordAuthentication yes")
    elif problem == "match":
        (m.policy.parent / "99-test.conf").write_text("Match User PRIVATE_SENTINEL")
    elif problem == "include":
        m.config.write_text("Include /other/PRIVATE_SENTINEL")
    elif problem == "options":
        (host.ROOT / "etc/default/ssh").write_text("SSHD_OPTS=-fPRIVATE_SENTINEL")
    elif problem == "console":
        m.answers = iter(["no"])
    elif problem == "session":
        m.answers = iter(["CONSOLE", "no"])
    elif problem == "target":
        m.answers = iter(["CONSOLE", "KEY SUDO", "SSH PRODUCTION"])
    elif problem == "tty":
        monkeypatch.setattr(ssh.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    elif problem == "race":
        def answer(_):
            m.config.write_text(m.config.read_text() + "UseDNS no\n")
            return next(m.answers)
        monkeypatch.setattr("builtins.input", answer)
    with pytest.raises(host.Blocked) as error:
        m.invoke()
    assert not m.writes and not any("reload" in cmd for cmd in m.calls)
    assert "PRIVATE_SENTINEL" not in str(error.value) + capsys.readouterr().out


def test_reload_failure_requires_new_confirmation(machine):
    m = machine
    m.problem = "reload"
    with pytest.raises(host.Blocked, match="reload failed"):
        m.invoke()
    assert m.writes == [m.policy]
    m.problem = None
    m.answers = iter(["CONSOLE", "KEY SUDO", "SSH STAGING"])
    m.invoke()
    assert len(m.writes) == 2 and m.writes.count(m.policy) == 1


@pytest.mark.skipif(os.name != "posix", reason="POSIX descriptor permissions")
def test_publish_never_replaces_files(tmp_path):
    path = tmp_path / ssh.DROP_IN
    ssh.publish(path)
    assert path.read_bytes() == ssh.CONTENT and stat.S_IMODE(path.stat().st_mode) == 0o644
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        ssh.publish(path)
    assert path.read_bytes() == b"existing"


@pytest.mark.skipif(not Path(ssh.SSHD).is_file(), reason="requires OpenSSH server tools")
def test_real_sshd_resolves_policy_before_cloud_defaults(tmp_path):
    # No listener or installed host keys. Both -t and -T exit after validation.
    key = tmp_path / "hostkey"
    subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)],
                   check=True, capture_output=True)
    (tmp_path / ssh.DROP_IN).write_bytes(ssh.CONTENT)
    (tmp_path / "50-default.conf").write_text("PasswordAuthentication yes\n")
    config = tmp_path / "sshd_config"
    config.write_text(f"Include {tmp_path}/*.conf\nHostKey {key}\n")
    for mode in ("-t", "-T"):
        result = subprocess.run([ssh.SSHD, mode, "-f", str(config)], check=True,
                                capture_output=True, text=True)
    assert all(line.lower() in result.stdout.splitlines() for line in ssh.POLICY)
