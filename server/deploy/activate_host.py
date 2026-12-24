"""One explicitly confirmed activation of a prepared, deployed BOOKPILE host."""

from pathlib import Path
import re
import runpy
import stat
import sys

INVENTORY = runpy.run_path(str(Path(__file__).with_name("host-inventory.py")))
SOCKET = "bookpile-console-evidence.socket"
RECEIPT = "etc/bookpile/activation-started"
DOCKER = ("/usr/bin/docker", "--host=unix:///var/run/docker.sock")


def private_file(host, path, uid, minimum=1):
    meta = host.info(path)
    if (not meta or not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1
            or meta.st_uid != uid or (uid == 0 and meta.st_gid != 0)
            or stat.S_IMODE(meta.st_mode) != 0o600 or meta.st_size < minimum):
        raise host.Blocked("missing, empty or unsafe private file: " + path.name)


def configuration(host, target, user):
    checkout = user.home / "b" if target == "staging" else host.ROOT / "opt/bookpile"
    server = checkout / "server"
    host.trusted_directory(server, user.uid)
    manifest = server / "compose.production.yaml"
    meta = host.info(manifest)
    if (not meta or not stat.S_ISREG(meta.st_mode) or meta.st_uid != user.uid
            or meta.st_mode & 0o022 or manifest.read_bytes() !=
            (host.SERVER / "compose.production.yaml").read_bytes()):
        raise host.Blocked("review the deployed Compose manifest")
    for suffix in (target, target + ".runtime", "staging.backup" if target == "staging"
                   else "backup", "admin-audit", "admin-audit-verifier",
                   "admin-audit-retention", "database-roles"):
        private_file(host, server / (".env." + suffix), user.uid)
    for name in INVENTORY["MONITORS"]:
        private_file(host, host.ROOT / "etc/bookpile" / ("healthchecks-" + name + ".curl"), 0)
    private_file(host, host.ROOT / "etc/bookpile/raw-evidence-hmac.key", 0, 32)
    return server


def socket_ready(host, path, uid, gid, mode):
    meta = host.info(host.ROOT / path)
    if (not meta or not stat.S_ISSOCK(meta.st_mode) or meta.st_uid != uid
            or meta.st_gid != gid or stat.S_IMODE(meta.st_mode) != mode):
        raise host.Blocked("missing or unsafe " + Path(path).name)


def application(host, server, target, user):
    # Compose resolves the private files as the operator. Capture only image
    # references. Do not start dependencies, pull images or print diagnostics.
    images = host.run("/usr/sbin/runuser", "-u", user.name, "--", "/usr/bin/env",
                      "BOOKPILE_RUNTIME_ENV_FILE=" + str(server / (".env." + target + ".runtime")),
                      *DOCKER, "compose", "--env-file", str(server / (".env." + target)),
                      "-f", str(server / "compose.production.yaml"), "--profile", "operations",
                      "--profile", "administration", "config", "--images").splitlines()
    if not images or any(not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/@-]*", s) for s in images):
        raise host.Blocked("unavailable Compose image list")
    host.run(*DOCKER, "image", "inspect", "--format", "{{.Id}}", *sorted(set(images)))
    for label, state in INVENTORY["containers"]():
        if state != "OK":
            raise host.Blocked(label + " requires review")
    # The Compose project name is shared across environments. Check the
    # manifest label on every long-lived container before enabling host jobs.
    services = ("api", "db", "admin-audit", "web", "email-worker")
    manifests = host.run(
        *DOCKER, "inspect", "--format",
        '{{index .Config.Labels "com.docker.compose.project.config_files"}}',
        *("bookpile-production-" + service + "-1" for service in services),
    ).splitlines()
    if manifests != [str(server / "compose.production.yaml")] * len(services):
        raise host.Blocked("running Compose checkout differs")
    socket_ready(host, "run/bookpile-admin-audit/audit.sock", 10001, 10001, 0o600)
    # Verify the read-only evidence bind and the actual ready probe, not just
    # a running process. This Docker healthcheck requires DB and object access.
    path = "/run/bookpile-console-evidence"
    mounts = host.run(*DOCKER, "inspect", "--format",
                      '{{range .Mounts}}{{println .Source .Destination .RW}}{{end}}',
                      "bookpile-production-api-1").splitlines()
    if f"{path} {path} false" not in mounts:
        raise host.Blocked("API evidence mount requires review")
    probe = host.run(*DOCKER, "inspect", "--format", "{{json .Config.Healthcheck.Test}}",
                     "bookpile-production-api-1")
    if "127.0.0.1:8100/health/ready" not in probe:
        raise host.Blocked("API readiness probe requires review")


