"""First production database only. Never invoke the staging deployment wrapper."""

import json
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
from urllib.parse import urlsplit

PRIVATE = runpy.run_path(str(Path(__file__).with_name("provision_private.py")))
ACCEPTANCE = runpy.run_path(str(Path(__file__).with_name("verify-acceptance.py")))
RELEASE = runpy.run_path(str(Path(__file__).with_name("fetch-release.py")))
PROJECT = "bookpile-production"
VOLUME = PROJECT + "_postgres-data"
NETWORK = PROJECT + "_backend"
LABEL = "gal.bookpile.bootstrap"
DOCKER = ("/usr/bin/docker", "--host=unix:///var/run/docker.sock")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def payload(files):
    roles = PRIVATE["parse"](files[".env.database-roles"].decode())
    backup = PRIVATE["parse"](files[".env.backup"].decode())
    passwords = {"bookpile_backup": urlsplit(backup[PRIVATE["DB"]]).password,
                 "bookpile_app": roles["BOOKPILE_DATABASE_APP_PASSWORD"]}
    for kind in PRIVATE["AUDITS"]:
        key = "BOOKPILE_DATABASE_ADMIN_AUDIT_" + kind.upper() + "_PASSWORD"
        passwords["bookpile_admin_audit_" + kind + "_login"] = roles[key]
    return {"admin": urlsplit(roles["BOOKPILE_DATABASE_MIGRATOR_URL"]).password,
            "passwords": passwords}


def check_container(container, image):
    require(container["Image"] == image
            and container["Config"]["Labels"]["com.docker.compose.service"] == "db"
            and not container["HostConfig"]["PortBindings"]
            and container["HostConfig"]["NetworkMode"] == NETWORK
            and any(m.get("Name") == VOLUME and m["Destination"] == "/var/lib/postgresql/data"
                    for m in container["Mounts"]), "unexpected database container")


def selected_api(private, files):
    raw = PRIVATE["read_private"](private, "production-release.json", 0, 0)
    require(raw, "missing production selection")
    version = json.loads(raw)["version"]
    record = ACCEPTANCE["verify"](version, raw)
    identity = RELEASE["CANDIDATES"][version]
    require(identity == (record["commit"], record["evidence"], record["migration"]),
            "unexpected release")
    for name in (".env.production", PRIVATE["RUNTIME"], ".env.backup"):
        settings = PRIVATE["parse"](files[name].decode())
        require(settings[PRIVATE["APP"] + "DEPLOYMENT_REVISION"] == record["commit"],
                "private revision mismatch")
    return RELEASE["IMAGE"] + "@" + record["images"]["api"]


