from base64 import b64encode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4
from zlib import crc32

import pytest
from botocore.awsrequest import AWSResponse
from botocore.exceptions import ClientError
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from urllib3.response import HTTPResponse

from bookpile_server.backup_crypto import BackupIntegrityError, decrypt_file, encrypt_file
from bookpile_server.backup_repository import BackupObjectVersion, S3BackupRepository
from bookpile_server.cli import operational_backup as backup_cli
from bookpile_server.config import (
    DEVELOPMENT_BACKUP_SECRET,
    DEVELOPMENT_OUTBOX_SECRET,
    Settings,
)
from bookpile_server.cover_storage import FilesystemCoverStorage
from bookpile_server.operational_backup import OperationalBackupService, PostgresTools
from bookpile_server.models import Base
from bookpile_server.private_object_operations import ExpectedPrivateObject


def test_offsite_download_retries_checksum_headers_on_service_error(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        operational_backup_s3_endpoint_url="https://backup.example.test",
        operational_backup_s3_region="test-region",
        operational_backup_s3_bucket="backup-bucket",
        operational_backup_s3_access_key_id="test-access-key",
        operational_backup_s3_secret_access_key=SecretStr("test-secret-key"),
        private_object_s3_max_attempts=2,
    )
    repository = S3BackupRepository.from_settings(settings)
    artefact = b"disposable encrypted bytes"
    error_body = b"<Error><Code>ServiceUnavailable</Code><Message>synthetic</Message></Error>"
    replies = iter(((503, error_body), (200, artefact), (200, b"unexpected bytes")))
    get_statuses = []

    def respond(request, **_):
        if request.method == "HEAD":
            return AWSResponse(
                request.url, 200, {"content-length": str(len(artefact))},
                HTTPResponse(body=BytesIO(), preload_content=False),
            )
        assert request.method == "GET"
        status, content = next(replies)
        get_statuses.append(status)
        checksum = b64encode(crc32(content).to_bytes(4, "big")).decode("ascii")
        return AWSResponse(
            request.url, status,
            {"content-length": str(len(content)), "x-amz-checksum-crc32": checksum},
            HTTPResponse(body=BytesIO(content), preload_content=False),
        )

    repository._client.meta.events.register("before-send.s3", respond)
    destination = tmp_path / "verified.bpbk"
    expected_hash = sha256(artefact).hexdigest()

    repository.get_file("disposable", destination, sha256=expected_hash)
    assert get_statuses == [503, 200]
    assert destination.read_bytes() == artefact
    with pytest.raises(OSError, match="Off-site backup download verification failed"):
        repository.get_file("disposable", destination, sha256=expected_hash)
    assert destination.read_bytes() == artefact
    assert not destination.with_suffix(".bpbk.partial").exists()


@pytest.mark.parametrize(
    "secret",
    [DEVELOPMENT_BACKUP_SECRET, DEVELOPMENT_OUTBOX_SECRET],
)
def test_backup_cli_rejects_public_development_secrets_before_remote_access(
    monkeypatch, secret: str
) -> None:
    settings = Settings(
        _env_file=None,
        operational_backup_s3_endpoint_url="https://backup.example.test",
        operational_backup_s3_region="test-region",
        operational_backup_s3_bucket="backup-bucket",
        operational_backup_s3_access_key_id="test-access-key",
        operational_backup_s3_secret_access_key=SecretStr("test-secret-key"),
        operational_backup_encryption_secret=SecretStr(secret),
        operational_backup_encryption_key_id="test-key-2026",
    )
    monkeypatch.setattr(backup_cli, "get_settings", lambda: settings)

    def unexpected_remote_access(_settings):
        raise AssertionError("Backup configuration must fail before accessing S3")

    monkeypatch.setattr(backup_cli.S3BackupRepository, "from_settings", unexpected_remote_access)
    with pytest.raises(RuntimeError, match="encryption key and explicit key ID"):
        backup_cli.service_from_settings()


def test_backup_cli_rejects_missing_secret_with_custom_key_id(monkeypatch) -> None:
    settings = Settings(
        _env_file=None,
        operational_backup_s3_endpoint_url="https://backup.example.test",
        operational_backup_s3_region="test-region",
        operational_backup_s3_bucket="backup-bucket",
        operational_backup_s3_access_key_id="test-access-key",
        operational_backup_s3_secret_access_key=SecretStr("test-secret-key"),
        operational_backup_encryption_key_id="test-key-2026",
    )
    monkeypatch.setattr(backup_cli, "get_settings", lambda: settings)

    def unexpected_remote_access(_settings):
        raise AssertionError("Backup configuration must fail before accessing S3")

    monkeypatch.setattr(backup_cli.S3BackupRepository, "from_settings", unexpected_remote_access)
    with pytest.raises(RuntimeError, match="encryption key and explicit key ID"):
        backup_cli.service_from_settings()


