"""Security properties of the offline recovery material, with synthetic data."""

from hashlib import sha256
import json
import os
import stat

import pytest
from pyrage import DecryptError, passphrase

from bookpile_server.recovery_material import create_recovery_material, write_encrypted_recovery_file


def test_material_is_age_encrypted_and_contains_ten_matching_codes():
    material = create_recovery_material("synthetic passphrase for testing")
    assert material.ciphertext.startswith(b"age-encryption.org/v1\n")
    document = json.loads(passphrase.decrypt(material.ciphertext, "synthetic passphrase for testing"))
    assert document["format"] == "bookpile-server-recovery-codes-v1"
    assert document["reference"] == str(material.reference)
    codes = [bytes.fromhex(code) for code in document["codes"]]
    assert len(codes) == len(set(codes)) == 10
    assert all(len(code) == 16 for code in codes)
    assert tuple(sha256(code).digest() for code in codes) == material.digests
    for code in document["codes"]:
        assert code.encode() not in material.ciphertext
        assert code not in repr(material)
    assert all(digest.hex() not in repr(material) for digest in material.digests)


@pytest.mark.parametrize("password", ["", "  "])
def test_rejects_empty_passphrase(password):
    with pytest.raises(ValueError, match="passphrase"):
        create_recovery_material(password)


def test_wrong_passphrase_does_not_decrypt():
    material = create_recovery_material("synthetic correct passphrase")
    with pytest.raises(DecryptError):
        passphrase.decrypt(material.ciphertext, "synthetic wrong passphrase")


def test_random_collision_does_not_reduce_the_number_of_codes(monkeypatch):
    values = iter([bytes(16), bytes(16), *(i.to_bytes(16, "big") for i in range(1, 10))])
    monkeypatch.setattr("bookpile_server.recovery_material.secrets.token_bytes", lambda size: next(values))
    material = create_recovery_material("synthetic passphrase for testing")
    assert len(set(material.digests)) == 10


@pytest.mark.skipif(os.name != "posix", reason="Protected host delivery requires POSIX")
def test_ciphertext_file_is_private_and_never_overwrites(tmp_path):
    material = create_recovery_material("synthetic passphrase for testing")
    name = write_encrypted_recovery_file(material, tmp_path)
    target = tmp_path / name
    assert target.read_bytes() == material.ciphertext
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        write_encrypted_recovery_file(material, tmp_path)
    assert target.read_bytes() == material.ciphertext


@pytest.mark.skipif(os.name != "posix", reason="Protected host delivery requires POSIX")
def test_ciphertext_file_rejects_shared_or_symlinked_directory(tmp_path):
    material = create_recovery_material("synthetic passphrase for testing")
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(PermissionError):
        write_encrypted_recovery_file(material, shared)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    link = tmp_path / "link"
    link.symlink_to(private, target_is_directory=True)
    with pytest.raises(OSError):
        write_encrypted_recovery_file(material, link)
    assert list(private.iterdir()) == []


@pytest.mark.skipif(os.name != "posix", reason="Protected host delivery requires POSIX")
def test_failed_ciphertext_write_removes_the_incomplete_file(tmp_path, monkeypatch):
    material = create_recovery_material("synthetic passphrase for testing")

    def fail_sync(_fd):
        raise OSError("synthetic storage failure")

    monkeypatch.setattr("bookpile_server.recovery_material.os.fsync", fail_sync)
    with pytest.raises(OSError, match="synthetic storage failure"):
        write_encrypted_recovery_file(material, tmp_path)
    assert list(tmp_path.iterdir()) == []
