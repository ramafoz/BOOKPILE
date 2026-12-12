"""Private host-side recovery transactions; not an exposed recovery command.

The caller must first authenticate the interactive host operator and confirm
the independent email. No web route or CLI may call this transaction until
the complete delivery and confirmation protocol is in place.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .admin_audit import AuditAppend, append_in_transaction
from .models import (
    PlatformAccountConfirmation, PlatformAdminAccess, PlatformAdminRecoveryCode,
    PlatformAdminRecoveryState, PlatformRole, User, UserSession,
)
from .recovery_material import EncryptedRecoveryMaterial
from .services.auth import hash_session_secret, utc_value


@dataclass(frozen=True)
class RecoveryRequest:
    target: UUID
    operator: str
    reason: str
    reference: UUID


def _record_recovery_attempt(engine: Engine, request: RecoveryRequest, *, operator_email: str) -> bool:
    """Record an eligible host attempt before sending a confirmation email."""
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        eligible = bool(user and role and user.state == "active" and user.email_verified_at is not None
                        and user.email.casefold() != operator_email.casefold())
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if eligible else None
        now = datetime.now(UTC)
        if state and state.email_blocked_until:
            if now < utc_value(state.email_blocked_until):
                eligible = False
            else:
                state.email_failed_attempts = 0
                state.email_blocked_until = None
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.recovery_attempt",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="attempted" if eligible else "failed",
        ))
    return eligible


def _record_recovery_failure(engine: Engine, request: RecoveryRequest, *, wrong_email: bool = False) -> None:
    """Record a failed host confirmation without storing a secret."""
    with Session(engine) as session, session.begin():
        if wrong_email:
            user = session.scalar(select(User).where(User.id == request.target).with_for_update())
            role = session.scalar(select(PlatformRole).where(
                PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
            ).with_for_update()) if user else None
            if role:
                state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True)
                if state is None:
                    state = PlatformAdminRecoveryState(user_id=request.target, email_failed_attempts=0)
                    session.add(state)
                    session.flush()
                now = datetime.now(UTC)
                if not state.email_blocked_until or now >= utc_value(state.email_blocked_until):
                    if state.email_blocked_until:
                        state.email_failed_attempts = 0
                        state.email_blocked_until = None
                    state.email_failed_attempts += 1
                    if state.email_failed_attempts >= 5:
                        state.email_blocked_until = now + timedelta(minutes=15)
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.recovery_confirmation",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="failed",
        ))


def _read_issuance_status(engine: Engine, request: RecoveryRequest) -> UUID | None:
    """Audit and return the active non-secret issuance reference, if any."""
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if role else None
        reference = state.active_issuance if state else None
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.recovery_issuance_status",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="succeeded" if role else "failed",
        ))
    return reference


def _code_digest(value: str) -> bytes | None:
    if not isinstance(value, str) or len(value) != 32:
        return None
    try:
        raw = bytes.fromhex(value)
    except ValueError:
        return None
    return sha256(raw).digest() if len(raw) == 16 else None


def _email_blocked(state: PlatformAdminRecoveryState | None, now: datetime) -> bool:
    return bool(state and state.email_blocked_until and now < utc_value(state.email_blocked_until))


def _activate_confirmed_material(
    engine: Engine, request: RecoveryRequest, *, operator_email: str,
    material: EncryptedRecoveryMaterial, confirmation_expires_at: datetime,
) -> bool:
    """Activate a verified offline copy only after host email confirmation.

    The private caller must confirm independent email, the typed operation and
    successful storage of both copies before invoking this function. Existing
    codes are replaced only in the same transaction as the immutable audit.
    """
    if (material.reference != request.reference or len(material.digests) != 10
            or len(set(material.digests)) != 10 or any(len(digest) != 32 for digest in material.digests)):
        raise ValueError("Invalid recovery material")
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        eligible = bool(user and role and user.state == "active" and user.email_verified_at is not None
                        and user.email.casefold() != operator_email.casefold())
        access = session.get(PlatformAdminAccess, request.target, with_for_update=True) if eligible else None
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if access else None
        parent = session.get(UserSession, access.parent_session_id, with_for_update=True) if access and access.parent_session_id else None
        now = datetime.now(UTC)
        authorized = bool(
            access and access.credential_id and access.session_hash and access.step_up_session_hash == access.session_hash
            and access.step_up_verified_at and utc_value(access.step_up_verified_at) <= now
            and now < utc_value(access.step_up_verified_at) + timedelta(minutes=5)
            and access.last_active_at and now < utc_value(access.last_active_at) + timedelta(minutes=15)
            and access.absolute_expires_at and now < utc_value(access.absolute_expires_at)
            and parent and parent.user_id == request.target and parent.revoked_at is None
            and now < utc_value(parent.expires_at) and now < utc_value(parent.absolute_expires_at)
            and now < utc_value(confirmation_expires_at)
            and not _email_blocked(state, now)
        )
        if authorized:
            if state is None:
                state = PlatformAdminRecoveryState(user_id=request.target, failed_attempts=0)
                session.add(state)
            session.execute(delete(PlatformAdminRecoveryCode).where(PlatformAdminRecoveryCode.user_id == request.target))
            session.add_all(PlatformAdminRecoveryCode(user_id=request.target, code_hash=digest)
                            for digest in material.digests)
            state.active_issuance = material.reference
            state.pending_recovery = None
            state.failed_attempts = 0
            state.blocked_until = None
            state.email_failed_attempts = 0
            state.email_blocked_until = None
            access.step_up_session_hash = access.step_up_verified_at = None
            access.step_up_challenge = access.step_up_challenge_expires_at = None
            session.flush()
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.activate_recovery_codes",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="succeeded" if authorized else "failed",
        ))
    return authorized


def _recover_with_confirmed_email(
    engine: Engine, request: RecoveryRequest, *, operator_email: str,
    confirmation: str, expires_at: datetime, recovery_code: str,
) -> bool:
    """Consume one code and reset access with its audit in one transaction.

    The calling protocol must verify the email secret before asking for a code.
    This function is deliberately private and is not an authorization boundary.
    """
    digest = _code_digest(recovery_code)
    with Session(engine) as session, session.begin():
        # All privileged transitions lock the user first, then its role and
        # access/state, so role revocation cannot race a code consumption.
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        eligible = bool(user and role and user.state == "active" and user.email_verified_at is not None
                        and user.email.casefold() != operator_email.casefold())
        access = session.get(PlatformAdminAccess, request.target, with_for_update=True) if eligible else None
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if access else None
        if access and state is None:
            state = PlatformAdminRecoveryState(user_id=request.target, failed_attempts=0)
            session.add(state)
            session.flush()
        now = datetime.now(UTC)
        blocked = bool(state and state.blocked_until and now < utc_value(state.blocked_until))
        candidate = None
        confirmed = bool(confirmation and utc_value(expires_at) > datetime.now(UTC)
                         and not _email_blocked(state, now))
        if state and confirmed:
            state.email_failed_attempts = 0
            state.email_blocked_until = None
        if access and state and not blocked and confirmed and digest:
            candidate = session.get(PlatformAdminRecoveryCode, (request.target, digest), with_for_update=True)
        changed = bool(candidate and candidate.consumed_at is None and access.credential_id is not None
                       and utc_value(expires_at) > datetime.now(UTC))
        if changed:
            candidate.consumed_at = now
            state.failed_attempts = 0
            state.blocked_until = None
            state.pending_recovery = request.reference
            access.credential_id = access.public_key = access.sign_count = None
            access.challenge = access.challenge_session_id = access.challenge_expires_at = None
            state.email_failed_attempts = 0
            state.email_blocked_until = None
            access.session_hash = access.csrf_hash = access.parent_session_id = None
            access.last_active_at = access.absolute_expires_at = None
            access.step_up_session_hash = access.step_up_verified_at = None
            access.step_up_challenge = access.step_up_challenge_expires_at = None
            access.bootstrap_hash = hash_session_secret(confirmation)
            access.bootstrap_expires_at = expires_at
            session.execute(delete(PlatformAccountConfirmation).where(
                PlatformAccountConfirmation.operator_id == request.target
            ))
        elif (state and not blocked and access and access.credential_id is not None
              and confirmation and utc_value(expires_at) > datetime.now(UTC) and not _email_blocked(state, now)
              and (candidate is None or candidate.consumed_at is not None)):
            if state.blocked_until and now >= utc_value(state.blocked_until):
                state.failed_attempts = 0
                state.blocked_until = None
            state.failed_attempts += 1
            if state.failed_attempts >= 5:
                state.blocked_until = now + timedelta(minutes=15)
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.recover_passkey",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="succeeded" if changed else "failed",
        ))
    return changed


def _reissue_confirmed_email(
    engine: Engine, request: RecoveryRequest, *, operator_email: str,
    confirmation: str, expires_at: datetime,
) -> bool:
    """Continue the same incomplete recovery without consuming another code.

    The private host protocol must have verified the new email confirmation;
    this function cannot be called directly from a web request.
    """
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        eligible = bool(user and role and user.state == "active" and user.email_verified_at is not None
                        and user.email.casefold() != operator_email.casefold())
        access = session.get(PlatformAdminAccess, request.target, with_for_update=True) if eligible else None
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if access else None
        changed = bool(access and access.credential_id is None and state
                       and state.pending_recovery == request.reference and confirmation
                       and utc_value(expires_at) > datetime.now(UTC)
                       and not _email_blocked(state, datetime.now(UTC)))
        if changed:
            access.bootstrap_hash = hash_session_secret(confirmation)
            access.bootstrap_expires_at = expires_at
            access.challenge = access.challenge_session_id = access.challenge_expires_at = None
            state.email_failed_attempts = 0
            state.email_blocked_until = None
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.reissue_recovery_confirmation",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="succeeded" if changed else "failed",
        ))
    return changed


def _emergency_with_confirmed_email(
    engine: Engine, request: RecoveryRequest, *, operator_email: str,
    confirmation: str, expires_at: datetime,
) -> bool:
    """Prepare emergency replacement after explicit host and email checks.

    The private caller must confirm the independent email and explicit
    emergency action before this transaction can be invoked.
    """
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.id == request.target).with_for_update())
        role = session.scalar(select(PlatformRole).where(
            PlatformRole.user_id == request.target, PlatformRole.role == "SYSTEM_ADMIN"
        ).with_for_update()) if user else None
        eligible = bool(user and role and user.state == "active" and user.email_verified_at is not None
                        and user.email.casefold() != operator_email.casefold())
        access = session.get(PlatformAdminAccess, request.target, with_for_update=True) if eligible else None
        state = session.get(PlatformAdminRecoveryState, request.target, with_for_update=True) if access else None
        # A restore can clear an incomplete recovery's state after its old key
        # was already removed. Explicit host and mailbox authorization must be
        # able to prepare a fresh registration in that state as well.
        changed = bool(access and confirmation
                       and utc_value(expires_at) > datetime.now(UTC)
                       and not _email_blocked(state, datetime.now(UTC)))
        if changed:
            if state is None:
                state = PlatformAdminRecoveryState(user_id=request.target, failed_attempts=0)
                session.add(state)
            state.pending_recovery = request.reference
            state.active_issuance = None
            state.failed_attempts = 0
            state.blocked_until = None
            state.email_failed_attempts = 0
            state.email_blocked_until = None
            session.execute(delete(PlatformAdminRecoveryCode).where(
                PlatformAdminRecoveryCode.user_id == request.target
            ))
            session.execute(delete(PlatformAccountConfirmation).where(
                PlatformAccountConfirmation.operator_id == request.target
            ))
            access.credential_id = access.public_key = access.sign_count = None
            access.challenge = access.challenge_session_id = access.challenge_expires_at = None
            access.session_hash = access.csrf_hash = access.parent_session_id = None
            access.last_active_at = access.absolute_expires_at = None
            access.step_up_session_hash = access.step_up_verified_at = None
            access.step_up_challenge = access.step_up_challenge_expires_at = None
            access.bootstrap_hash = hash_session_secret(confirmation)
            access.bootstrap_expires_at = expires_at
        append_in_transaction(session.connection(), AuditAppend(
            operator_id=request.operator, action="platform_admin.emergency_recover_passkey",
            target_id=str(request.target), reason=request.reason,
            correlation_id=str(request.reference), result="succeeded" if changed else "failed",
        ))
    return changed
