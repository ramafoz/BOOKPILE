"""Synthetic files only, plus a dedicated disposable PostgreSQL CI service."""

import os
from pathlib import Path
import runpy
import secrets
from types import SimpleNamespace

from alembic.config import Config
import psycopg
import pytest
from sqlalchemy import URL

SERVER = Path(__file__).parents[1]
db = SimpleNamespace(**runpy.run_path(str(SERVER / "deploy/bootstrap_database.py")))
host = SimpleNamespace(**runpy.run_path(str(SERVER / "deploy/provision_database.py")))


def test_migration_environment_is_minimal():
    service = (SERVER / "compose.production.yaml").read_text().split("\n  migrate:")[1].split("\n  api:")[0]
    assert "env_file" not in service and "api-environment" not in service
    assert "BOOKPILE_SERVER_MIGRATOR_DATABASE_URL" in service
    assert "SMTP" not in service and "S3" not in service


def test_only_database_material_crosses_stdin():
    fixture = runpy.run_path(str(SERVER / "tests/test_provision_private.py"))["fixture"]
    files = dict(host.PRIVATE["generate"]({}, fixture))
    data = host.payload(files)
    assert set(data) == {"admin", "passwords"}
    assert set(data["passwords"]) == set(db.GROUPS)
    assert len(set(data["passwords"].values()) | {data["admin"]}) == 6
    assert all(len(value) == 64 for value in data["passwords"].values())


def test_unexpected_container_refused():
    container = {"Image": "test", "Config": {"Labels": {"com.docker.compose.service": "db"}},
                 "HostConfig": {"PortBindings": {}, "NetworkMode": host.NETWORK},
                 "Mounts": [{"Name": host.VOLUME, "Destination": "/var/lib/postgresql/data"}]}
    host.check_container(container, "test")
    with pytest.raises(ValueError):
        host.check_container(container, "other")
    container["HostConfig"]["PortBindings"] = {"5432/tcp": ["published"]}
    with pytest.raises(ValueError):
        host.check_container(container, "test")


@pytest.mark.skipif(os.getenv("BOOKPILE_BOOTSTRAP_TEST") != "1", reason="dedicated CI cluster")
def test_disposable_database(monkeypatch):
    url = URL.create("postgresql+psycopg", username="bookpile_ci", password="ci-bootstrap-only",
                     host="127.0.0.1", port=5434, database="bookpile_bootstrap_test")
    assert url.database.endswith("_test")
    passwords = {role: secrets.token_hex(32) for role in db.GROUPS}
    marker = secrets.token_hex(32)

    def install(token=marker, **options):
        db.install(url, passwords, token, Config(str(SERVER / "alembic.ini")), **options)

    def connect(login):
        return psycopg.connect(host=url.host, port=url.port, dbname=url.database, user=login,
                               password=passwords.get(login, url.password))

    with pytest.raises(RuntimeError):
        install(verify_only=True)
    with monkeypatch.context() as patch:
        def interrupt(*args):
            raise InterruptedError

        patch.setitem(db.install.__globals__, "verify", interrupt)
        with pytest.raises(InterruptedError):
            install()
    with connect(url.username) as conn:
        assert conn.execute("SELECT to_regrole('bookpile_backup'),to_regclass('alembic_version')"
                            ).fetchone() == (None, None)
    install()
    with connect(url.username) as conn:
        versions = conn.execute("SELECT rolname,xmin FROM pg_authid ORDER BY rolname").fetchall()
    install()
    install(verify_only=True)
    with pytest.raises(RuntimeError):
        install(secrets.token_hex(32))
    with connect(url.username) as conn:
        assert versions == conn.execute("SELECT rolname,xmin FROM pg_authid ORDER BY rolname").fetchall()
    for login in db.GROUPS:
        with connect(login) as conn:
            if login in ("bookpile_app", "bookpile_backup"):
                conn.execute("SELECT 1 FROM public.books LIMIT 0")
            if login == "bookpile_backup":
                conn.execute("SELECT 1 FROM admin_audit.entries LIMIT 0")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("DELETE FROM admin_audit.entries WHERE false")
            conn.rollback()
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("DELETE FROM public.platform_roles WHERE false")
    with connect(url.username) as conn:
        conn.execute("GRANT pg_read_all_data TO bookpile_runtime")
    with pytest.raises(RuntimeError):
        install()
    with connect(url.username) as conn:
        conn.execute("REVOKE pg_read_all_data FROM bookpile_runtime")
        conn.execute("GRANT UPDATE ON public.books TO bookpile_backup")
    with pytest.raises(RuntimeError):
        install()


