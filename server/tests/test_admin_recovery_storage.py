"""Storage invariants only: these tests do not implement recovery authorization."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from bookpile_server.models import PlatformAdminRecoveryCode, PlatformAdminRecoveryState, PlatformRole, User


@pytest.fixture
def administrator(session):
    user = User(username="recovery-fixture", email="recovery@example.test", password_hash="unused")
    session.add(user)
    session.flush()
    session.add(PlatformRole(user_id=user.id, role="SYSTEM_ADMIN"))
    session.commit()
    return user.id


def test_storage_requires_an_explicit_platform_assignment(session):
    user = User(username="ordinary-fixture", email="ordinary@example.test", password_hash="unused")
    session.add(user)
    session.commit()
    for target in (user.id, uuid4()):
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(PlatformAdminRecoveryCode(user_id=target, code_hash=b"a" * 32))
            session.flush()


@pytest.mark.parametrize("digest", [b"", b"a" * 31, b"a" * 33])
def test_storage_rejects_invalid_digest_lengths(session, administrator, digest):
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(PlatformAdminRecoveryCode(user_id=administrator, code_hash=digest))
        session.flush()


def test_storage_rejects_duplicate_and_backdated_consumption(session, administrator):
    now = datetime.now(UTC)
    session.add(PlatformAdminRecoveryCode(user_id=administrator, code_hash=b"a" * 32, created_at=now))
    session.commit()
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(PlatformAdminRecoveryCode(user_id=administrator, code_hash=b"a" * 32))
        session.flush()
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(PlatformAdminRecoveryCode(
            user_id=administrator, code_hash=b"b" * 32, created_at=now,
            consumed_at=now - timedelta(seconds=1),
        ))
        session.flush()


def test_role_revocation_and_reenrolment_do_not_revive_codes(session, administrator):
    session.add(PlatformAdminRecoveryCode(user_id=administrator, code_hash=b"a" * 32))
    session.add(PlatformAdminRecoveryState(user_id=administrator, failed_attempts=4, pending_recovery=uuid4()))
    session.commit()
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == administrator))
    session.commit()
    session.add(PlatformRole(user_id=administrator, role="SYSTEM_ADMIN"))
    session.commit()
    assert session.scalar(select(PlatformAdminRecoveryCode)) is None
    assert session.scalar(select(PlatformAdminRecoveryState)) is None
    assert session.get(User, administrator) is not None


def test_recovery_state_requires_role_and_bounds_failed_attempts(session, administrator):
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(PlatformAdminRecoveryState(user_id=uuid4()))
        session.flush()
    for attempts in (-1, 6):
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(PlatformAdminRecoveryState(user_id=administrator, failed_attempts=attempts))
            session.flush()
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(PlatformAdminRecoveryState(user_id=administrator, email_failed_attempts=attempts))
            session.flush()
