"""Separate, operator-confirmed OpenSSH policy for a newly bound Ubuntu host."""

import os
import re
import stat
import sys
import tempfile

SSHD = "/usr/sbin/sshd"
SERVICE = "ssh.service"
DROP_IN = "00-bookpile.conf"
POLICY = (
    "PermitRootLogin no",
    "PasswordAuthentication no",
    "KbdInteractiveAuthentication no",
    "PubkeyAuthentication yes",
    "AuthenticationMethods publickey",
)
CONTENT = ("\n".join(POLICY) + "\n").encode()


def directives(host, path):
    meta = host.info(path)
    if (not meta or not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0
            or meta.st_mode & 0o022 or meta.st_nlink != 1):
        raise host.Blocked("unsafe SSH configuration; preserved")
    # Only the standard, unconditional Ubuntu include layout is automated.
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.partition("#")[0].strip()
        if line:
            yield line


def check_layout(host, folder):
    lines = list(directives(host, folder / "sshd_config"))
    include = "include /etc/ssh/sshd_config.d/*.conf"
    if not lines or " ".join(lines[0].split()).lower() != include:
        raise host.Blocked("nonstandard SSH include order; review separately")
    snippets = folder / "sshd_config.d"
    for path in sorted(snippets.iterdir()):
        if path.name.startswith(".") or not path.name.endswith(".conf"):
            continue
        if path.name < DROP_IN:
            raise host.Blocked("earlier SSH configuration requires review")
        if path.name != DROP_IN:  # contents checked separately by file_step
            lines.extend(directives(host, path))
    for line in lines[1:]:
        if re.match(r'^(match|include)(?:\s|=)', line, re.I) or line.startswith(("'", '"')):
            raise host.Blocked("conditional or nested SSH configuration requires review")
    return tuple(lines)


def policy_state(host, preview=False):
    options = [arg for rule in POLICY for arg in ("-o", rule)] if preview else []
    host.run(SSHD, "-t", *options)
    lines = host.run(SSHD, "-T", *options).splitlines()
    if ([line for line in lines if line.startswith("port ")] != ["port 22"]
            or "pubkeyauthentication yes" not in lines
            or not {"authenticationmethods any", "authenticationmethods publickey"}.intersection(lines)):
        raise host.Blocked("nonstandard SSH port or authentication policy; preserved")
    return all(rule.lower() in lines for rule in POLICY)


def check_service(host):
    if host.run("systemctl", "is-active", SERVICE) != "active":
        raise host.Blocked("expected active Ubuntu SSH service")
    # sshd -T below must describe the same configuration as the service.
    start = host.run("systemctl", "show", "--property=ExecStart", "--value", SERVICE)
    argv = re.findall(r"argv\[\]=([^;]+);", start)
    if len(argv) != 1 or argv[0].split() not in (
        [SSHD, "-D"], [SSHD, "-D", "$SSHD_OPTS"]
    ):
        raise host.Blocked("custom SSH service command requires review")
    defaults = host.ROOT / "etc/default/ssh"
    if host.run("systemctl", "show", "--property=DropInPaths", "--value", SERVICE):
        raise host.Blocked("SSH service overrides require review")
    if "$SSHD_OPTS" in start:
        host.trusted_directory(defaults.parent)
        if host.info(defaults) and any(line not in ("SSHD_OPTS=", 'SSHD_OPTS=""', "SSHD_OPTS=''")
                                       for line in directives(host, defaults)):
            raise host.Blocked("custom SSH service options require review")


def inspect(host, target, user):
    release = (host.ROOT / "etc/os-release").read_text().splitlines()
    if "ID=ubuntu" not in release or "VERSION_CODENAME=noble" not in release:
        raise host.Blocked("requires Ubuntu 24.04")
    for parent in ("etc", "etc/bookpile", "etc/ssh", "etc/ssh/sshd_config.d"):
        host.trusted_directory(host.ROOT / parent)
    marker = host.file_step("environment marker", host.ROOT / host.MARKER, 0o600,
                            (target + "\n").encode())
    if marker.kind != "KEEP":
        raise host.Blocked("existing or unbound host requires separate review")
    if os.environ.get("SUDO_USER") != user.name:
        raise host.Blocked("use sudo from the selected operator login")
    check_service(host)
    folder = host.ROOT / "etc/ssh"
    step = host.file_step("SSH policy", folder / "sshd_config.d" / DROP_IN, 0o644, CONTENT)
    layout = check_layout(host, folder)
    compliant = policy_state(host)
    if step.kind == "KEEP" and not compliant:
        raise host.Blocked("installed SSH policy ineffective; inspect separately")
    if not compliant and not policy_state(host, preview=True):
        raise host.Blocked("proposed SSH settings ineffective")
    receipt = host.file_step("SSH reload record", host.ROOT / "etc/bookpile/ssh-reloaded",
                             0o600, (target + "\n").encode() + CONTENT)
    if receipt.kind == "KEEP" and step.kind != "KEEP":
        raise host.Blocked("recorded SSH policy missing; inspect separately")
    return step, layout, compliant, receipt


def publish(path):
    # No partial *.conf can become visible to sshd. Never replace a racing file.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".bookpile-") as stream:
        stream.write(CONTENT)
        stream.flush()
        os.fchmod(stream.fileno(), 0o644)
        os.fsync(stream.fileno())
        os.link(stream.name, path)


def provision_ssh(host, mode, target, user):
    print("BOOKPILE", target.upper(), "SSH", mode.upper())
    initial = inspect(host, target, user)
    step, _, compliant, receipt = initial
    if compliant and (step.kind == "CREATE" or receipt.kind == "KEEP"):
        print("On-disk policy already matches. Verify a fresh login independently.")
        return
    print("Create policy and reload ssh.service." if step.kind == "CREATE" else
          "Policy present without completed reload record. Review before retry.")
    print("TCP 22, public keys only, no direct root access. Keep the current session open.")
    if mode != "apply":
        return
    if not sys.stdin.isatty():
        raise host.Blocked("interactive terminal required")
    if input("Provider recovery console tested? Type CONSOLE: ") != "CONSOLE":
        raise host.Blocked("recovery access not confirmed")
    if input("Independent key login and sudo verified? Type KEY SUDO: ") != "KEY SUDO":
        raise host.Blocked("operator access not confirmed")
    confirmation = "SSH " + target.upper()
    if input(f"Type {confirmation} to apply: ") != confirmation:
        raise host.Blocked("environment not confirmed")
    if inspect(host, target, user) != initial:
        raise host.Blocked("SSH plan changed; inspect again")
    print("If interrupted, keep both sessions open and inspect disk and service state.", flush=True)
    if step.kind == "CREATE":
        publish(step.args[0])
    installed, layout, effective, record = inspect(host, target, user)
    if (installed.kind != "KEEP" or not effective or record != receipt
            or layout != initial[1]):
        raise host.Blocked("policy not verified; reload withheld")
    host.run("systemctl", "reload", SERVICE)
    if inspect(host, target, user) != (installed, layout, effective, receipt):
        raise host.Blocked("SSH configuration changed during reload; review before retry")
    host.execute(receipt)
    print("Reload completed. Verify a new key-only login and sudo before closing either session.")
