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
        conn.execute("GRANT UPDATE ON public.books TO bookpile_backup")
    with pytest.raises(RuntimeError):
        install()
