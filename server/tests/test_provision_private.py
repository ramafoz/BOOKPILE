"""Synthetic inputs and temporary files only. No host or provider calls."""

import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

SPEC = importlib.util.spec_from_file_location(
    "private", Path(__file__).parents[1] / "deploy/provision_private.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def fixture(label):
    if "Healthchecks" in label:
        return str(uuid4())
    return {
        "BOOKPILE_SERVER_DEPLOYMENT_REVISION": "a" * 40,
        "Final bare production hostname": "library.fixture.test",
        "Reviewed private Docker network CIDR": "172.20.0.0/24",
        "BOOKPILE_SERVER_ERROR_REPORTING_DSN": "https://synthetic@sentry.fixture.test/5",
        "BOOKPILE_SERVER_SMTP_HOST": "smtp.fixture.test",
        "BOOKPILE_SERVER_SMTP_FROM_EMAIL": "BOOKPILE <from@fixture.test>",
        "BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL": "admin@fixture.test",
        "BOOKPILE_SERVER_ACCOUNT_REVIEW_EMAIL": "review@fixture.test",
        "BOOKPILE_TLS_EMAIL": "tls@fixture.test",
        "BOOKPILE_REHEARSAL_HASH": "$2a$12$" + "x" * 53,
        "Application S3 ENDPOINT_URL": "https://source.fixture.test",
        "Encrypted backup destination ENDPOINT_URL": "https://archive.fixture.test",
    }.get(label, uuid4().hex)


def test_separation_and_consistency():
    files = dict(module.generate({}, fixture))
    assert tuple(files) == module.FILES
    assert len(files) == 19
    roles, runtime, backup, deploy = [
        module.parse(files[name].decode()) for name in
        (module.ROLES, module.RUNTIME, ".env.backup", ".env.production")]
    assert "BOOKPILE_RUNTIME_ENV_FILE" not in deploy
    assert deploy["BOOKPILE_A3_RUNTIME_ENV_FILE"] == module.RUNTIME
    assert deploy["BOOKPILE_ENV_FILE"] == module.RUNTIME
    compose = (module.DEPLOY.parent / "compose.production.yaml").read_text()
    assert "${BOOKPILE_RUNTIME_ENV_FILE:-${BOOKPILE_ENV_FILE:-.env.production}}" in compose
    assert deploy["BOOKPILE_A3_DATABASE_ROLES_ENABLED"] == "true"
    assert runtime[module.DB] == deploy[module.APP + "APP_DATABASE_URL"] == module.database(
        "bookpile_app", roles["BOOKPILE_DATABASE_APP_PASSWORD"])
    assert "bookpile_backup:" in backup[module.DB]
    assert deploy["BOOKPILE_POSTGRES_PASSWORD"] not in str(runtime)
    assert "MIGRATOR" not in str(runtime) and "REHEARSAL" not in str(runtime)
    assert backup[module.SOURCE + "BUCKET"] == runtime[module.SOURCE + "BUCKET"]
    assert backup[module.SOURCE + "SECRET_ACCESS_KEY"] != runtime[module.SOURCE + "SECRET_ACCESS_KEY"]
    assert "SMTP_PASSWORD" not in str(backup)
    for role, name in module.AUDITS.items():
        key = "BOOKPILE_DATABASE_ADMIN_AUDIT_" + role.upper() + "_PASSWORD"
        assert roles[key].encode() in files[name]
        assert roles[key] not in str(runtime)
    assert all(b"replace-" not in data for data in files.values())


def test_resume_at_every_boundary():
    completed = {}
    for index, name in enumerate(module.FILES):
        blocks = dict(module.generate(completed, fixture))
        assert list(blocks.items())[:index] == list(completed.items())
        completed[name] = blocks[name]
    assert dict(module.generate(completed, pytest.fail)) == completed


@pytest.mark.parametrize("label,value", [
    ("Final bare production hostname", "staging.bookpile.gal"),
    ("BOOKPILE_REHEARSAL_HASH", "plaintext"),
    ("BOOKPILE_SERVER_SMTP_PASSWORD", "fault\nEXTRA=1"),
    ("BOOKPILE_SERVER_SMTP_USERNAME", "replace-me"),
    ("BOOKPILE_SERVER_ERROR_REPORTING_DSN", "http://insecure.test"),
    ("Application S3 ENDPOINT_URL", "http://insecure.test"),
    ("Reviewed private Docker network CIDR", "0.0.0.0/0"),
    ("Healthchecks backup UUID (without URL)", "not-a-uuid"),
])
def test_bad_input(label, value):
    with pytest.raises(ValueError):
        list(module.generate({}, lambda key: value if key == label else fixture(key)))


def test_reused_key_refused():
    with pytest.raises(ValueError):
        list(module.generate({}, lambda key: "shared" if "ACCESS_KEY_ID" in key else fixture(key)))


def test_read_only_and_tamper(monkeypatch, capsys):
    disk = {}
    monkeypatch.setattr(module, "read_private", lambda directory, name, uid, gid: disk.get(name))
    targets = dict.fromkeys(module.FILES, (1, 0, 0))
    module.prepare(1, targets, "plan", pytest.fail)
    assert not disk
    disk[module.ROLES] = b"unrecognized"
    with pytest.raises(ValueError):
        module.prepare(1, targets, "apply", pytest.fail)
    assert "unrecognized" not in capsys.readouterr().out


@pytest.mark.skipif(os.name != "posix", reason="Linux private directory handles")
def test_real_private_files(tmp_path, monkeypatch, capsys):
    if os.getuid() != 0:
        original = module.read_private

        def local_read(directory, name, uid, gid):
            return original(directory, name, os.getuid(), os.getgid())

        monkeypatch.setattr(module, "read_private", local_read)
    monkeypatch.setattr(module.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "CONFIGURE PRODUCTION")
    fd = os.open(tmp_path, os.O_DIRECTORY)
    try:
        targets = dict.fromkeys(module.FILES, (fd, os.getuid(), os.getgid()))
        module.prepare(fd, targets, "apply", fixture)
        snapshot = module.snapshot(fd, targets)
        module.prepare(fd, targets, "apply", pytest.fail)
        assert module.snapshot(fd, targets) == snapshot
        assert "fixture.test" not in capsys.readouterr().out
        key = tmp_path / module.KEY
        key.chmod(0o644)
        with pytest.raises(ValueError):
            module.prepare(fd, targets, "inspect", pytest.fail)
        key.chmod(0o600)
        key.write_bytes(b"x" * 32)
        with pytest.raises(ValueError):
            module.prepare(fd, targets, "apply", pytest.fail)
    finally:
        os.close(fd)


def test_application_accepts_generated_runtime():
    from bookpile_server.config import Settings

    values = module.parse(dict(module.generate({}, fixture))[module.RUNTIME].decode())
    settings = Settings(_env_file=None, **{
        k.removeprefix(module.APP).lower(): v for k, v in values.items()
    })
    assert settings.environment == "production"
    assert settings.session_cookie_secure and not settings.api_docs_enabled


def test_resume_after_input_interruption(monkeypatch, capsys):
    disk = {}
    targets = dict.fromkeys(module.FILES, (1, 0, 0))
    monkeypatch.setattr(module, "read_private", lambda directory, name, uid, gid: disk.get(name))
    monkeypatch.setattr(module.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "CONFIGURE PRODUCTION")

    def save(private, destination, name, content):
        assert name not in disk
        disk[name] = content
        disk[module.RECEIPT] = disk.get(module.RECEIPT, b"") + module.digest(content)

    def interrupted(label):
        if label == "BOOKPILE_TLS_EMAIL":
            raise KeyboardInterrupt
        return fixture(label)

    monkeypatch.setattr(module, "save", save)
    with pytest.raises(KeyboardInterrupt):
        module.prepare(1, targets, "apply", interrupted)
    original = disk[".env.backup"]
    module.prepare(1, targets, "apply", fixture)
    assert original == disk[".env.backup"]
    assert "fixture.test" not in capsys.readouterr().out
    del disk[module.KEY]
    with pytest.raises(ValueError):
        module.prepare(1, targets, "apply", pytest.fail)


def test_refuse_confirmation(monkeypatch):
    monkeypatch.setattr(module, "read_private", lambda *args: None)
    monkeypatch.setattr(module.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "CONFIGURE STAGING")
    with pytest.raises(ValueError):
        module.prepare(1, dict.fromkeys(module.FILES, (1, 0, 0)), "apply", pytest.fail)
