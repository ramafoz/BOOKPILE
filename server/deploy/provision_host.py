"""Ubuntu host foundation and controlled component activation. No application deployment or secret generation."""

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


EVIDENCE_GROUP = "bookpile-console-evidence"


def evidence_group():
    # Reject both explicit memberships and primary GIDs. Never repurpose a
    # numeric identity already held by a local login or another group.
    accounts = run("getent", "passwd").splitlines()
    groups = run("getent", "group").splitlines()
    if not accounts or not groups:
        raise Blocked("host identities unavailable")
    for row in accounts:
        fields = row.split(":")
        if len(fields) != 7 or "10001" in fields[2:4]:
            raise Blocked("host account conflicts with container identity")
    found = False
    for row in groups:
        fields = row.split(":")
        if len(fields) != 4:
            raise Blocked("host group information unavailable")
        name, _, gid, members = fields
        if name == EVIDENCE_GROUP or gid == "10001":
            if found or name != EVIDENCE_GROUP or gid != "10001" or members:
                raise Blocked("console group conflict; preserved")
            found = True
    return Step("KEEP" if found else "GROUP", "dedicated console group")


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
    yield evidence_group()
    yield directory("console runtime", ROOT / "run/bookpile-console-evidence", 0o755)
    yield file_step("console boot policy", ROOT / "etc/tmpfiles.d/bookpile-console-evidence.conf",
                    0o644, b"d /run/bookpile-console-evidence 0755 root root -\n")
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


JOBS = ("backup", "backup-check", "maintenance", "operations-check", "deep-check",
        "host-capacity-check", "defensive-metrics", "admin-audit-verifier",
        "admin-audit-retention")
PING_JOBS = {"backup": "backup", "maintenance": "maintenance", "deep-check": "deep-check",
             "operations-check": "operations-check", "host-capacity-check": "host-capacity"}
PRODUCTION_TIMES = {"backup": "07:17", "admin-audit-retention": "08:37", "deep-check": "09:05"}
HELPERS = {
    "sbin/bookpile-admin-audit": "deploy/bookpile-admin-audit",
    "sbin/bookpile-admin-audit-verifier": "deploy/run-admin-audit-verifier.py",
    "sbin/bookpile-defensive-metrics": "deploy/collect-defensive-metrics.py",
    "sbin/bookpile-defensive-alerts": "deploy/evaluate-defensive-alerts.py",
    "sbin/bookpile-host-capacity-check": "deploy/check-host-capacity.sh",
    "sbin/bookpile-raw-evidence-access": "deploy/bookpile-raw-evidence-access.py",
    "libexec/bookpile/validate-caddy-defensive-log": "deploy/validate-caddy-defensive-log.py",
    "libexec/bookpile/bookpile-console-evidence.py": "deploy/bookpile-console-evidence.py",
    "libexec/bookpile-console-health.py": "src/bookpile_server/console_health.py",
}


def source_text(relative):
    path = SERVER / relative
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Blocked("invalid component source")
    return path.read_text(encoding="utf-8")


def components(target, user):
    checkout = f"/home/{user.name}/b" if target == "staging" else "/opt/bookpile"

    def render(text):
        for old in ("/home/bookpileadmin/b", "/opt/bookpile"):
            text = text.replace(old, checkout)
        return re.sub(r"\.env\.(staging|production)\b", ".env." + target, text)

    for dest, source in HELPERS.items():
        text = source_text(source)
        if source.endswith(("run-admin-audit-verifier.py", "collect-defensive-metrics.py")):
            text = render(text)
        yield "usr/local/" + dest, 0o755, text.encode()

    units = "etc/systemd/system/bookpile-"

    def template(name):
        return source_text("deploy/systemd/bookpile-" + name + ".example")

    for job in JOBS:
        service = render(template(job + ".service"))
        if job in ("backup", "backup-check"):
            backup = ".env.staging.backup" if target == "staging" else ".env.backup"
            setting = f"Environment=BOOKPILE_BACKUP_ENV_FILE={checkout}/server/{backup}"
            service = service.replace("ExecStart=", setting + "\nExecStart=")
        yield units + job + ".service", 0o644, service.encode()
        timer = template(job + ".timer")
        match = re.search(r"^OnCalendar=(.+)$", timer, re.M)
        if not match:
            raise Blocked("missing timer schedule")
        calendar = match[1].removesuffix(" UTC")
        if target == "production" and job in PRODUCTION_TIMES:
            calendar = f"*-*-* {PRODUCTION_TIMES[job]}:00"
        timer = timer[:match.start(1)] + calendar + " UTC" + timer[match.end(1):]
        yield units + job + ".timer", 0o644, timer.encode()
        if job in PING_JOBS:
            drop = template(PING_JOBS[job] + "-healthchecks.conf")
            yield units + job + ".service.d/10-healthchecks.conf", 0o644, drop.encode()
    for name in ("console-evidence.socket", "console-evidence@.service"):
        yield units + name, 0o644, template(name).encode()
    policy = "60-bookpile-retention.conf"
    yield "etc/systemd/journald.conf.d/" + policy, 0o644, source_text(
        "deploy/journald/" + policy + ".example").encode()


