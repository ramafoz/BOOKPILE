"""Create encrypted recovery material without enabling issuance or recovery.

This module deliberately has no database, logging or CLI access. The caller
must not activate its digests until protected delivery and transactional audit
have completed.
"""

from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
import secrets
import stat
from pathlib import Path
from uuid import UUID, uuid4

from pyrage import passphrase as age_passphrase


@dataclass(frozen=True)
class EncryptedRecoveryMaterial:
    reference: UUID
    ciphertext: bytes = field(repr=False)
    digests: tuple[bytes, ...] = field(repr=False)


def create_recovery_material(password: str) -> EncryptedRecoveryMaterial:
    """Generate ten 128-bit codes and encrypt their only copy in memory."""
    if not isinstance(password, str) or not password.strip():
        raise ValueError("An encryption passphrase is required")

    reference = uuid4()
    # Reject the astronomically unlikely collision instead of producing fewer
    # usable codes than promised or relying on a database uniqueness error.
    codes: set[bytes] = set()
    while len(codes) < 10:
        codes.add(secrets.token_bytes(16))
    ordered = sorted(codes)
    document = {
        "format": "bookpile-server-recovery-codes-v1",
        "reference": str(reference),
        "codes": [code.hex() for code in ordered],
    }
    plaintext = json.dumps(document, indent=2).encode("utf-8") + b"\n"
    ciphertext = age_passphrase.encrypt(plaintext, password)
    return EncryptedRecoveryMaterial(
        reference=reference,
        ciphertext=ciphertext,
        digests=tuple(sha256(code).digest() for code in ordered),
    )


def write_encrypted_recovery_file(material: EncryptedRecoveryMaterial, directory: Path) -> str:
    """Create a ciphertext-only file in an operator-owned private directory.

    This does not activate codes or establish that a copy has been transferred.
    The host implementation requires POSIX directory-relative, no-follow opens;
    unsupported platforms fail closed rather than weakening the file boundary.
    """
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("Protected recovery delivery requires a POSIX host")
    dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    name = f"bookpile-recovery-{material.reference}.age"
    try:
        details = os.fstat(dir_fd)
        if details.st_uid != os.geteuid() or stat.S_IMODE(details.st_mode) & 0o077:
            raise PermissionError("Recovery directory must be private and operator-owned")
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
        try:
            try:
                remaining = memoryview(material.ciphertext)
                while remaining:
                    written = os.write(fd, remaining)
                    if written == 0:
                        raise OSError("Could not finish writing encrypted recovery file")
                    remaining = remaining[written:]
                os.fsync(fd)
            finally:
                os.close(fd)
            os.fsync(dir_fd)
        except BaseException:
            os.unlink(name, dir_fd=dir_fd)
            raise
        return name
    finally:
        os.close(dir_fd)