def database(host, mode, user, private, destinations, *, first_start=None):
    root = host.ROOT / "etc/bookpile"
    server = host.ROOT / "opt/bookpile/server"
    manifest = server / "compose.production.yaml"
    require(manifest.read_bytes() == (host.SERVER / manifest.name).read_bytes(), "manifest differs")
    compose = ("/usr/sbin/runuser", "-u", user.name, "--", "/usr/bin/env", "-i",
               "PATH=" + host.ENV["PATH"], "HOME=" + str(user.home), *DOCKER, "compose",
               "--project-name", PROJECT, "--env-file", str(server / ".env.production"),
               "-f", str(manifest))

    def docker(*args):
        return host.run(*DOCKER, *args)

    def state():
        files = PRIVATE["snapshot"](private, destinations)
        require(tuple(files) == PRIVATE["FILES"], "complete private preparation first")
        api = selected_api(private, files)
        refs = json.loads(host.run(*compose, "config", "--format", "json"))["services"]
        images = [docker("image", "inspect", "--format", "{{.Id}}", ref)
                  for ref in (refs["db"]["image"], api)]
        volumes = docker("volume", "ls", "--format", "{{.Name}}").splitlines()
        containers = docker("ps", "-aq", "--no-trunc", "--filter",
                            "label=com.docker.compose.project=" + PROJECT).splitlines()
        record = PRIVATE["read_private"](private, "database-started", 0, 0)
        sealed = PRIVATE["read_private"](private, "database-verified", 0, 0)
        if record is None:
            require(not sealed and not containers and VOLUME not in volumes,
                    "refusing an existing project or volume")
            return images, None, False, files
        saved = json.loads(record)
        marker = saved["marker"]
        require(re.fullmatch("[a-f0-9]{64}", marker) and saved["images"] == images
                and saved["receipt"] == PRIVATE["digest"](
                    PRIVATE["read_private"](private, PRIVATE["RECEIPT"], 0, 0)).decode(),
                "database inputs changed")
        require(VOLUME in volumes and docker("volume", "inspect", "--format",
                '{{index .Labels "' + LABEL + '"}}', VOLUME) == marker,
                "missing or foreign volume")
        require(not sealed or sealed == record, "verification receipt differs")
        attached = docker("ps", "-aq", "--no-trunc", "--filter", "volume=" + VOLUME).splitlines()
        require(len(containers) <= 1 and containers == attached, "unexpected container")
        if containers:
            check_container(json.loads(docker("inspect", containers[0]))[0], images[0])
        return images, marker, bool(sealed), files

    initial = state()
    images, marker, sealed, files = initial
    if first_start is not None:
        require(sealed and marker, "verified database required")
        return first_start(compose, docker, files, marker, lambda: require(
            state() == initial, "database inputs changed"))
    require(host.info(root / "startup-started") is None, "deployment already started")
    print("PRODUCTION database:", "verify only" if sealed else "resume" if marker else "new")
    print("Only PostgreSQL and a temporary installer may run. No image download.")
    if mode != "apply":
        return
    require(sys.stdin.isatty() and input("Type DATABASE PRODUCTION: ") == "DATABASE PRODUCTION",
            "confirmation required")
    require(initial == state(), "plan changed")
    if marker is None:
        marker = secrets.token_hex(32)
        record = json.dumps({"images": images, "marker": marker,
                             "receipt": PRIVATE["digest"](PRIVATE["read_private"](
                                 private, PRIVATE["RECEIPT"], 0, 0)).decode()}).encode()
        host.create_file(root / "database-started", 0o600, record)
        docker("volume", "create", "--label", LABEL + "=" + marker,
               "--label", "com.docker.compose.project=" + PROJECT,
               "--label", "com.docker.compose.volume=postgres-data", VOLUME)
        state()
    host.run(*compose, "create", "--no-build", "--pull", "never", "--no-recreate", "db")
    state()
    host.run(*compose, "up", "-d", "--no-build", "--pull", "never", "--no-deps",
             "--wait", "--wait-timeout", "120", "--no-recreate", "db")
    state()
    container = json.loads(docker("inspect", PROJECT + "-db-1"))[0]
    check_container(container, images[0])
    network = json.loads(docker("network", "inspect", NETWORK))[0]
    require(network["Internal"] and list(network["Containers"]) == [container["Id"]],
            "database network not isolated")
    address = container["NetworkSettings"]["Networks"][NETWORK]["IPAddress"]
    require(address, "database endpoint unavailable")
    data = dict(payload(files), marker=marker, host=address, verify_only=sealed)
    result = subprocess.run(
        [*DOCKER, "run", "--rm", "-i", "--pull=never", "--network", NETWORK,
         "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
         "--entrypoint", "/opt/bookpile/bin/python", images[1], "-I", "-B",
         "/app/bootstrap_database.py"], env=host.ENV, input=json.dumps(data).encode(),
        capture_output=True, check=False,
    )
    require(result.returncode == 0 and result.stdout.strip() == b"BOOKPILE_DATABASE_VERIFIED",
            "database verification failed")
    if not sealed:
        host.create_file(root / "database-verified", 0o600,
                         PRIVATE["read_private"](private, "database-started", 0, 0))
    print("PostgreSQL verified. Application deployment remains separate.")


def configure(host, mode, target, user):
    def locked(private, destinations):
        try:
            database(host, mode, user, private, destinations)
        except (ValueError, KeyError, TypeError, IndexError, OSError):
            raise host.Blocked("database preparation refused or incomplete; inspect before retrying") from None

    PRIVATE["configure"](host, "inspect", target, user, after_check=locked)
