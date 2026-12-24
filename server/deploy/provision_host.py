"""Ubuntu host foundation only. No application deployment or secret generation."""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys

ROOT = Path("/")
SERVER = Path(__file__).resolve().parents[1]
BASE = ("ca-certificates", "curl", "git", "gnupg", "unattended-upgrades")
DOCKER = ("containerd.io", "docker-ce", "docker-ce-cli", "docker-buildx-plugin",
          "docker-compose-plugin")
CONFLICTS = {"docker.io", "docker-compose", "docker-compose-v2", "podman-docker",
             "containerd", "runc", "docker-doc"}
KEY = "etc/apt/keyrings/docker.asc"
SOURCE = "etc/apt/sources.list.d/docker.list"
MARKER = "etc/bookpile/host-environment"
ENV = {"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root",
       "DEBIAN_FRONTEND": "noninteractive"}


class Blocked(Exception):
    """Only fixed, non-sensitive diagnostic labels may be displayed."""


@dataclass(frozen=True)
class Operator:
    name: str
    home: Path
    uid: int
    gid: int


@dataclass(frozen=True)
class Step:
    kind: str
    label: str
    args: tuple = ()


def run(*args, accept=(0,)):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            env=ENV, check=False, umask=0o022)
    if result.returncode not in accept:
        raise Blocked("command failed: " + args[0])
    return result.stdout.decode("utf-8", errors="replace").strip()


def operator(name):
    import pwd
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name):
        raise Blocked("invalid operator")
    try:
        user = pwd.getpwnam(name)
    except KeyError:
        raise Blocked("operator missing") from None
    if (user.pw_uid < 1000 or user.pw_gid == 0 or user.pw_dir != "/home/" + name
            or user.pw_shell in ("/bin/false", "/usr/sbin/nologin")):
        raise Blocked("expected a non-root login operator with a standard home")
    if user.pw_uid == 10001 or user.pw_gid == 10001:
        raise Blocked("operator overlaps container identity")
    return Operator(name, ROOT / "home" / name, user.pw_uid, user.pw_gid)


