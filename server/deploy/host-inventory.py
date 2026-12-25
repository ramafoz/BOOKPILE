"""Read-only BOOKPILE host survey. Run with system Python in isolated mode."""

import argparse
from collections import Counter
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
# OnCalendar expressions from deploy/systemd, with a grace period for jitter.
TIMERS = {
    "backup": ("*-*-* 02:17:00", 26 * 60),
    "backup-check": ("*:0/15", 35),
    "deep-check": ("*-*-* 04:05:00", 26 * 60),
    "maintenance": ("*-*-* *:11:00", 130),
    "operations-check": ("*:0/15", 35),
    "host-capacity-check": ("*:7/15", 35),
    "defensive-metrics": ("*:4/15", 35),
    "admin-audit-verifier": ("*-*-* *:09/15:00 UTC", 35),
    "admin-audit-retention": ("*-*-* 03:37:00 UTC", 26 * 60),
}
PRODUCTION_DAILY = {"backup": "07:17", "admin-audit-retention": "08:37", "deep-check": "09:05"}
MONITORS = ("backup", "maintenance", "operations", "deep-check", "capacity",
            "admin-audit-open", "admin-audit-recovery", "defensive-warning-open",
            "defensive-warning-recovery", "defensive-critical-open", "defensive-critical-recovery")