class MemoryRepository:
    def __init__(self) -> None:
        self.items: dict[str, bytes] = {}

    def put_file(self, key: str, source: Path, *, sha256: str) -> None:
        content = source.read_bytes()
        assert __import__("hashlib").sha256(content).hexdigest() == sha256
        self.items[key] = content

    def get_file(self, key: str, target: Path, *, sha256: str) -> None:
        content = self.items[key]
        if __import__("hashlib").sha256(content).hexdigest() != sha256:
            raise OSError("corrupt")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def put_bytes(self, key: str, content: bytes) -> None:
        self.items[key] = content

    def get_bytes(self, key: str, *, version_id: str | None = None) -> bytes:
        assert version_id is None
        return self.items[key]

    def list_keys(self, prefix: str) -> list[str]:
        return sorted(key for key in self.items if key.startswith(prefix))

    def list_versions(self, prefix: str) -> list[BackupObjectVersion]:
        return [BackupObjectVersion(key, None) for key in self.list_keys(prefix)]

    def retention_until(self, version: BackupObjectVersion) -> datetime | None:
        return None

    def delete_versions(self, versions: list[BackupObjectVersion]) -> None:
        self.delete_keys([item.key for item in versions])

    def delete_keys(self, keys: list[str]) -> None:
        for key in keys:
            self.items.pop(key, None)


class Body:
    def __init__(self, content: bytes) -> None:
        from io import BytesIO
        self.stream = BytesIO(content)
    def read(self) -> bytes:
        return self.stream.read()
    def close(self) -> None:
        self.stream.close()


class FakeS3:
    def __init__(self) -> None:
        self.items: dict[str, tuple[bytes, dict[str, str]]] = {}
        self.last_upload_args: dict = {}
    def upload_fileobj(self, stream, bucket, key, ExtraArgs) -> None:
        self.last_upload_args = ExtraArgs
        self.items[key] = (stream.read(), ExtraArgs["Metadata"])
    def download_fileobj(self, bucket, key, stream) -> None:
        stream.write(self.items[key][0])
    def head_object(self, Bucket, Key):
        content, metadata = self.items[Key]
        return {"ContentLength": len(content), "Metadata": metadata}
    def put_object(self, Bucket, Key, Body, Metadata, **kwargs):
        self.items[Key] = (Body, Metadata)
    def get_object(self, Bucket, Key):
        content, metadata = self.items[Key]
        return {"Body": Body(content), "Metadata": metadata}
    def delete_object(self, Bucket, Key):
        self.items.pop(Key, None)
    def head_bucket(self, Bucket):
        return {}
    def get_bucket_versioning(self, Bucket):
        return {"Status": "Enabled"}
    def get_object_lock_configuration(self, Bucket):
        return {"ObjectLockConfiguration": {"ObjectLockEnabled": "Enabled"}}


class FakeComplianceS3(FakeS3):
    def __init__(self) -> None:
        super().__init__()
        self.head: dict = {}

    def put_object(self, Bucket, Key, Body, Metadata, **kwargs):
        self.items[Key] = (Body, Metadata)
        self.head = {
            "ContentLength": len(Body),
            "Metadata": Metadata,
            "ObjectLockMode": kwargs["ObjectLockMode"],
            "ObjectLockRetainUntilDate": kwargs["ObjectLockRetainUntilDate"],
        }
        return {"VersionId": "locked-version"}

    def head_object(self, Bucket, Key, VersionId=None):
        assert VersionId == "locked-version"
        return self.head

    def delete_object(self, Bucket, Key, VersionId=None):
        raise ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "retained"}},
            "DeleteObject",
        )


