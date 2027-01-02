"""Operator-confirmed first production startup. Never update an installation."""

import json
from pathlib import Path
import runpy
import sys
import time
from uuid import UUID

HERE = Path(__file__).parent
DB = runpy.run_path(str(HERE / "provision_database.py"))
PRIVATE = DB["PRIVATE"]
ACTIVE = runpy.run_path(str(HERE / "activate_host.py"))
require = DB["require"]
SITE = "https://bookpile.gal"
INTERNAL = ("api", "email-worker", "admin-audit")
# Only add reviewed web digests with direct public login at acceptance.
PUBLIC_WEB = frozenset({
    "sha256:12763332c1e583472efcc4d71498d3f7b617b149ebf97be7d2d1a01e64aee0f8",
})

EMPTY = """
BEGIN READ ONLY;
DO $$
DECLARE t record; used boolean;
BEGIN
  IF (SELECT count(*) FROM public.alembic_version) <> 1
     OR NOT EXISTS (SELECT FROM public.alembic_version WHERE version_num = '{migration}')
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='bookpile_backup'
         AND shobj_description(oid,'pg_authid') = '{marker}')
     OR EXISTS (SELECT FROM public.users)
     OR EXISTS (SELECT FROM admin_audit.entries)
  THEN RAISE EXCEPTION 'database not fresh'; END IF;
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public'
           AND tablename NOT IN ('alembic_version','contributor_roles')
  LOOP
    EXECUTE format('SELECT EXISTS (SELECT FROM public.%I)', t.tablename) INTO used;
    IF used THEN RAISE EXCEPTION 'nonempty'; END IF;
  END LOOP;
END $$;
ROLLBACK;
SELECT 'EMPTY';
"""

OBJECTS = """
from bookpile_server.config import get_settings
from bookpile_server.cover_storage import S3PrivateObjectStorage
s = S3PrivateObjectStorage.from_settings(get_settings())
if not s._prefix:
    raise RuntimeError()
r = s._client.list_objects_v2(Bucket=s._bucket, Prefix=s._prefix+'/', MaxKeys=1)
if r['KeyCount'] != 0 or r['IsTruncated'] or r.get('Contents'):
    raise RuntimeError()
print('EMPTY')
"""


DESTINATION = """
from bookpile_server.config import get_settings
from bookpile_server.backup_repository import S3BackupRepository
s = S3BackupRepository.from_settings(get_settings())
s.check_ready()
r = s._client.list_object_versions(Bucket=s._bucket, Prefix=s._prefix+'/', MaxKeys=1)
if not s._prefix or r['IsTruncated'] or r.get('Versions') or r.get('DeleteMarkers'):
    raise RuntimeError()
print('EMPTY')
"""


def verify_services(docker, ids, services):
    for service in services:
        item = json.loads(docker("inspect", DB["PROJECT"] + "-" + service + "-1"))[0]
        state = item["State"]
        require(item["Image"] == ids[service] and state["Running"]
                and not item["RestartCount"] and not state["Restarting"]
                and (service != "api" or state["Health"]["Status"] == "healthy"),
                "service unavailable or unexpected image")


def public(host, revision):
    def get(path):
        return host.run("/usr/bin/curl", "-q", "-fsS", "--max-time", "8",
                        "--write-out", "\n%{http_code}", SITE + path)

    for _ in range(12):
        try:
            page, code = get("/").rsplit("\n", 1)
            require(code == "200" and 'id="root"' in page and "BOOKPILE" in page, "login")
            for endpoint, expected in (("live", "alive"), ("ready", "ready")):
                body, code = get("/health/" + endpoint).rsplit("\n", 1)
                response = json.loads(body)
                require(code == "200" and response["status"] == expected
                        and response["revision"] == revision, "unhealthy")
            return
        except (host.Blocked, ValueError, KeyError):
            time.sleep(5)
    raise host.Blocked("public login or revision health check failed")