def test_offline_host_sequence(tmp_path, monkeypatch):
    import json

    server = tmp_path / "opt/bookpile/server"
    server.mkdir(parents=True)
    (server / "compose.production.yaml").write_bytes((SERVER / "compose.production.yaml").read_bytes())
    fixture = runpy.run_path(str(SERVER / "tests/test_provision_private.py"))["fixture"]
    selection = (SERVER / "deploy/acceptance/2026.12.30-d174b5cb6c2a.json").read_bytes()
    candidate = json.loads(selection)
    files = dict(host.PRIVATE["generate"]({}, lambda label: (
        candidate["commit"] if label == "BOOKPILE_SERVER_DEPLOYMENT_REVISION" else fixture(label)
    )))
    deployment = host.PRIVATE["parse"](files[".env.production"].decode())
    for service, digest in candidate["images"].items():
        assert deployment[f"BOOKPILE_{service.upper()}_IMAGE"] == host.RELEASE["IMAGE"] + "@" + digest
    records = {host.PRIVATE["RECEIPT"]: b"synthetic"}
    monkeypatch.setitem(host.PRIVATE, "snapshot", lambda *_: files)
    monkeypatch.setitem(host.PRIVATE, "read_private", lambda fd, name, *_: records.get(name))
    with pytest.raises(ValueError):
        host.selected_api(None, files)
    records["production-release.json"] = selection
    with pytest.raises(ValueError):
        host.selected_api(None, dict(host.PRIVATE["generate"]({}, fixture)))
    monkeypatch.setattr(host.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "DATABASE PRODUCTION")
    changes = []
    volume = None
    container = None

    def run(*cmd):
        nonlocal volume, container
        if "config" in cmd:
            return json.dumps({"services": {k: {"image": k} for k in ("db", "api")}})
        if "image" in cmd:
            return cmd[-1]
        if "volume" in cmd:
            if "ls" in cmd:
                return host.VOLUME if volume else ""
            if "create" in cmd:
                changes.append("volume")
                volume = json.loads(records["database-started"])["marker"]
            return volume
        if "ps" in cmd:
            return "container" if container else ""
        if "network" in cmd:
            return json.dumps([{"Internal": True, "Containers": {"container": {}}}])
        if "inspect" in cmd:
            return json.dumps([container])
        assert cmd[-1] == "db" and "--no-recreate" in cmd and "--no-build" in cmd
        changes.append("create" if "create" in cmd else "up")
        container = {
            "Id": "container", "Image": "db", "Config": {"Labels": {"com.docker.compose.service": "db"}},
            "HostConfig": {"PortBindings": {}, "NetworkMode": host.NETWORK},
            "Mounts": [{"Name": host.VOLUME, "Destination": "/var/lib/postgresql/data"}],
            "NetworkSettings": {"Networks": {host.NETWORK: {"IPAddress": "synthetic"}}},
        }
        return ""

    def installer(cmd, **kwargs):
        assert host.RELEASE["IMAGE"] + "@" + candidate["images"]["api"] in cmd
        data = json.loads(kwargs["input"])
        changes.append("verify" if data["verify_only"] else "install")
        assert data["admin"] not in str(cmd) and data["admin"] not in str(kwargs["env"])
        assert data["marker"] == volume and data["host"] == "synthetic"
        return SimpleNamespace(returncode=0, stdout=b"BOOKPILE_DATABASE_VERIFIED")

    def create(path, mode, content):
        assert mode == 0o600 and path.name not in records
        records[path.name] = content

    machine = SimpleNamespace(ROOT=tmp_path, SERVER=SERVER, ENV={"PATH": ""}, run=run,
                              create_file=create, info=lambda path: records.get(path.name))
    user = SimpleNamespace(name="fixture", home=tmp_path)
    monkeypatch.setattr(host.subprocess, "run", installer)
    host.database(machine, "plan", user, None, None)
    volume = "foreign"
    with pytest.raises(ValueError):
        host.database(machine, "apply", user, None, None)
    assert changes == []
    volume = None
    host.database(machine, "apply", user, None, None)
    host.database(machine, "apply", user, None, None)
    assert changes == ["volume", "create", "up", "install", "create", "up", "verify"]
    volume = "substituted"
    with pytest.raises(ValueError):
        host.database(machine, "apply", user, None, None)