def component_plan(target, user):
    # A missing marker must never be created implicitly by this phase.
    if any(step.kind != "KEEP" for step in layout(target, user)):
        raise Blocked("inspect and complete the host foundation first")
    files = [(ROOT / path, mode, data) for path, mode, data in components(target, user)]
    directories = set()
    for path, _, _ in files:
        for parent in path.parents:
            if parent == ROOT:
                break
            directories.add(parent)
    actions = []
    for path in sorted(directories, key=lambda p: (len(p.parts), p)):
        if info(path):
            trusted_directory(path)
        else:
            actions.append(directory(path.name, path, 0o755))
    units = ROOT / "etc/systemd/system"
    expected = {path for path, _, _ in files}
    for path, mode, content in files:
        if path.parent == units:
            overrides = units / (path.name + ".d")
            if info(overrides):
                trusted_directory(overrides)
                if any(child not in expected for child in overrides.iterdir()):
                    raise Blocked(path.name + " has extra configuration; preserved")
        actions.append(file_step(path.relative_to(ROOT).as_posix(), path, mode, content))
    if any(step.kind != "KEEP" for step in actions):
        # Even adding a missing helper can change an already running installation.
        active = run("systemctl", "list-units", "--no-legend", "--no-pager", "--plain",
                     "--state=active,activating,deactivating,reloading,failed", "bookpile-*")
        enabled = run("systemctl", "list-unit-files", "--no-legend", "--no-pager",
                      "bookpile-*")
        if active or any(len(row.split()) < 2 or row.split()[1] not in ("disabled", "static")
                         for row in enabled.splitlines()):
            raise Blocked("existing BOOKPILE units require separate review")
        if any(next(units.glob(pattern), None) for pattern in ("*.wants/bookpile-*", "*.requires/bookpile-*")):
            raise Blocked("existing BOOKPILE activation link; preserved")
    return actions


def plan(target, user, phase="foundation"):
    release = (ROOT / "etc/os-release").read_text().splitlines()
    if "ID=ubuntu" not in release or "VERSION_CODENAME=noble" not in release:
        raise Blocked("requires Ubuntu 24.04")
    if phase == "components":
        return component_plan(target, user)
    if phase != "foundation":
        raise Blocked("unexpected installation phase")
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
    elif step.kind == "GROUP":
        run("groupadd", "--gid", "10001", EVIDENCE_GROUP)
        if evidence_group().kind != "KEEP":
            raise Blocked("console group verification failed")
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


def provision(mode, target, user, phase="foundation"):
    def current_plan():
        return plan(target, user, phase)

    print("BOOKPILE", target.upper(), phase.upper(), mode.upper())
    steps = current_plan()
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
        checkout = user.home / "b" if target == "staging" else ROOT / "opt/bookpile"
        if (info(checkout / "server") or run("systemctl", "list-unit-files", "--no-legend",
                                              "--no-pager", "bookpile-*")):
            raise Blocked("existing host requires separate adoption review")
        answer = input("First binding: enter the independently verified hostname: ")
        if not answer or answer != socket.gethostname():
            raise Blocked("host not confirmed")
    confirmation = ("COMPONENTS " if phase == "components" else "PROVISION ") + target.upper()
    if input(f"Type {confirmation} to apply: ") != confirmation:
        raise Blocked("environment not confirmed")
    if current_plan() != steps:
        raise Blocked("plan changed; inspect again")
    for step in changes:
        print("Applying:", step.label, flush=True)
        execute(step)
    if any(step.kind != "KEEP" for step in current_plan()):
        raise Blocked("post-install verification incomplete")
    if phase == "components":
        print("Component files verified. Activation is separate.")
        return
    run("/usr/bin/docker", "--host=unix:///var/run/docker.sock", "version", "--format", "{{.Server.Version}}")
    run("/usr/bin/docker", "compose", "version")
    print("Foundation verified. Reconnect before using newly granted Docker access.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--phase", choices=("foundation", "components", "ssh", "activation", "edge",
                                            "private", "database", "startup"), default="foundation")
    parser.add_argument("--target", choices=("staging", "production"), required=True)
    parser.add_argument("--operator", required=True, help="existing trusted Linux login")
    parser.add_argument("--edge-action", help="one D6 installation or enable action")
    modes = parser.add_mutually_exclusive_group()
    for mode in ("inspect", "plan", "apply"):
        modes.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    args = parser.parse_args()
    if (args.phase == "edge") != (args.edge_action is not None):
        parser.error("--edge-action is required exclusively for the edge phase")
    if sys.platform != "linux" or os.geteuid() != 0:
        raise Blocked("use sudo on the reviewed Ubuntu host")
    os.umask(0o077)
    mode = args.mode or "inspect"
    user = operator(args.operator)
    if args.phase in ("private", "database", "startup"):
        import runpy
        private = runpy.run_path(str(SERVER / f"deploy/provision_{args.phase}.py"))
        private["configure"](sys.modules[__name__], mode, args.target, user)
    elif args.phase == "edge":
        import runpy
        edge = runpy.run_path(str(SERVER / "deploy/provision_edge.py"))
        edge["provision_edge"](sys.modules[__name__], mode, args.target, args.edge_action)
    elif args.phase == "ssh":
        import runpy
        ssh = runpy.run_path(str(SERVER / "deploy/provision_ssh.py"))
        ssh["provision_ssh"](sys.modules[__name__], mode, args.target, user)
    elif args.phase == "activation":
        # Load only adjacent files from the independently reviewed installer.
        import runpy
        activation = runpy.run_path(str(SERVER / "deploy/activate_host.py"))
        activation["activate"](sys.modules[__name__], mode, args.target, user)
    else:
        provision(mode, args.target, user, args.phase)


if __name__ == "__main__":
    try:
        main()
    except Blocked as error:
        print("STOP:", error, file=sys.stderr)
        sys.exit(1)
    except (OSError, EOFError, ValueError, KeyboardInterrupt):
        print("STOP: operation interrupted or unavailable; inspect before retrying.", file=sys.stderr)
        sys.exit(1)