def info(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def trusted_directory(path, uid=0):
    entry = info(path)
    if (not entry or not stat.S_ISDIR(entry.st_mode) or entry.st_uid != uid
            or entry.st_mode & 0o022):
        raise Blocked("unsafe or missing parent directory")


def file_step(label, path, mode, content):
    entry = info(path)
    if entry is None:
        return Step("CREATE", label, (path, mode, content))
    if (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1
            or entry.st_uid or entry.st_gid or stat.S_IMODE(entry.st_mode) != mode
            or entry.st_size != len(content) or path.read_bytes() != content):
        raise Blocked(label + " differs; preserved")
    return Step("KEEP", label)


def directory(label, path, mode, uid=0, gid=0):
    entry = info(path)
    if entry is None:
        return Step("MKDIR", label, (path, mode, uid, gid))
    if (not stat.S_ISDIR(entry.st_mode) or entry.st_uid != uid or entry.st_gid != gid
            or stat.S_IMODE(entry.st_mode) != mode):
        raise Blocked(label + " ownership, type or mode differs; preserved")
    return Step("KEEP", label)


def layout(target, user):
    for parent in ("etc", "home", "opt", "run", "var", "var/log", "var/lib", "etc/tmpfiles.d"):
        trusted_directory(ROOT / parent)
    trusted_directory(user.home, user.uid)
    checkout = user.home / "b" if target == "staging" else ROOT / "opt/bookpile"
    other = ROOT / "opt/bookpile" if target == "staging" else user.home / "b"
    private = ROOT / "etc/bookpile"
    yield directory("private configuration", private, 0o700)
    yield file_step("environment marker", ROOT / MARKER, 0o600, (target + "\n").encode())
    if info(other):
        raise Blocked("opposite environment checkout exists")
    if info(checkout):
        trusted_directory(checkout, user.uid)
        server = checkout / "server"
        if info(server):
            trusted_directory(server, user.uid)
            opposite = "production" if target == "staging" else "staging"
            if info(server / (".env." + opposite)):
                raise Blocked("opposite environment configuration exists")
        yield Step("KEEP", "application checkout")
    else:
        yield directory("application checkout", checkout, 0o750, user.uid, user.gid)
    yield directory("Caddy logs", ROOT / "var/log/bookpile", 0o700, 10001, 10001)
    yield directory("host state", ROOT / "var/lib/bookpile", 0o755)
    yield directory("console health", ROOT / "var/lib/bookpile/console-health", 0o755)
    yield directory("audit runtime", ROOT / "run/bookpile-admin-audit", 0o700, 10001, 10001)
    yield file_step("audit boot policy", ROOT / "etc/tmpfiles.d/bookpile-admin-audit.conf",
                    0o644, (SERVER / "deploy/tmpfiles.d/bookpile-admin-audit.conf").read_bytes())
    # Existing live settings are never parsed, copied or replaced.
    templates = private / "templates"
    yield directory("template directory", templates, 0o700)
    for key in (target, "staging.backup" if target == "staging" else "backup",
                "admin-audit", "admin-audit-verifier", "admin-audit-retention",
                "database-roles", "platform-admin"):
        filename = ".env." + key + ".example"
        source = SERVER / filename
        if not stat.S_ISREG(source.lstat().st_mode):
            raise Blocked("invalid template source")
        yield file_step(key + " template", templates / filename, 0o600, source.read_bytes())


def installed():
    rows = run("dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\\n")
    packages = {line.split()[0] for line in rows.splitlines() if line.endswith(" installed")}
    if "dpkg" not in packages or run("dpkg", "--audit"):
        raise Blocked("package database needs review")
    return packages


def service_ready(name):
    return (run("systemctl", "is-enabled", name, accept=(0, 1, 3, 4)) == "enabled"
            and run("systemctl", "is-active", name, accept=(0, 3, 4)) == "active")


def package_steps(user):
    packages = installed()
    if packages & CONFLICTS:
        raise Blocked("conflicting container packages; preserved")
    existing = packages.intersection(DOCKER)
    if existing and len(existing) != len(DOCKER):
        raise Blocked("partial Docker installation; preserved")
    missing = tuple(pkg for pkg in BASE if pkg not in packages)
    if existing and missing:
        raise Blocked("existing Docker host lacks base packages; review separately")
    for package, unit in (("docker-ce", "docker"), ("unattended-upgrades", "unattended-upgrades")):
        if package in packages and not service_ready(unit):
            raise Blocked(unit + " service not enabled and active; preserved")
    yield Step("INSTALL" if missing else "KEEP", "base packages", missing)
    if "unattended-upgrades" in missing:
        yield Step("ENABLE", "unattended-upgrades")
    if not existing:
        for parent in ("etc/apt", "etc/apt/sources.list.d"):
            trusted_directory(ROOT / parent)
        if any(info(ROOT / path) for path in (KEY, SOURCE, "etc/apt/sources.list.d/docker.sources",
                                              "var/lib/docker", "run/docker.sock", "etc/docker")):
            raise Blocked("existing Docker configuration or state; preserved")
        if run("getent", "group", "docker", accept=(0, 2)):
            raise Blocked("pre-existing Docker group; review access before installing")
        yield directory("APT keyrings", ROOT / "etc/apt/keyrings", 0o755)
        arch = run("dpkg", "--print-architecture")
        if arch not in ("amd64", "arm64"):
            raise Blocked("unsupported Docker architecture")
        yield Step("REPOSITORY", "Docker official key and APT source", (arch,))
        yield Step("INSTALL", "Docker Engine and plugins", DOCKER)
        yield Step("ENABLE", "docker")
    else:
        yield Step("KEEP", "Docker Engine and plugins")
    if "docker" in run("id", "-nG", user.name).split():
        yield Step("KEEP", "operator Docker access")
    elif existing:
        raise Blocked("existing Docker access differs; separate approval required")
    else:
        yield Step("GRANT", "operator Docker access (root-equivalent)", (user.name,))


def plan(target, user):
    release = (ROOT / "etc/os-release").read_text().splitlines()
    if "ID=ubuntu" not in release or "VERSION_CODENAME=noble" not in release:
        raise Blocked("requires Ubuntu 24.04")
    return [*layout(target, user), *package_steps(user)]


def create_file(path, mode, content):
    with path.open("xb") as stream:
        stream.write(content)
        stream.flush()
        os.fchmod(stream.fileno(), mode)


def execute(step):
    if step.kind == "MKDIR":
        path, mode, uid, gid = step.args
        path.mkdir(mode=0o700)
        fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fchmod(fd, mode)
            os.fchown(fd, uid, gid)
        finally:
            os.close(fd)
    elif step.kind == "CREATE":
        create_file(*step.args)
    elif step.kind == "REPOSITORY":
        key = run("curl", "--disable", "--fail", "--silent", "--max-time", "60",
                  "https://download.docker.com/linux/ubuntu/gpg")
        if not key.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----"):
            raise Blocked("unexpected Docker public key response")
        source = (f"deb [arch={step.args[0]} signed-by=/{KEY}] "
                  "https://download.docker.com/linux/ubuntu noble stable\n")
        create_file(ROOT / KEY, 0o644, (key + "\n").encode())
        create_file(ROOT / SOURCE, 0o644, source.encode())
    elif step.kind == "INSTALL":
        run("apt-get", "--error-on=any", "update")
        install = ("--no-remove", "--no-upgrade", "install", *step.args)
        preview = run("apt-get", "--simulate", *install)
        if re.search(r"^(Remv |Inst \S+ \[)", preview, re.MULTILINE):
            raise Blocked("APT would change existing packages")
        run("apt-get", "-y", *install)
    elif step.kind == "ENABLE":
        run("systemctl", "enable", "--now", step.label)
    elif step.kind == "GRANT":
        run("usermod", "-aG", "docker", *step.args)
    else:
        raise Blocked("unexpected action")


def provision(mode, target, user):
    print("BOOKPILE", target.upper(), mode.upper())
    steps = plan(target, user)
    changes = [step for step in steps if step.kind != "KEEP"]
    for step in steps:
        action = "ABSENT" if mode == "inspect" and step.kind != "KEEP" else step.kind
        details = " " + " ".join(step.args) if step.kind == "INSTALL" else ""
        print(f"{action:12} {step.label}{details}")
    if mode != "apply" or not changes:
        print("No changes applied.")
        return
    if not sys.stdin.isatty():
        raise Blocked("interactive terminal required")
    if any(step.label == "environment marker" for step in changes):
        answer = input("First binding: enter the independently verified hostname: ")
        if not answer or answer != socket.gethostname():
            raise Blocked("host not confirmed")
    confirmation = "PROVISION " + target.upper()
    if input(f"Type {confirmation} to apply: ") != confirmation:
        raise Blocked("environment not confirmed")
    if plan(target, user) != steps:
        raise Blocked("plan changed; inspect again")
    for step in changes:
        print("Applying:", step.label, flush=True)
        execute(step)
    if any(step.kind != "KEEP" for step in plan(target, user)):
        raise Blocked("post-install verification incomplete")
    run("/usr/bin/docker", "--host=unix:///var/run/docker.sock", "version", "--format", "{{.Server.Version}}")
    run("/usr/bin/docker", "compose", "version")
    print("Foundation verified. Reconnect before using newly granted Docker access.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", choices=("staging", "production"), required=True)
    parser.add_argument("--operator", required=True, help="existing trusted Linux login")
    modes = parser.add_mutually_exclusive_group()
    for mode in ("inspect", "plan", "apply"):
        modes.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() != 0:
        raise Blocked("use sudo on the reviewed Ubuntu host")
    os.umask(0o077)
    provision(args.mode or "inspect", args.target, operator(args.operator))


if __name__ == "__main__":
    try:
        main()
    except Blocked as error:
        print("STOP:", error, file=sys.stderr)
        sys.exit(1)
    except (OSError, EOFError, ValueError, KeyboardInterrupt):
        print("STOP: operation interrupted or unavailable; inspect before retrying.", file=sys.stderr)
        sys.exit(1)