PRIVILEGED = {
    "SSH": ("/usr/sbin/sshd", "-T"),
    "jails": ("/usr/bin/fail2ban-client", "status"),
    "tables": ("/usr/sbin/nft", "list", "tables"),
}
ENV = {"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "SYSTEMD_COLORS": "0"}


def query(*args):
    """Keep raw output local. A failed query is never evidence of absence."""
    try:
        result = subprocess.run(
            args, env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=8, check=False,
        )
        if result.returncode == 0:
            return result.stdout.decode("utf-8", errors="replace").strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def metadata(path, kind, mode, owner, group=None):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "MISSING"
    except OSError:
        return "UNKNOWN"
    if (kind(info.st_mode) and stat.S_IMODE(info.st_mode) == mode
            and info.st_uid == owner and (group is None or group == info.st_gid)):
        return "OK"
    return "REVIEW"


def properties(unit, fields):
    raw = query("/usr/bin/systemctl", "show", "--no-pager",
                "--property=LoadState,ActiveState," + fields, unit)
    return dict(line.split("=", 1) for line in (raw or "").splitlines() if "=" in line)


def unit_state(info):
    if info.get("LoadState") == "not-found":
        return "MISSING"
    if not all(info.get(k) for k in ("LoadState", "ActiveState", "UnitFileState")):
        return "UNKNOWN"
    if (info["LoadState"], info["ActiveState"], info["UnitFileState"]) == (
        "loaded", "active", "enabled"
    ):
        return "OK"
    return "REVIEW"


def schedule(timer, name, calendar):
    if not timer.get("TimersCalendar"):
        return "UNKNOWN"
    normalized = query("/usr/bin/systemd-analyze", "calendar", "--iterations=1", calendar)
    match = re.search(r"Normalized form:\s*([^\n]+)", normalized or "")
    if not match:
        return "UNKNOWN"
    actual = re.findall(r"OnCalendar=([^;]+);", timer["TimersCalendar"])
    if (timer.get("Unit") == name + ".service" and timer.get("Persistent") == "yes"
            and [item.strip() for item in actual] == [match[1].strip()]):
        return "OK"
    return "REVIEW"


def last_run(job, minutes):
    if job.get("LoadState") == "not-found":
        return "MISSING"
    if job.get("Result") not in (None, "success"):
        return "REVIEW"
    if not job.get("Result") or not job.get("ExecMainExitTimestampMonotonic", "").isdigit():
        return "UNKNOWN"
    finished = int(job["ExecMainExitTimestampMonotonic"])
    if not finished:
        return "UNKNOWN"
    elapsed = time.monotonic() - finished / 1_000_000
    return "OK" if job.get("ExecMainStatus") == "0" and 0 <= elapsed <= minutes * 60 else "REVIEW"


def next_slot(calendar, base):
    raw = query("/usr/bin/systemd-analyze", "calendar", "--iterations=1",
                f"--base-time=@{base}", calendar)
    match = re.search(r"Next elapse:\s*([^\n]+)", raw or "")
    return match[1].strip() if match and match[1].strip() != "never" else None


def awaiting_first_run(timer, job, calendar):
    # Missing history after a due time is inconclusive, even if systemd
    # unloaded the job and reset its result to the default success.
    if (job.get("LoadState") != "loaded" or job.get("ActiveState") != "inactive"
            or job.get("Result") != "success" or job.get("ExecMainStatus") != "0"
            or job.get("ExecMainExitTimestampMonotonic") != "0"
            or timer.get("LastTriggerUSecMonotonic") != "0"):
        return False
    now = time.time()
    boot = int(now - time.clock_gettime(time.CLOCK_BOOTTIME))
    first = next_slot(calendar, boot)
    return bool(first and first == next_slot(calendar, int(now)))


def expected_calendar(target, key):
    if target == "production" and key in PRODUCTION_DAILY:
        return f"*-*-* {PRODUCTION_DAILY[key]}:00 UTC"
    return TIMERS[key][0].removesuffix(" UTC") + " UTC"


def jobs(target):
    for key, (legacy, minutes) in TIMERS.items():
        calendar = expected_calendar(target, key)
        name = "bookpile-" + key
        timer = properties(name + ".timer",
                           "UnitFileState,TimersCalendar,Persistent,Unit,LastTriggerUSecMonotonic")
        state = unit_state(timer)
        timing = schedule(timer, name, calendar)
        # Legacy staging templates used local time on a UTC host.
        if (target == "staging" and timing == "REVIEW" and calendar != legacy
                and query("/usr/bin/timedatectl", "show", "-p", "Timezone", "--value")
                in ("UTC", "Etc/UTC")):
            timing = schedule(timer, name, legacy)
        yield key + " timer", state
        yield key + " schedule", timing
        job = properties(name + ".service",
                         "Result,ExecMainStatus,ExecMainExitTimestampMonotonic,WorkingDirectory,ExecStart")
        recent = last_run(job, minutes)
        if (recent == "UNKNOWN" and state == timing == "OK"
                and awaiting_first_run(timer, job, calendar)):
            recent = "PENDING"
        yield key + " recent success", recent
        if key not in ("admin-audit-verifier", "host-capacity-check"):
            directory = job.get("WorkingDirectory")
            yield key + " checkout", verdict(directory, directory == str(ROOT))
        if key not in ("admin-audit-verifier", "host-capacity-check", "defensive-metrics"):
            start = job.get("ExecStart")
            files_used = re.findall(r"--env-file(?:=|\s+)(\S+)", start or "")
            yield key + " environment", verdict(start, files_used == ["server/.env." + target])


def verdict(raw, ok):
    if raw is None:
        return "UNKNOWN"
    return "OK" if ok else "REVIEW"


def monitoring(privileged):
    configs = [(key + " monitoring configuration", "healthchecks-" + key + ".curl")
               for key in MONITORS]
    configs.append(("evidence key metadata", "raw-evidence-hmac.key"))
    for label, filename in configs:
        path = Path("/etc/bookpile") / filename
        state = metadata(path, stat.S_ISREG, 0o600, 0, 0)
        if privileged and state == "UNKNOWN":
            # GNU stat defaults to lstat. %f includes the file type and special bits.
            raw = query("/usr/bin/sudo", "-n", "--", "/usr/bin/stat",
                        "--format=%f:%u:%g", "--", path.as_posix())
            if re.fullmatch(r"[a-fA-F0-9]+:\d+:\d+", raw or ""):
                mode, uid, gid = raw.split(":")
                ok = int(mode, 16) == (stat.S_IFREG | 0o600) and uid == gid == "0"
                state = verdict(raw, ok)
        yield label, state


def files(target, privileged):
    for suffix in (target, target + ".runtime", target + ".backup" if target == "staging"
                   else "backup", "admin-audit", "admin-audit-verifier",
                   "admin-audit-retention", "database-roles"):
        yield suffix + " private configuration", metadata(
            ROOT / "server" / (".env." + suffix), stat.S_ISREG, 0o600, os.getuid())
    for label, path, kind, mode, uid, gid in (
        ("Caddy logs", "/var/log/bookpile", stat.S_ISDIR, 0o700, 10001, 10001),
        ("console health", "/var/lib/bookpile/console-health", stat.S_ISDIR, 0o755, 0, 0),
        ("audit directory", "/run/bookpile-admin-audit", stat.S_ISDIR, 0o700, 10001, 10001),
        ("audit directory policy", "/etc/tmpfiles.d/bookpile-admin-audit.conf",
         stat.S_ISREG, 0o644, 0, 0),
        ("console socket", "/run/bookpile-console-evidence/evidence.sock",
         stat.S_ISSOCK, 0o660, 0, 10001),
        ("journal policy", "/etc/systemd/journald.conf.d/60-bookpile-retention.conf",
         stat.S_ISREG, 0o644, 0, 0),
    ):
        yield label, metadata(Path(path), kind, mode, uid, gid)
    for helper in ("sbin/bookpile-raw-evidence-access", "libexec/bookpile/validate-caddy-defensive-log",
                   "sbin/bookpile-admin-audit", "sbin/bookpile-admin-audit-verifier",
                   "sbin/bookpile-defensive-metrics", "sbin/bookpile-defensive-alerts",
                   "sbin/bookpile-host-capacity-check", "libexec/bookpile-console-health.py",
                   "libexec/bookpile/bookpile-console-evidence.py"):
        yield helper.split("/")[-1], metadata(Path("/usr/local") / helper, stat.S_ISREG,
                                              0o755, 0, 0)
    yield from monitoring(privileged)


def system_checks():
    failed = query("/usr/bin/systemctl", "list-units", "--failed", "--plain",
                   "--no-legend", "--no-pager", "bookpile-*")
    if failed is None:
        yield "failed BOOKPILE units", "UNKNOWN"
    else:
        count = len(failed.splitlines())
        yield f"failed BOOKPILE units ({count})", verdict(failed, count == 0)
    for name in ("apt-daily", "apt-daily-upgrade"):
        unit = name + ".timer"
        info = properties(unit, "UnitFileState,Unit,NextElapseUSecRealtime")
        state = unit_state(info)
        if state == "OK":
            due = info.get("NextElapseUSecRealtime")
            if not due or not info.get("Unit"):
                state = "UNKNOWN"
            elif info["Unit"] != name + ".service" or due in ("0", "n/a", "infinity"):
                state = "REVIEW"
        yield unit, state


def packages():
    release = query("/usr/bin/cat", "/etc/os-release")
    yield "Ubuntu 24.04", verdict(release, 'VERSION_ID="24.04"' in (release or "").splitlines()
                                 and "ID=ubuntu" in (release or "").splitlines())
    for package in ("git", "curl", "python3", "docker-ce", "docker-ce-cli", "containerd.io",
                    "docker-compose-plugin", "docker-buildx-plugin", "unattended-upgrades",
                    "fail2ban", "nftables", "openssh-server"):
        raw = query("/usr/bin/dpkg-query", "-W", "-f=${Status} ${Version}", package)
        version = re.fullmatch(r"install ok installed (?:\d+:)?(\d{1,5}(?:\.\d{1,5}){0,3})[^\s]*", raw or "")
        if version:
            yield package + " " + version[1], "OK"
        else:
            yield package, verdict(raw, False)
    for unit in ("docker.service", "unattended-upgrades.service", "fail2ban.service",
                 "bookpile-console-evidence.socket"):
        yield unit, unit_state(properties(unit, "UnitFileState"))
    yield from system_checks()
    try:
        Path("/run/reboot-required").lstat()
    except FileNotFoundError:
        yield "no restart requested", "OK"
    except OSError:
        yield "no restart requested", "UNKNOWN"
    else:
        yield "no restart requested", "REVIEW"


def containers():
    # Only the local socket. Do not query container environments or Compose config.
    raw = query("/usr/bin/docker", "--host=unix:///var/run/docker.sock", "ps",
                "--filter", "label=com.docker.compose.project=bookpile-production",
                "--format", '{{.Label "com.docker.compose.service"}}|{{.State}}|{{.Status}}|{{.Ports}}')
    rows = [line.split("|") for line in (raw or "").splitlines()]
    for service in ("db", "api", "web", "email-worker", "admin-audit"):
        matches = [row for row in rows if row[0] == service]
        if raw is None or any(len(row) != 4 for row in rows):
            state = "UNKNOWN"
        elif not matches:
            state = "MISSING"
        else:
            _, running, health, ports = matches[0]
            bindings = re.findall(r":(\d+)->(\d+)/tcp", ports)
            expected = {("80", "8080"), ("443", "8443")} if service == "web" else set()
            state = verdict(raw, len(matches) == 1 and running == "running"
                            and (service not in ("db", "api") or "(healthy)" in health)
                            and set(bindings) == expected and ports.count("->") == len(bindings))
        yield service + " running and bindings", state


def security(privileged):
    listeners = query("/usr/bin/ss", "-H", "-lnt")
    ports = set()
    for line in (listeners or "").splitlines():
        fields = line.split()
        if len(fields) < 5 or ":" not in fields[3]:
            listeners = None
            break
        host, port = fields[3].rsplit(":", 1)
        if not host.startswith("127.") and host != "[::1]":
            ports.add(port)
    yield "SSH listener on standard port", verdict(listeners, "22" in ports)
    yield "no unexpected non-loopback TCP ports", verdict(listeners, ports <= {"22", "80", "443"})
    global_v6 = query("ip", "-6", "-o", "address", "show", "scope", "global")
    yield "no global IPv6 address", verdict(global_v6, global_v6 == "")
    for title, command in PRIVILEGED.items():
        raw = query("/usr/bin/sudo", "-n", "--", *command) if privileged else None
        if title == "SSH":
            lines = (raw or "").splitlines()
            for item in ("permitrootlogin no", "passwordauthentication no",
                         "kbdinteractiveauthentication no", "pubkeyauthentication yes"):
                yield "SSH " + item, verdict(raw, item in lines)
        elif title == "jails":
            for jail in ("health-live", "health-ready", "scanner", "edge-volume"):
                modes = re.findall(r"\bbookpile-" + jail + r"-(observe|enforce)\b", raw or "")
                mode = modes[0] if len(modes) == 1 else "unconfirmed"
                yield "Fail2ban " + jail + " " + mode, verdict(raw, len(modes) == 1)
        else:
            yield "nftables BOOKPILE table", verdict(raw, "table inet bookpile" in (raw or "").splitlines())


def report(groups):
    counts = Counter()
    for title, checks in groups:
        print("\n" + title)
        for label, state in checks:
            print(f"  {state:8} {label}")
            counts[state] += 1
    states = ("OK", "REVIEW", "MISSING", "UNKNOWN", "PENDING")
    print("\n" + "  ".join(f"{key}={counts[key]}" for key in states))
    if counts["MISSING"] or counts["REVIEW"]:
        return 1
    return 2 if counts["UNKNOWN"] or counts["PENDING"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("staging", "production"), required=True)
    parser.add_argument("--sudo", action="store_true", help="use cached sudo for fixed read-only queries")
    args = parser.parse_args()
    if sys.platform != "linux" or os.getuid() == 0:
        print("Run as the non-root Linux deployment operator.")
        return 3
    return report([
        ("Host", packages()), ("Files and permissions", files(args.target, args.sudo)),
        ("Containers", containers()), ("Scheduled jobs", jobs(args.target)),
        ("Host protection", security(args.sudo)),
    ])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print("Inventory incomplete. Diagnostic details suppressed.")
        sys.exit(3)