def launch(host, mode, user, private, compose, docker, _files, marker, recheck):
    root = host.ROOT / "etc/bookpile"
    server = ACTIVE["configuration"](host, "production", user)
    raw = PRIVATE["read_private"](private, "production-release.json", 0, 0)
    record = DB["ACCEPTANCE"]["verify"](json.loads(raw)["version"], raw)
    require(record["images"]["web"] in PUBLIC_WEB, "public login release required")
    version = record["version"]
    revision = record["commit"]
    print("PRODUCTION first start", version, revision, SITE)
    print("Empty installation only. Immediate verified backup. No automatic rollback.")
    cli = (*compose, "--profile", "operations", "--profile", "administration")

    def project(*args):
        return host.run(*cli, *args)

    def job(service, *args):
        return project("run", "--rm", "--no-deps", "--pull", "never", "-T", service, *args)

    def up(*services):
        project("up", "-d", "--no-build", "--pull", "never", "--no-deps",
                "--no-recreate", "--wait", "--wait-timeout", "120", *services)

    def preflight():
        recheck()
        git = (*compose[:compose.index(DB["DOCKER"][0])], "/usr/bin/git", "-C", str(server.parent))
        require(host.run(*git, "branch", "--show-current") == "main"
                and not host.run(*git, "status", "--porcelain")
                and host.run(*git, "rev-parse", "HEAD") == host.run(*git, "rev-parse", "origin/main"),
                "clean synchronized main required")
        for path in (root / "startup-started", root / "startup-complete", root / "startup-backup",
                     server.parent / ".bookpile-runtime/deployments"):
            require(host.info(path) is None, "previous deployment")
        require(PRIVATE["read_private"](private, "production-release.json", 0, 0) == raw,
                "selection changed")
        config = json.loads(project("config", "--format", "json"))["services"]
        require(config["web"]["environment"]["BOOKPILE_SITE_ADDRESS"] == SITE
                and not config["web"]["environment"].get("BOOKPILE_REHEARSAL_HASH"),
                "unexpected website")
        ids = {}
        for service in (*INTERNAL, "web", "backup", "maintenance", "admin-audit-verifier"):
            kind = service if service in ("web", "backup") else "api"
            ref = DB["RELEASE"]["IMAGE"] + "@" + record["images"][kind]
            require(config[service]["image"] == ref, "wrong Compose image")
            item = json.loads(docker("image", "inspect", ref))[0]
            require(ref in item["RepoDigests"] and item["Os"] == "linux"
                    and item["Architecture"] == "amd64", "wrong cached image")
            ids[service] = item["Id"]
        sql = EMPTY.format(migration=record["migration"], marker=marker)
        require(docker("exec", DB["PROJECT"] + "-db-1", "psql", "-XqAt", "-U", "bookpile",
                       "-d", "bookpile", "-v", "ON_ERROR_STOP=1", "-c", sql) == "EMPTY",
                "cannot prove empty database")
        return ids

    ids = preflight()
    if mode != "apply":
        print("Local checks only. Private object check runs after confirmation.")
        return
    require(sys.stdin.isatty() and input("Type DEPLOY: ") == "DEPLOY", "confirmation required")
    require(ids == preflight(), "changed plan")
    require(job("api", "python", "-I", "-B", "-c", OBJECTS) == "EMPTY",
            "cannot prove empty object prefix")
    require(project("run", "--rm", "--no-deps", "--pull", "never", "-T", "--entrypoint",
                    "python", "backup", "-I", "-B", "-c", DESTINATION) == "EMPTY",
            "cannot prove new backup destination")
    require(ids == preflight(), "changed plan")
    receipt = dict(version=version, revision=revision, evidence=record["evidence"],
                   images=record["images"])

    def save(name):
        host.create_file(root / name, 0o600, json.dumps(receipt, sort_keys=True).encode())

    save("startup-started")
    up(*INTERNAL)
    verify_services(docker, ids, INTERNAL)
    ACTIVE["socket_ready"](host, "run/bookpile-admin-audit/audit.sock", 10001, 10001, 0o600)
    job("admin-audit-verifier")
    up("web")
    verify_services(docker, ids, (*INTERNAL, "web"))
    result = json.loads(job("backup", "create").splitlines()[-1])
    require(result["verified"] is True, "unverified backup")
    receipt["backup_id"] = str(UUID(result["backup_id"]))
    save("startup-backup")
    public(host, revision)
    require(json.loads(job("maintenance", "bookpile-maintenance", "check", "--deep")
                       .splitlines()[-1])["healthy"] is True, "deep check failed")
    ACTIVE["application"](host, server, "production", user)
    verify_services(docker, ids, (*INTERNAL, "web"))
    save("startup-complete")
    print("First production startup verified. Activation and invitations remain separate.")


def configure(host, mode, target, user):
    def locked(private, destinations):
        def start(*args):
            launch(host, mode, user, private, *args)

        DB["database"](host, mode, user, private, destinations, first_start=start)

    PRIVATE["configure"](host, "inspect", target, user, after_check=locked)