class FakeExpiredComplianceS3(FakeComplianceS3):
    def __init__(self) -> None:
        super().__init__()
        self.deleted = False
        self.head = {
            "ObjectLockMode": "COMPLIANCE",
            "ObjectLockRetainUntilDate": datetime.now(UTC) - timedelta(minutes=1),
        }

    def head_object(self, Bucket, Key, VersionId=None):
        assert Key == "acceptance/_compliance-probe/0123456789abcdef0123456789abcdef.bin"
        assert VersionId == "expired-version"
        if self.deleted:
            raise ClientError(
                {"Error": {"Code": "NoSuchVersion", "Message": "gone"}},
                "HeadObject",
            )
        return self.head

    def delete_object(self, Bucket, Key, VersionId=None):
        assert Key == "acceptance/_compliance-probe/0123456789abcdef0123456789abcdef.bin"
        assert VersionId == "expired-version"
        self.deleted = True


class FakeVersionPaginator:
    def __init__(self, client) -> None:
        self.client = client

    def paginate(self, *, Bucket, Prefix):
        yield {
            "Versions": [item for item in self.client.versions if item["Key"].startswith(Prefix)],
            "DeleteMarkers": [
                item for item in self.client.delete_markers if item["Key"].startswith(Prefix)
            ],
        }


class FakeVersionedS3:
    def __init__(self, *, retain_until: datetime | None = None) -> None:
        marker = b'{"backup_id":"00000000-0000-0000-0000-000000000001","created_at":"2026-01-01T00:00:00+00:00"}'
        self.marker = marker
        self.retain_until = retain_until or datetime(2026, 1, 31, tzinfo=UTC)
        self.versions = [
            {
                "Key": "staging/snapshots/00000000-0000-0000-0000-000000000001/database.bpbk",
                "VersionId": "database-v1",
            },
            {
                "Key": "staging/snapshots/00000000-0000-0000-0000-000000000001/complete.json",
                "VersionId": "marker-v1",
            },
        ]
        self.delete_markers = [
            {
                "Key": "staging/snapshots/00000000-0000-0000-0000-000000000001/complete.json",
                "VersionId": "delete-v1",
            },
        ]
        self.deleted: list[tuple[str, str]] = []
        self.fail_version_id: str | None = None

    def get_paginator(self, name):
        assert name == "list_object_versions"
        return FakeVersionPaginator(self)

    def get_object(self, *, Bucket, Key, VersionId=None):
        assert Key.endswith("/complete.json")
        assert VersionId == "marker-v1"
        return {
            "Body": Body(self.marker),
            "Metadata": {"bookpile-sha256": sha256(self.marker).hexdigest()},
        }

    def head_object(self, *, Bucket, Key, VersionId=None):
        assert any(
            item["Key"] == Key and item["VersionId"] == VersionId
            for item in self.versions
        )
        return {
            "ObjectLockMode": "COMPLIANCE",
            "ObjectLockRetainUntilDate": self.retain_until,
        }

    def delete_objects(self, *, Bucket, Delete):
        if self.fail_version_id and any(
            item["VersionId"] == self.fail_version_id for item in Delete["Objects"]
        ):
            return {"Errors": [{"Code": "InternalError"}]}
        for item in Delete["Objects"]:
            assert "VersionId" in item
            pair = (item["Key"], item["VersionId"])
            self.deleted.append(pair)
            self.versions = [
                version
                for version in self.versions
                if (version["Key"], version["VersionId"]) != pair
            ]
            self.delete_markers = [
                marker
                for marker in self.delete_markers
                if (marker["Key"], marker["VersionId"]) != pair
            ]
        return {}


def object_entry(key: str, content: bytes) -> ExpectedPrivateObject:
    return ExpectedPrivateObject(key, len(content), sha256(content).hexdigest())


def create_snapshot(tmp_path: Path, *, now: datetime | None = None, counts: dict[str, int] | None = None):
    repository = MemoryRepository()
    source = FilesystemCoverStorage(tmp_path / "source")
    source.put("covers/a.webp", b"cover-a")
    source.put("profiles/b.webp", b"profile-b")
    expected = [object_entry("covers/a.webp", b"cover-a"), object_entry("profiles/b.webp", b"profile-b")]
    service = OperationalBackupService(repository, encryption_secret="test-secret", staging_root=tmp_path / "staging")

    def dump(path: Path) -> None:
        path.write_bytes(b"postgres-custom-dump")

    result = service.create(
        create_database_dump=dump,
        source_objects=source,
        expected_objects=expected,
        table_counts=counts if counts is not None else {"books": 2, "users": 1},
        schema_revision="0021_email_outbox",
        deployment_revision="git-test",
        now=now,
    )
    return service, repository, result