def unit_state(host, unit, drop=False):
    fields = ("LoadState,ActiveState,SubState,UnitFileState,FragmentPath,DropInPaths,"
              "NeedDaemonReload,Unit,Persistent,TimersCalendar,NextElapseUSecRealtime")
    raw = host.run("systemctl", "show", "--no-pager", "--property=" + fields, unit)
    data = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
    base = "/etc/systemd/system/" + unit.replace("@probe.service", "@.service")
    expected = base + ".d/10-healthchecks.conf" if drop else ""
    if (data.get("LoadState") != "loaded" or data.get("FragmentPath") != base
            or data.get("DropInPaths", "") != expected
            or data.get("ActiveState") not in ("active", "inactive", "activating")):
        raise host.Blocked(unit + " loaded definition or state requires review")
    return data


def activation_plan(host, target, user):
    if any(s.kind != "KEEP" for s in host.plan(target, user, "components")):
        raise host.Blocked("complete component installation first")
    server = configuration(host, target, user)
    application(host, server, target, user)
    receipt = host.file_step("activation record", host.ROOT / RECEIPT, 0o600,
                             (target + "\n").encode())
    steps = []
    reload_needed = False
    for name in ("console-evidence", *host.JOBS):
        unit = SOCKET if name == "console-evidence" else "bookpile-" + name + ".timer"
        service = ("bookpile-console-evidence@probe.service" if unit == SOCKET
                   else "bookpile-" + name + ".service")
        job = unit_state(host, service, name in host.PING_JOBS)
        state = unit_state(host, unit)
        reload_needed |= any(item.get("NeedDaemonReload") != "no" for item in (job, state))
        enabled = state.get("UnitFileState")
        active = state["ActiveState"]
        if enabled not in ("enabled", "disabled") or active == "activating":
            raise host.Blocked(unit + " unstable or unexpected unit state")
        if receipt.kind == "CREATE" and (enabled != "disabled" or active != "inactive"
                                         or job["ActiveState"] != "inactive"):
            raise host.Blocked("existing installation needs separate adoption review")
        if unit == SOCKET:
            if active == "active":
                socket_ready(host, "run/bookpile-console-evidence/evidence.sock", 0, 10001, 0o660)
            elif host.info(host.ROOT / "run/bookpile-console-evidence/evidence.sock"):
                raise host.Blocked("unexpected existing evidence socket")
        elif (INVENTORY["schedule"](state, unit.removesuffix(".timer"),
                                    INVENTORY["expected_calendar"](target, name)) != "OK"
              # systemd clears the next deadline while the triggered oneshot runs.
              or (active == "active" and state.get("NextElapseUSecRealtime")
                  in (None, "", "0", "infinity", "n/a")
                  and not (state.get("SubState") == "running"
                           and job["ActiveState"] in ("activating", "active")))):
            raise host.Blocked(unit + " schedule requires review")
        if enabled == "disabled":
            steps.append(("enable", unit))
        if active == "inactive":
            steps.append(("start", unit))
    return receipt, reload_needed, steps


def activate(host, mode, target, user):
    initial = activation_plan(host, target, user)
    receipt, reload_needed, steps = initial
    print("BOOKPILE", target.upper(), "ACTIVATION", mode.upper())
    print("Verified host files, private metadata, images, containers and API readiness.")
    if reload_needed or steps:
        print("The installer will reload systemd definitions before activation.")
    for action, unit in steps:
        print(action, unit)
    if not steps and not reload_needed:
        print("Socket and timers enabled and active. Check scheduled results separately.")
        return
    print("Persistent timers may immediately run backups, maintenance, retention and alerts.")
    if mode != "apply":
        return
    if not sys.stdin.isatty() or input("Type ACTIVATE " + target.upper() + " to proceed: ") != (
            "ACTIVATE " + target.upper()):
        raise host.Blocked("activation not confirmed")
    if activation_plan(host, target, user) != initial:
        raise host.Blocked("activation plan changed; inspect again")
    host.run("systemctl", "daemon-reload")
    if activation_plan(host, target, user) != (receipt, False, steps):
        raise host.Blocked("loaded units changed; inspect again")
    if receipt.kind == "CREATE":
        host.execute(receipt)
    for action, unit in steps:
        print("Applying", action, unit, flush=True)
        if action == "enable":
            host.run("systemctl", "enable", unit)
        else:
            host.run("systemctl", "start", unit)
            if unit == SOCKET:
                socket_ready(host, "run/bookpile-console-evidence/evidence.sock", 0, 10001, 0o660)
    record, dirty, pending = activation_plan(host, target, user)
    if record.kind != "KEEP" or dirty or pending:
        raise host.Blocked("activation incomplete; inspect before retrying")
    print("Socket and timers enabled and active. Check scheduled results separately.")
