"""D6 dispatch for bound Ubuntu hosts. No automatic progression to blocking."""

import os
from pathlib import Path
import stat
import subprocess
import sys

ROOT = Path("/")
DEPLOY = Path(__file__).resolve().parent
ENV = {"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root"}
OBSERVE = "install-bookpile-edge-defence.sh"
ENFORCE = "install-bookpile-edge-enforcement.sh"
ACTIONS = {
    "install-observe": (OBSERVE, "OBSERVE-INSTALL"),
    "resume-observe": (OBSERVE, "OBSERVE-INSTALL"),
    "upgrade-observe": (OBSERVE, "OBSERVE-INSTALL"),
    "enable-observe": (OBSERVE, "OBSERVE-INSTALL"),
    "install-disabled": (ENFORCE, "ENFORCEMENT-POLICY"),
    "enable-live": (ENFORCE, "ENFORCEMENT-ENABLE"),
    "enable-ready": (ENFORCE, "ENFORCEMENT-ENABLE"),
    "enable-scanner-observe": (ENFORCE, "SCANNER-OBSERVE"),
    "install-scanner-enforcement-disabled": (ENFORCE, "SCANNER-ENFORCEMENT-POLICY"),
    "enable-scanner-enforcement": (ENFORCE, "SCANNER-ENFORCEMENT-ENABLE"),
    "enable-volume-observe": (ENFORCE, "VOLUME-OBSERVE"),
    "install-volume-enforcement-disabled": (ENFORCE, "VOLUME-ENFORCEMENT-POLICY"),
    "enable-volume-enforcement": (ENFORCE, "VOLUME-ENFORCEMENT-ENABLE"),
}
BLOCKING = {"enable-live", "enable-ready", "enable-scanner-enforcement",
            "enable-volume-enforcement"}


class Refused(Exception):
    """Report only fixed labels, never raw subprocess diagnostics."""


def binding():
    for path in (ROOT / "etc", ROOT / "etc/bookpile"):
        meta = path.lstat()
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid or meta.st_mode & 0o022:
            raise Refused("unsafe environment directory")
    marker = ROOT / "etc/bookpile/host-environment"
    meta = marker.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid or meta.st_gid
            or stat.S_IMODE(meta.st_mode) != 0o600 or meta.st_size not in (8, 11)):
        raise Refused("unsafe environment marker")
    value = marker.read_bytes()
    for target in ("staging", "production"):
        if value == (target + "\n").encode():
            return target
    raise Refused("invalid environment marker")


def confirmation(target, action):
    return target.upper() + "-D6-" + ACTIONS[action][1]


def guard(script, mode, token):
    # Both original Bash entry points call this before any install/enable trap.
    action = mode.removeprefix("--")
    if (mode != "--" + action or action not in ACTIONS or script != ACTIONS[action][0]
            or token != confirmation(binding(), action)):
        raise Refused("D6 action or environment confirmation mismatch")
    check_log()


def check_log():
    log = ROOT / "var/log/bookpile/defensive-events.log"
    if not stat.S_ISREG(log.lstat().st_mode) or not log.stat().st_size:
        raise Refused("wait for a non-empty Caddy defensive log")
    checked("/usr/bin/python3", "-I", "-B", str(DEPLOY / "validate-caddy-defensive-log.py"), str(log))


def checked(*argv, empty=False):
    result = subprocess.run(argv, env=ENV, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE if empty else subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, check=False, umask=0o022)
    if result.returncode or (empty and result.stdout.strip()):
        raise Refused("D6 check or operation failed; review local state before retrying")


def preview(target, action):
    if target != binding():
        raise Refused("wrong D6 environment")
    if action not in ACTIONS:
        raise Refused("select one supported edge action")
    release = (ROOT / "etc/os-release").read_text().splitlines()
    if "ID=ubuntu" not in release or "VERSION_CODENAME=noble" not in release:
        raise Refused("expected Ubuntu 24.04")
    checked("ip", "-6", "-o", "addr", "show", "scope", "global", empty=True)
    check_log()
    if action in BLOCKING:
        checked("/bin/bash", str(DEPLOY / ENFORCE), "--check")
    if action == "install-disabled":
        checked("/bin/bash", str(DEPLOY / OBSERVE), "--check")
    return confirmation(target, action)


def provision_edge(host, mode, target, action):
    try:
        token = preview(target, action)
        print("BOOKPILE", target.upper(), "D6", action, mode.upper())
        if action in BLOCKING:
            print("This action can block web traffic. Review observation evidence first.")
        if mode != "apply":
            print("Prerequisites checked. No installation or policy change requested.")
            return
        if not sys.stdin.isatty():
            raise Refused("interactive terminal required")
        if action in BLOCKING and input("Observation reviewed? Type OBSERVED: ") != "OBSERVED":
            raise Refused("observation not confirmed")
        if input(f"Type {token} to apply {action}: ") != token:
            raise Refused("D6 action not confirmed")
        if preview(target, action) != token:
            raise Refused("D6 plan changed")
        script = ACTIONS[action][0]
        checked("/bin/bash", str(DEPLOY / script), "--" + action, "--confirm", token)
        check = "--check-disabled" if action.endswith("-disabled") else "--check"
        checked("/bin/bash", str(DEPLOY / script), check)
        print("D6 action and follow-up check completed:", action)
    except Refused as exc:
        raise host.Blocked(str(exc)) from None


if __name__ == "__main__":
    try:
        if os.geteuid() != 0 or len(sys.argv) != 4:
            raise Refused("invalid invocation")
        guard(*sys.argv[1:])
    except (OSError, Refused):
        sys.exit("STOP: D6 requires a safe bound host and matching action confirmation.")