def test_chunked_encryption_detects_corruption_and_leaves_no_plaintext(tmp_path: Path) -> None:
    source = tmp_path / "plain"
    encrypted = tmp_path / "encrypted"
    restored = tmp_path / "restored"
    source.write_bytes(b"sensitive" * 200_000)
    backup_id = uuid4()
    encrypt_file(source, encrypted, secret="secret", backup_id=backup_id)
    assert b"sensitive" not in encrypted.read_bytes()
    damaged = bytearray(encrypted.read_bytes())
    damaged[-20] ^= 1
    encrypted.write_bytes(damaged)
    with pytest.raises(BackupIntegrityError):
        decrypt_file(encrypted, restored, secret="secret", backup_id=backup_id)
    assert not restored.exists()


def test_complete_snapshot_verifies_and_restores_exact_objects(tmp_path: Path) -> None:
    service, repository, result = create_snapshot(tmp_path)
    assert f"snapshots/{result.backup_id}/complete.json" in repository.items
    assert all(b"covers/a.webp" not in value for value in repository.items.values())

    manifest = service.verify(result.backup_id)
    target = FilesystemCoverStorage(tmp_path / "target")
    service.restore_objects(result.backup_id, target)

    assert manifest["table_counts"] == {"books": 2, "users": 1}
    assert target.read("covers/a.webp") == b"cover-a"
    assert target.read("profiles/b.webp") == b"profile-b"


def test_restore_refuses_nonempty_target(tmp_path: Path) -> None:
    service, _, result = create_snapshot(tmp_path)
    target = FilesystemCoverStorage(tmp_path / "target")
    target.put("existing", b"do-not-touch")
    with pytest.raises(RuntimeError, match="not empty"):
        service.restore_objects(result.backup_id, target)
    assert target.read("existing") == b"do-not-touch"


def test_retention_removes_only_expired_complete_snapshot(tmp_path: Path) -> None:
    old_service, repository, old = create_snapshot(tmp_path / "old", now=datetime.now(UTC) - timedelta(days=31))
    new_source = FilesystemCoverStorage(tmp_path / "new-source")
    new_source.put("covers/a.webp", b"cover-a")
    new_source.put("profiles/b.webp", b"profile-b")
    expected = [object_entry("covers/a.webp", b"cover-a"), object_entry("profiles/b.webp", b"profile-b")]

    def dump(path: Path) -> None:
        path.write_bytes(b"new-dump")

    current = old_service.create(
        create_database_dump=dump,
        source_objects=new_source,
        expected_objects=expected,
        table_counts={},
        schema_revision="head",
        deployment_revision="new",
    )
    removed = old_service.prune(retention_days=30)
    assert removed == [old.backup_id]
    assert any(str(current.backup_id) in key for key in repository.items)
    assert not any(str(old.backup_id) in key for key in repository.items)


def test_s3_retention_removes_exact_versions_and_delete_markers(tmp_path: Path) -> None:
    client = FakeVersionedS3()
    repository = S3BackupRepository(
        client,
        bucket="backup",
        prefix="staging",
        object_lock_days=29,
    )
    service = OperationalBackupService(
        repository,
        encryption_secret="test-secret",
        staging_root=tmp_path,
    )

    removed = service.prune(retention_days=29, now=datetime(2026, 2, 1, tzinfo=UTC))

    assert removed == [UUID("00000000-0000-0000-0000-000000000001")]
    assert client.versions == []
    assert client.delete_markers == []
    assert client.deleted == [
        (
            "staging/snapshots/00000000-0000-0000-0000-000000000001/database.bpbk",
            "database-v1",
        ),
        (
            "staging/snapshots/00000000-0000-0000-0000-000000000001/complete.json",
            "delete-v1",
        ),
        (
            "staging/snapshots/00000000-0000-0000-0000-000000000001/complete.json",
            "marker-v1",
        ),
    ]


def test_s3_retention_defers_snapshot_until_every_version_lock_expires(tmp_path: Path) -> None:
    client = FakeVersionedS3(retain_until=datetime(2026, 2, 2, tzinfo=UTC))
    repository = S3BackupRepository(
        client,
        bucket="backup",
        prefix="staging",
        object_lock_days=29,
    )
    service = OperationalBackupService(
        repository,
        encryption_secret="test-secret",
        staging_root=tmp_path,
    )

    removed = service.prune(retention_days=29, now=datetime(2026, 2, 1, tzinfo=UTC))

    assert removed == []
    assert client.deleted == []
    assert len(client.versions) == 2
    assert len(client.delete_markers) == 1


