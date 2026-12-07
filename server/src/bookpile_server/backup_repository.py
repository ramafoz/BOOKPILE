"""Off-site repository boundary for encrypted operational snapshots."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from os import urandom
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from .config import Settings


def validate_backup_key(key: str) -> str:
    path = PurePosixPath(key)
    if not key or key.startswith("/") or "\\" in key or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Invalid backup repository key")
    return path.as_posix()


@dataclass(frozen=True)
class BackupObjectVersion:
    key: str
    version_id: str | None
    is_delete_marker: bool = False


class BackupRepository(Protocol):
    def put_file(self, key: str, source: Path, *, sha256: str) -> None: ...
    def get_file(self, key: str, target: Path, *, sha256: str) -> None: ...
    def put_bytes(self, key: str, content: bytes) -> None: ...
    def get_bytes(self, key: str, *, version_id: str | None = None) -> bytes: ...
    def list_keys(self, prefix: str) -> list[str]: ...
    def list_versions(self, prefix: str) -> list[BackupObjectVersion]: ...
    def retention_until(self, version: BackupObjectVersion) -> datetime | None: ...
    def delete_keys(self, keys: list[str]) -> None: ...
    def delete_versions(self, versions: list[BackupObjectVersion]) -> None: ...


class S3BackupRepository:
    checksum_metadata_key = "bookpile-sha256"
    compliance_probe_key = re.compile(r"_compliance-probe/[0-9a-f]{32}\.bin")

    def __init__(self, client: Any, *, bucket: str, prefix: str, object_lock_days: int = 0) -> None:
        self._client = client
        self._bucket = bucket
        self._prefix = prefix.strip("/")
        self._object_lock_days = object_lock_days

    @classmethod
    def from_settings(cls, settings: "Settings") -> "S3BackupRepository":
        secret = settings.operational_backup_s3_secret_access_key
        client = boto3.client(
            "s3",
            endpoint_url=settings.operational_backup_s3_endpoint_url,
            region_name=settings.operational_backup_s3_region,
            aws_access_key_id=settings.operational_backup_s3_access_key_id,
            aws_secret_access_key=secret.get_secret_value() if secret else None,
            use_ssl=True,
            config=Config(
                signature_version="s3v4",
                connect_timeout=settings.private_object_s3_connect_timeout_seconds,
                read_timeout=settings.private_object_s3_read_timeout_seconds,
                max_pool_connections=settings.private_object_s3_max_connections,
                retries={"max_attempts": settings.private_object_s3_max_attempts, "mode": "standard"},
                # Some S3-compatible services attach checksums to 5xx responses.
                # Optional validation can prevent the SDK from parsing and retrying
                # those errors. BOOKPILE verifies the SHA-256 of every download.
                response_checksum_validation="when_required",
                s3={"addressing_style": settings.private_object_s3_addressing_style},
            ),
        )
        return cls(
            client,
            bucket=settings.operational_backup_s3_bucket or "",
            prefix=settings.operational_backup_s3_prefix,
            object_lock_days=(
                settings.operational_backup_retention_days
                if settings.operational_backup_object_lock_enabled
                else 0
            ),
        )

    def check_ready(self) -> None:
        self._client.head_bucket(Bucket=self._bucket)
        if self._object_lock_days:
            versioning = self._client.get_bucket_versioning(Bucket=self._bucket)
            lock = self._client.get_object_lock_configuration(Bucket=self._bucket)
            object_lock_enabled = lock.get("ObjectLockConfiguration", {}).get(
                "ObjectLockEnabled"
            )
            if versioning.get("Status") != "Enabled" or object_lock_enabled != "Enabled":
                raise OSError("Backup bucket requires versioning and Object Lock")

    def probe_compliance_lock(self, *, byte_size: int = 1024) -> dict[str, str | int]:
        """Prove that a provider preserves and enforces per-version COMPLIANCE lock."""
        if self._object_lock_days < 1:
            raise RuntimeError("Compliance-lock probe requires a positive retention period")
        self.check_ready()
        content = urandom(byte_size)
        digest = sha256(content).hexdigest()
        logical_key = f"_compliance-probe/{uuid4().hex}.bin"
        remote_key = self._remote(logical_key)
        response = self._client.put_object(
            Bucket=self._bucket,
            Key=remote_key,
            Body=content,
            Metadata={self.checksum_metadata_key: digest},
            **self._lock_args(),
        )
        version_id = response.get("VersionId")
        if not version_id:
            raise OSError("Object Lock probe upload did not return a version ID")
        head = self._client.head_object(
            Bucket=self._bucket,
            Key=remote_key,
            VersionId=version_id,
        )
        retain_until = head.get("ObjectLockRetainUntilDate")
        if (
            int(head.get("ContentLength", -1)) != byte_size
            or head.get("Metadata", {}).get(self.checksum_metadata_key) != digest
            or head.get("ObjectLockMode") != "COMPLIANCE"
            or not isinstance(retain_until, datetime)
            or retain_until <= datetime.now(UTC)
        ):
            raise OSError("Provider did not preserve the expected COMPLIANCE lock")
        try:
            self._client.delete_object(
                Bucket=self._bucket,
                Key=remote_key,
                VersionId=version_id,
            )
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            if code not in {"AccessDenied", "InvalidRequest"}:
                raise
        else:
            raise OSError("Provider allowed deletion during COMPLIANCE retention")
        self._client.head_object(Bucket=self._bucket, Key=remote_key, VersionId=version_id)
        return {
            "verified_bytes": byte_size,
            "key": logical_key,
            "version_id": version_id,
            "retain_until": retain_until.isoformat(),
        }

    def delete_expired_compliance_probe(self, key: str, version_id: str) -> dict[str, str | bool]:
        """Delete only one exact, expired version created by the lock probe."""
        logical_key = validate_backup_key(key)
        if not self.compliance_probe_key.fullmatch(logical_key):
            raise ValueError("Cleanup is restricted to BOOKPILE compliance-probe keys")
        if not version_id or len(version_id) > 512:
            raise ValueError("A valid compliance-probe version ID is required")
        remote_key = self._remote(logical_key)
        head = self._client.head_object(
            Bucket=self._bucket,
            Key=remote_key,
            VersionId=version_id,
        )
        retain_until = head.get("ObjectLockRetainUntilDate")
        if head.get("ObjectLockMode") != "COMPLIANCE" or not isinstance(retain_until, datetime):
            raise OSError("Object is not a versioned COMPLIANCE probe")
        if retain_until > datetime.now(UTC):
            raise RuntimeError("Compliance-probe retention has not expired")
        self._client.delete_object(
            Bucket=self._bucket,
            Key=remote_key,
            VersionId=version_id,
        )
        try:
            self._client.head_object(
                Bucket=self._bucket,
                Key=remote_key,
                VersionId=version_id,
            )
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}:
                raise
        else:
            raise OSError("Provider retained the compliance-probe version after deletion")
        return {"deleted": True, "key": logical_key, "version_id": version_id}

    def _lock_args(self) -> dict:
        if not self._object_lock_days:
            return {}
        return {
            "ObjectLockMode": "COMPLIANCE",
            "ObjectLockRetainUntilDate": datetime.now(UTC) + timedelta(days=self._object_lock_days),
        }

    def _remote(self, key: str) -> str:
        return f"{self._prefix}/{validate_backup_key(key)}"

    def _logical(self, key: str) -> str | None:
        prefix = f"{self._prefix}/"
        return validate_backup_key(key.removeprefix(prefix)) if key.startswith(prefix) else None

    def put_file(self, key: str, source: Path, *, sha256: str) -> None:
        with source.open("rb") as stream:
            self._client.upload_fileobj(
                stream,
                self._bucket,
                self._remote(key),
                ExtraArgs={
                    "ContentType": "application/octet-stream",
                    "Metadata": {self.checksum_metadata_key: sha256},
                    **self._lock_args(),
                },
            )
        head = self._client.head_object(Bucket=self._bucket, Key=self._remote(key))
        stored_hash = head.get("Metadata", {}).get(self.checksum_metadata_key)
        if int(head["ContentLength"]) != source.stat().st_size or stored_hash != sha256:
            try:
                self._client.delete_object(Bucket=self._bucket, Key=self._remote(key))
            except Exception:
                pass
            raise OSError("Off-site backup write verification failed")

    def get_file(self, key: str, target: Path, *, sha256: str) -> None:
        from hashlib import sha256 as new_hash

        temporary = target.with_suffix(target.suffix + ".partial")
        temporary.parent.mkdir(parents=True, exist_ok=True)
        try:
            with temporary.open("wb") as stream:
                self._client.download_fileobj(self._bucket, self._remote(key), stream)
            digest = new_hash()
            with temporary.open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    digest.update(chunk)
            if digest.hexdigest() != sha256:
                raise OSError("Off-site backup download verification failed")
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def put_bytes(self, key: str, content: bytes) -> None:
        from hashlib import sha256
        digest = sha256(content).hexdigest()
        self._client.put_object(
            Bucket=self._bucket,
            Key=self._remote(key),
            Body=content,
            Metadata={self.checksum_metadata_key: digest},
            **self._lock_args(),
        )
        if self.get_bytes(key) != content:
            try:
                self._client.delete_object(Bucket=self._bucket, Key=self._remote(key))
            except Exception:
                pass
            raise OSError("Off-site backup marker verification failed")

    def get_bytes(self, key: str, *, version_id: str | None = None) -> bytes:
        from hashlib import sha256
        arguments = {"Bucket": self._bucket, "Key": self._remote(key)}
        if version_id is not None:
            arguments["VersionId"] = version_id
        response = self._client.get_object(**arguments)
        body = response["Body"]
        try:
            content = body.read()
        finally:
            body.close()
        expected = response.get("Metadata", {}).get(self.checksum_metadata_key)
        if not expected or sha256(content).hexdigest() != expected:
            raise OSError("Off-site backup object verification failed")
        return content

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=self._remote(prefix)):
            for item in page.get("Contents", []):
                logical = self._logical(item["Key"])
                if logical is not None:
                    keys.append(logical)
        return sorted(keys)

    def list_versions(self, prefix: str) -> list[BackupObjectVersion]:
        versions: list[BackupObjectVersion] = []
        paginator = self._client.get_paginator("list_object_versions")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=self._remote(prefix)):
            for collection, is_delete_marker in (("Versions", False), ("DeleteMarkers", True)):
                for item in page.get(collection, []):
                    logical = self._logical(item["Key"])
                    version_id = item.get("VersionId")
                    if logical is not None and version_id:
                        versions.append(BackupObjectVersion(logical, version_id, is_delete_marker))
        return sorted(versions, key=lambda item: (item.key, item.is_delete_marker, item.version_id or ""))

    def retention_until(self, version: BackupObjectVersion) -> datetime | None:
        if version.is_delete_marker:
            return None
        if version.version_id is None:
            raise ValueError("S3 retention lookup requires an exact version ID")
        head = self._client.head_object(
            Bucket=self._bucket,
            Key=self._remote(version.key),
            VersionId=version.version_id,
        )
        retain_until = head.get("ObjectLockRetainUntilDate")
        if self._object_lock_days and (
            head.get("ObjectLockMode") != "COMPLIANCE"
            or not isinstance(retain_until, datetime)
        ):
            raise OSError("Backup object version has no COMPLIANCE retention timestamp")
        return retain_until if isinstance(retain_until, datetime) else None

    def delete_versions(self, versions: list[BackupObjectVersion]) -> None:
        for offset in range(0, len(versions), 1000):
            batch = versions[offset:offset + 1000]
            if not batch:
                continue
            if any(item.version_id is None for item in batch):
                raise ValueError("S3 version deletion requires an exact version ID")
            response = self._client.delete_objects(
                Bucket=self._bucket,
                Delete={
                    "Objects": [
                        {"Key": self._remote(item.key), "VersionId": item.version_id}
                        for item in batch
                    ],
                    "Quiet": True,
                },
            )
            errors = response.get("Errors", [])
            if errors:
                codes = sorted({str(item.get("Code", "Unknown")) for item in errors})
                raise OSError(f"Off-site backup version deletion failed: {', '.join(codes)}")

    def delete_keys(self, keys: list[str]) -> None:
        requested = set(keys)
        versions: list[BackupObjectVersion] = []
        for key in sorted(requested):
            versions.extend(item for item in self.list_versions(key) if item.key == key)
        self.delete_versions(versions)
