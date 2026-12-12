"""Internal recovery transactions, exercised with synthetic administrators."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import select

from bookpile_server.models import (
    PlatformAdminAccess, PlatformAdminRecoveryCode, PlatformAdminRecoveryState, PlatformRole, User, UserSession,
)
from bookpile_server.platform_recovery import (
    RecoveryRequest, _activate_confirmed_material, _emergency_with_confirmed_email,
    _record_recovery_attempt, _record_recovery_failure, _recover_with_confirmed_email, _reissue_confirmed_email,
)
from bookpile_server.recovery_material import EncryptedRecoveryMaterial
from bookpile_server.services.auth import hash_session_secret


@pytest.fixture
def recovery_setup(session, monkeypatch):
    now = datetime.now(UTC)
    user = User(username="recovery-user", email="recovery@example.test", password_hash="unused",
                state="active", email_verified_at=now)
    session.add(user)
    session.flush()
    session.add(PlatformRole(user_id=user.id, role="SYSTEM_ADMIN"))
    session.flush()
    parent = UserSession(user_id=user.id, token_hash="d" * 64, csrf_token_hash="e" * 64,
                         last_seen_at=now, expires_at=now + timedelta(minutes=10),
                         absolute_expires_at=now + timedelta(hours=1))
    session.add(parent)
    session.flush()
    session.add(PlatformAdminAccess(
        user_id=user.id, bootstrap_hash="a" * 64, bootstrap_expires_at=now,
        credential_id=b"old-key", public_key=b"old-public-key", sign_count=2,
        session_hash="b" * 64, csrf_hash="c" * 64, parent_session_id=parent.id,
        last_active_at=now, absolute_expires_at=now + timedelta(minutes=10),
        step_up_session_hash="b" * 64, step_up_verified_at=now,
    ))
    code = bytes(range(16))
    session.add(PlatformAdminRecoveryCode(user_id=user.id, code_hash=sha256(code).digest()))
    session.commit()
    recorded = []
    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction",
                        lambda _connection, entry: recorded.append(entry))
    request = RecoveryRequest(user.id, "test-operator", "incident-response", uuid4())
    return request, code.hex(), recorded


def recover(session, request, code, *, expires_at=None):
    return _recover_with_confirmed_email(
        session.get_bind(), request, operator_email="independent@example.test",
        confirmation="synthetic-mail-confirmation", recovery_code=code,
        expires_at=expires_at or datetime.now(UTC) + timedelta(minutes=10),
    )


def test_recovery_consumes_code_resets_access_and_binds_confirmation(session, recovery_setup):
    request, code, audit = recovery_setup
    assert recover(session, request, code)
    session.expire_all()
    access = session.get(PlatformAdminAccess, request.target)
    state = session.get(PlatformAdminRecoveryState, request.target)
    digest = session.scalar(select(PlatformAdminRecoveryCode))
    assert digest.consumed_at is not None
    assert state.pending_recovery == request.reference
    assert access.credential_id is access.public_key is access.session_hash is None
    assert access.step_up_verified_at is access.step_up_session_hash is None
    assert access.bootstrap_hash == hash_session_secret("synthetic-mail-confirmation")
    assert audit[-1].result == "succeeded"
    assert code not in repr(audit[-1])
    assert not recover(session, request, code)
    session.expire_all()
    access = session.get(PlatformAdminAccess, request.target)
    access.credential_id = b"replacement-key"
    session.commit()
    assert not recover(session, request, code)


def test_five_wrong_codes_pause_without_consuming_a_valid_code(session, recovery_setup):
    request, code, audit = recovery_setup
    for _ in range(5):
        assert not recover(session, request, "f" * 32)
    assert not recover(session, request, code)
    session.expire_all()
    state = session.get(PlatformAdminRecoveryState, request.target)
    assert state.failed_attempts == 5
    assert state.blocked_until is not None
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is None
    state.blocked_until = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()
    assert recover(session, request, code)
    assert len(audit) == 7


def test_five_wrong_email_confirmations_pause_new_attempts(session, recovery_setup):
    request, code, _audit = recovery_setup
    for _ in range(5):
        assert _record_recovery_attempt(session.get_bind(), request, operator_email="independent@example.test")
        _record_recovery_failure(session.get_bind(), request, wrong_email=True)
    assert not _record_recovery_attempt(session.get_bind(), request, operator_email="independent@example.test")
    assert not recover(session, request, code)  # A previously sent confirmation cannot bypass the pause.
    session.expire_all()
    state = session.get(PlatformAdminRecoveryState, request.target)
    assert state.email_failed_attempts == 5
    blocked_until = state.email_blocked_until
    _record_recovery_failure(session.get_bind(), request, wrong_email=True)
    session.expire_all()
    state = session.get(PlatformAdminRecoveryState, request.target)
    assert state.email_blocked_until == blocked_until
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is None
    state.email_blocked_until = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()
    assert _record_recovery_attempt(session.get_bind(), request, operator_email="independent@example.test")


def test_email_delivery_failure_does_not_count_as_wrong_confirmation(session, recovery_setup):
    request, _code, audit = recovery_setup
    _record_recovery_failure(session.get_bind(), request)
    session.expire_all()
    assert session.get(PlatformAdminRecoveryState, request.target) is None
    assert audit[-1].result == "failed"


def test_expired_confirmation_neither_consumes_nor_counts_code(session, recovery_setup):
    request, code, audit = recovery_setup
    assert not recover(session, request, code, expires_at=datetime.now(UTC) - timedelta(seconds=1))
    session.expire_all()
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is None
    assert session.get(PlatformAdminRecoveryState, request.target).failed_attempts == 0
    assert audit[-1].result == "failed"


def test_audit_failure_rolls_back_credential_and_code(session, recovery_setup, monkeypatch):
    request, code, _audit = recovery_setup

    def fail_audit(_connection, _entry):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", fail_audit)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        recover(session, request, code)
    session.expire_all()
    assert session.get(PlatformAdminAccess, request.target).credential_id == b"old-key"
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is None
    assert session.get(PlatformAdminRecoveryState, request.target) is None


def test_reissue_only_continues_the_same_incomplete_recovery(session, recovery_setup):
    request, code, audit = recovery_setup
    assert recover(session, request, code)
    other = RecoveryRequest(request.target, request.operator, request.reason, uuid4())
    arguments = dict(operator_email="independent@example.test", confirmation="new-synthetic-confirmation",
                     expires_at=datetime.now(UTC) + timedelta(minutes=10))
    assert not _reissue_confirmed_email(session.get_bind(), other, **arguments)
    assert _reissue_confirmed_email(session.get_bind(), request, **arguments)
    session.expire_all()
    access = session.get(PlatformAdminAccess, request.target)
    assert access.bootstrap_hash == hash_session_secret("new-synthetic-confirmation")
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is not None
    assert audit[-1].result == "succeeded"
    access.credential_id = b"replacement-key"
    session.commit()
    assert not _reissue_confirmed_email(session.get_bind(), request, **arguments)


def test_reissue_audit_failure_preserves_previous_confirmation(session, recovery_setup, monkeypatch):
    request, code, _audit = recovery_setup
    assert recover(session, request, code)

    def fail_audit(_connection, _entry):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", fail_audit)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        _reissue_confirmed_email(
            session.get_bind(), request, operator_email="independent@example.test",
            confirmation="new-synthetic-confirmation", expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    session.expire_all()
    assert session.get(PlatformAdminAccess, request.target).bootstrap_hash == hash_session_secret(
        "synthetic-mail-confirmation"
    )


def test_activation_replaces_codes_only_with_current_stepup_and_audit(session, recovery_setup):
    request, code, audit = recovery_setup
    digests = tuple(sha256(bytes([i]) * 16).digest() for i in range(10))
    material = EncryptedRecoveryMaterial(request.reference, b"synthetic ciphertext", digests)
    assert _activate_confirmed_material(session.get_bind(), request, operator_email="independent@example.test",
                                        material=material, confirmation_expires_at=datetime.now(UTC) + timedelta(minutes=10))
    session.expire_all()
    stored = set(session.scalars(select(PlatformAdminRecoveryCode.code_hash)).all())
    assert stored == set(digests)
    assert session.get(PlatformAdminRecoveryState, request.target).active_issuance == request.reference
    assert session.get(PlatformAdminAccess, request.target).step_up_verified_at is None
    assert audit[-1].result == "succeeded"
    assert not _activate_confirmed_material(session.get_bind(), request, operator_email="independent@example.test",
                                            material=material, confirmation_expires_at=datetime.now(UTC) + timedelta(minutes=10))


def test_activation_audit_failure_preserves_previous_set(session, recovery_setup, monkeypatch):
    request, code, _audit = recovery_setup
    material = EncryptedRecoveryMaterial(request.reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))

    def fail_audit(_connection, _entry):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", fail_audit)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        _activate_confirmed_material(session.get_bind(), request, operator_email="independent@example.test",
                                     material=material, confirmation_expires_at=datetime.now(UTC) + timedelta(minutes=10))
    session.expire_all()
    assert session.scalar(select(PlatformAdminRecoveryCode.code_hash)) == sha256(bytes.fromhex(code)).digest()
    assert session.get(PlatformAdminRecoveryState, request.target) is None
    assert session.get(PlatformAdminAccess, request.target).step_up_verified_at is not None


def test_activation_rejects_expired_email_without_changing_codes(session, recovery_setup):
    request, code, _audit = recovery_setup
    material = EncryptedRecoveryMaterial(request.reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))
    assert not _activate_confirmed_material(
        session.get_bind(), request, operator_email="independent@example.test", material=material,
        confirmation_expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    session.expire_all()
    assert session.scalar(select(PlatformAdminRecoveryCode.code_hash)) == sha256(bytes.fromhex(code)).digest()


def test_activation_rejects_revoked_normal_session(session, recovery_setup):
    request, code, _audit = recovery_setup
    access = session.get(PlatformAdminAccess, request.target)
    session.get(UserSession, access.parent_session_id).revoked_at = datetime.now(UTC)
    session.commit()
    material = EncryptedRecoveryMaterial(request.reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))
    assert not _activate_confirmed_material(
        session.get_bind(), request, operator_email="independent@example.test", material=material,
        confirmation_expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    session.expire_all()
    assert session.scalar(select(PlatformAdminRecoveryCode.code_hash)) == sha256(bytes.fromhex(code)).digest()


def test_emergency_invalidates_all_codes_and_requires_independent_mailbox(session, recovery_setup):
    request, code, audit = recovery_setup
    arguments = dict(confirmation="synthetic-mail-confirmation", expires_at=datetime.now(UTC) + timedelta(minutes=10))
    assert not _emergency_with_confirmed_email(session.get_bind(), request,
                                                operator_email="recovery@example.test", **arguments)
    assert _emergency_with_confirmed_email(session.get_bind(), request,
                                            operator_email="independent@example.test", **arguments)
    session.expire_all()
    assert session.scalar(select(PlatformAdminRecoveryCode)) is None
    assert session.get(PlatformAdminAccess, request.target).credential_id is None
    assert session.get(PlatformAdminRecoveryState, request.target).pending_recovery == request.reference
    assert audit[-1].result == "succeeded"


def test_emergency_audit_failure_leaves_old_passkey_and_codes(session, recovery_setup, monkeypatch):
    request, code, _audit = recovery_setup

    def fail_audit(_connection, _entry):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", fail_audit)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        _emergency_with_confirmed_email(session.get_bind(), request, operator_email="independent@example.test",
                                        confirmation="synthetic", expires_at=datetime.now(UTC) + timedelta(minutes=10))
    session.expire_all()
    assert session.get(PlatformAdminAccess, request.target).credential_id == b"old-key"
    assert session.scalar(select(PlatformAdminRecoveryCode)).consumed_at is None


def test_emergency_restarts_recovery_after_restored_incomplete_state(session, recovery_setup):
    request, code, _audit = recovery_setup
    assert recover(session, request, code)
    session.expire_all()
    access = session.get(PlatformAdminAccess, request.target)
    access.bootstrap_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    state = session.get(PlatformAdminRecoveryState, request.target)
    session.delete(state)
    for saved in session.scalars(select(PlatformAdminRecoveryCode)).all():
        session.delete(saved)
    session.commit()
    replacement = RecoveryRequest(request.target, request.operator, request.reason, uuid4())
    assert _emergency_with_confirmed_email(
        session.get_bind(), replacement, operator_email="independent@example.test",
        confirmation="new-synthetic-confirmation", expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    session.expire_all()
    assert session.get(PlatformAdminAccess, request.target).bootstrap_hash == hash_session_secret(
        "new-synthetic-confirmation"
    )
    assert session.get(PlatformAdminRecoveryState, request.target).pending_recovery == replacement.reference
    assert session.scalar(select(PlatformAdminRecoveryCode)) is None