def test_s3_retention_keeps_completion_version_as_retry_anchor(tmp_path: Path) -> None:
    client = FakeVersionedS3()
    client.fail_version_id = "marker-v1"
    repository = S3BackupRepository(
        client,
        bucket="backup",
        prefix="staging",
        object_lock_days=29,
    )
    service = OperationalBackupService(
        repository,
        encryption_secret="test-secret",
        staging_root=tmp_path,
    )

    with pytest.raises(OSError, match="InternalError"):
        service.prune(retention_days=29, now=datetime(2026, 2, 1, tzinfo=UTC))

    assert client.delete_markers == []
    assert [item["VersionId"] for item in client.versions] == ["marker-v1"]

    client.fail_version_id = None
    assert service.prune(
        retention_days=29,
        now=datetime(2026, 2, 1, tzinfo=UTC),
    ) == [UUID("00000000-0000-0000-0000-000000000001")]
    assert client.versions == []


def test_restored_schema_counts_omit_tables_added_after_snapshot():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num varchar(32))"))
            connection.execute(text("DROP TABLE platform_admin_recovery_codes"))
            counts = backup_cli.table_counts(connection, restored_schema=True)
            assert "platform_admin_recovery_codes" not in counts
            assert "users" in counts
            # Normal backup creation must still reject an unmigrated schema.
            with pytest.raises(OperationalError, match="platform_admin_recovery_codes"):
                backup_cli.table_counts(connection)
    finally:
        engine.dispose()


def test_full_restore_verifies_before_database_restore(tmp_path: Path) -> None:
    service, _, result = create_snapshot(tmp_path)
    target = FilesystemCoverStorage(tmp_path / "restore-target")
    calls: list[bytes] = []

    manifest = service.restore(
        result.backup_id,
        target_objects=target,
        ensure_database_empty=lambda: None,
        restore_database=lambda path: calls.append(path.read_bytes()),
        read_table_counts=lambda: {"books": 2, "users": 1},
    )

    assert calls == [b"postgres-custom-dump"]
    assert manifest["schema_revision"] == "0021_email_outbox"


@pytest.mark.parametrize("remaining_codes,remaining_state,remaining_confirmations,books,accepted", [
    (0, 0, 0, 2, True), (1, 0, 0, 2, False), (0, 1, 0, 2, False),
    (0, 0, 1, 2, False), (0, 0, 0, 1, False),
])
def test_restore_requires_authorization_records_cleared_and_other_counts_unchanged(
    tmp_path, remaining_codes, remaining_state, remaining_confirmations, books, accepted,
):
    counts = {"books": 2, "users": 1, "platform_admin_recovery_codes": 3,
              "platform_admin_recovery_state": 1, "platform_account_confirmations": 1}
    service, _, result = create_snapshot(tmp_path, counts=counts)
    target = FilesystemCoverStorage(tmp_path / "restore-target")

    def restore():
        return service.restore(
            result.backup_id, target_objects=target, ensure_database_empty=lambda: None,
            restore_database=lambda _path: None,
            read_table_counts=lambda: {**counts, "books": books,
                                      "platform_admin_recovery_codes": remaining_codes,
                                      "platform_admin_recovery_state": remaining_state,
                                      "platform_account_confirmations": remaining_confirmations},
        )

    if accepted:
        assert restore()["table_counts"] == counts  # Original evidence stays unchanged.
    else:
        with pytest.raises(RuntimeError, match="table counts"):
            restore()
        assert list(target.iter_objects()) == []


def test_failed_database_restore_removes_objects_written_to_target(tmp_path: Path) -> None:
    service, _, result = create_snapshot(tmp_path)
    target = FilesystemCoverStorage(tmp_path / "restore-target")

    def fail(_: Path) -> None:
        raise RuntimeError("database rejected dump")

    with pytest.raises(RuntimeError, match="rejected"):
        service.restore(
            result.backup_id,
            target_objects=target,
            ensure_database_empty=lambda: None,
            restore_database=fail,
            read_table_counts=lambda: {},
        )
    assert list(target.iter_objects()) == []


def test_s3_repository_verifies_upload_download_and_small_markers(tmp_path: Path) -> None:
    client = FakeS3()
    repository = S3BackupRepository(client, bucket="backups", prefix="offsite")
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.write_bytes(b"encrypted-artefact")
    digest = sha256(source.read_bytes()).hexdigest()
    repository.put_file("snapshots/id/data", source, sha256=digest)
    repository.get_file("snapshots/id/data", target, sha256=digest)
    repository.put_bytes("snapshots/id/complete.json", b"marker")
    assert target.read_bytes() == source.read_bytes()
    assert repository.get_bytes("snapshots/id/complete.json") == b"marker"

    content, metadata = client.items["offsite/snapshots/id/complete.json"]
    client.items["offsite/snapshots/id/complete.json"] = (content + b"x", metadata)
    with pytest.raises(OSError, match="verification"):
        repository.get_bytes("snapshots/id/complete.json")


def test_s3_repository_requires_and_applies_compliance_lock(tmp_path: Path) -> None:
    client = FakeS3()
    repository = S3BackupRepository(client, bucket="backups", prefix="offsite", object_lock_days=29)
    repository.check_ready()
    source = tmp_path / "source"
    source.write_bytes(b"encrypted")
    repository.put_file("snapshots/id/data", source, sha256=sha256(source.read_bytes()).hexdigest())
    assert client.last_upload_args["ObjectLockMode"] == "COMPLIANCE"
    assert client.last_upload_args["ObjectLockRetainUntilDate"] > datetime.now(UTC) + timedelta(days=28)


def test_s3_repository_probe_proves_compliance_delete_is_rejected() -> None:
    repository = S3BackupRepository(
        FakeComplianceS3(),
        bucket="backups",
        prefix="acceptance",
        object_lock_days=1,
    )

    result = repository.probe_compliance_lock()

    assert result["verified_bytes"] == 1024
    assert result["version_id"] == "locked-version"
    assert str(result["key"]).startswith("_compliance-probe/")


def test_s3_repository_deletes_only_the_exact_expired_compliance_probe() -> None:
    client = FakeExpiredComplianceS3()
    repository = S3BackupRepository(
        client,
        bucket="backups",
        prefix="acceptance",
        object_lock_days=1,
    )

    result = repository.delete_expired_compliance_probe(
        "_compliance-probe/0123456789abcdef0123456789abcdef.bin",
        "expired-version",
    )

    assert result["deleted"] is True
    assert client.deleted is True


def test_compliance_probe_cleanup_rejects_non_probe_keys() -> None:
    repository = S3BackupRepository(
        FakeExpiredComplianceS3(),
        bucket="backups",
        prefix="acceptance",
        object_lock_days=1,
    )

    with pytest.raises(ValueError, match="restricted"):
        repository.delete_expired_compliance_probe(
            "snapshots/real-backup/database.dump.enc",
            "expired-version",
        )


def test_postgres_tools_keep_password_out_of_process_arguments(monkeypatch, tmp_path: Path) -> None:
    captured: dict = {}

    def run(command, **kwargs) -> None:
        captured["command"] = command
        captured["environment"] = kwargs["env"]

    monkeypatch.setattr("bookpile_server.operational_backup.subprocess.run", run)
    tools = PostgresTools(
        "postgresql+psycopg://backup:private-password@db:5432/bookpile?sslmode=require"
    )
    tools.dump(tmp_path / "dump", snapshot="snapshot-id")

    assert "private-password" not in " ".join(captured["command"])
    assert captured["environment"]["PGPASSWORD"] == "private-password"
    assert captured["environment"]["PGSSLMODE"] == "require"


def test_postgres_restore_reapplies_the_admin_audit_contract(monkeypatch, tmp_path: Path) -> None:
    commands: list[list[str]] = []
    repaired: list[bool] = []

    monkeypatch.setattr(
        "bookpile_server.operational_backup.subprocess.run",
        lambda command, **_kwargs: commands.append(command),
    )
    monkeypatch.setattr(
        PostgresTools,
        "_restore_admin_audit_contract",
        lambda _self: repaired.append(True),
    )

    PostgresTools(
        "postgresql+psycopg://restore:private-password@db:5432/bookpile"
    ).restore(tmp_path / "database.dump")

    assert commands[0][0] == "pg_restore"
    assert repaired == [True]


def test_backup_freshness_requires_recent_completion_marker(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    service, _, recent = create_snapshot(tmp_path / "recent", now=now - timedelta(hours=24))
    assert service.freshness(now=now).healthy is True
    assert service.freshness(now=now).latest_backup_id == recent.backup_id
    assert service.freshness(now=now + timedelta(hours=2)).healthy is False

    empty = OperationalBackupService(
        MemoryRepository(), encryption_secret="test-secret", staging_root=tmp_path / "empty"
    )
    assert empty.freshness(now=now).healthy is False
