from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from ...config import get_settings
from ...email_delivery import EmailDeliveryError, EmailSender, OutgoingEmail, SmtpEmailSender
from ...models import AccountSuspension, PlatformAccountConfirmation, PlatformRole, User
from ...repositories.account_actions import AccountActionRepository
from ...security.identities import IdentityValidationError, normalize_email
from ...services.auth import hash_session_secret, utc_value
from ...services.suspension_notices import account_review_mailbox, reactivation_notice, suspension_notice
from ..dependencies import CurrentAuthDependency, EmailSenderDependency, SessionDependency
from .admin_access import (
    AdminSession, AdminStepUp, clear_step_up, limit_attempt, matches_secret, read_admin_json,
    require_admin_origin, step_up_deadline,
)


router = APIRouter(prefix="/admin/accounts", tags=["platform account actions"],
                   dependencies=[Depends(require_admin_origin)])
CONFIRMATION_LIFETIME = timedelta(minutes=10)
Reason = Literal["account-security", "policy-violation", "support-request", "review-complete"]


class StateConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    action: Literal["suspend", "reactivate"]
    reason: Reason


class StateConfirmationReference(BaseModel):
    reference: str


class AccountActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    action: Literal["suspend", "reactivate", "revoke_sessions"]
    reason: Reason
    confirmation: Annotated[SecretStr, Field(min_length=1, max_length=128)] | None = None


async def read_account_action(request: Request) -> AccountActionRequest:
    data = await read_admin_json(request, "account action")
    try:
        return AccountActionRequest.model_validate(data)
    except ValidationError:
        # Validation errors must never echo an unrecognised or malformed code.
        raise HTTPException(422, "Invalid account action") from None


def operator_mailbox(ordinary_email: str) -> str | None:
    setting = get_settings().admin_operator_email
    if setting is None:
        return None
    try:
        address = normalize_email(setting.get_secret_value())
    except IdentityValidationError:
        return None
    return address if address.casefold() != ordinary_email.casefold() else None


def get_confirmation_sender() -> EmailSender:
    # Operator codes have a strict ten-minute lifetime and must not enter the
    # normal account mail queue, whose retries can outlive that window.
    return SmtpEmailSender(get_settings())


@router.post("/request-state-confirmation", dependencies=[Depends(limit_attempt)],
             name="admin_request_account_state_confirmation")
def request_state_confirmation(
    payload: StateConfirmationRequest, access: AdminSession, context: CurrentAuthDependency,
    session: SessionDependency, sender: Annotated[EmailSender, Depends(get_confirmation_sender)],
) -> StateConfirmationReference:
    mailbox = operator_mailbox(context.user_session.user.email)
    if mailbox is None:
        raise HTTPException(503, "Operator confirmation is unavailable")
    if payload.action == "suspend" and account_review_mailbox(get_settings()) is None:
        raise HTTPException(503, "Account review contact is unavailable")
    required_state = "active" if payload.action == "suspend" else "suspended"
    target = session.scalar(select(User.id).where(
        User.id == payload.account_id, User.id != access.user_id,
        User.state == required_state, User.email_verified_at.is_not(None), User.email != mailbox,
        ~select(PlatformRole.user_id).where(PlatformRole.user_id == User.id).exists(),
    ))
    if target is None:
        raise HTTPException(409, {"code": "account_action_unavailable", "message": "Account action is unavailable"})
    code = token_urlsafe(24)
    message_id = uuid4()
    reference = message_id.hex[:10].upper()
    expires_at = datetime.now(UTC) + CONFIRMATION_LIFETIME
    pending = session.get(PlatformAccountConfirmation, access.user_id)
    if pending is None:
        pending = PlatformAccountConfirmation(operator_id=access.user_id)
        session.add(pending)
    pending.target_id = target
    pending.action = payload.action
    pending.reason = payload.reason
    pending.session_hash = access.session_hash
    pending.code_hash = hash_session_secret(code)
    pending.expires_at = expires_at
    try:
        session.flush()
        sender.send(OutgoingEmail(
            recipient=mailbox, subject=f"BOOKPILE account action confirmation [{reference}]",
            text=(f"Confirm {payload.action} in BOOKPILE {get_settings().environment}.\n"
                  f"Reason: {payload.reason}\n"
                  f"Reference: {reference}\n"
                  f"Single-use code (valid for ten minutes): {code}\n"
                  "Enter the code only in the BOOKPILE console. Ignore it if you did not request the action."),
            message_key=f"platform-account-confirmation-{message_id}", purpose="platform_admin_confirmation",
        ))
        session.commit()
    except (EmailDeliveryError, SQLAlchemyError):
        session.rollback()
        raise HTTPException(503, "Operator confirmation is unavailable") from None
    return StateConfirmationReference(reference=reference)


@router.post("/apply-action", status_code=204, dependencies=[Depends(limit_attempt)], name="admin_apply_account_action")
def apply_account_action(
    payload: Annotated[AccountActionRequest, Depends(read_account_action)], access: AdminStepUp,
    context: CurrentAuthDependency, session: SessionDependency, notification_sender: EmailSenderDependency,
) -> None:
    deadline = step_up_deadline(access)
    assert deadline is not None
    pending = None
    review_mailbox = None
    if payload.action == "suspend":
        review_mailbox = account_review_mailbox(get_settings())
        if review_mailbox is None:
            raise HTTPException(503, "Account review contact is unavailable")
    if payload.action != "revoke_sessions":
        if operator_mailbox(context.user_session.user.email) is None:
            raise HTTPException(503, "Operator confirmation is unavailable")
        pending = session.get(PlatformAccountConfirmation, access.user_id)
        if (pending is None or pending.session_hash != access.session_hash
            or pending.target_id != payload.account_id or pending.action != payload.action
            or pending.reason != payload.reason):
            raise HTTPException(409, {"code": "confirmation_required", "message": "Request a new operator confirmation"})
        if datetime.now(UTC) >= utc_value(pending.expires_at):
            raise HTTPException(409, {"code": "confirmation_expired", "message": "Operator confirmation has expired"})
        if payload.confirmation is None or not matches_secret(pending.code_hash, payload.confirmation.get_secret_value()):
            raise HTTPException(409, {"code": "confirmation_incorrect", "message": "Operator confirmation code is incorrect"})
        deadline = min(deadline, utc_value(pending.expires_at))
    elif payload.confirmation is not None:
        raise HTTPException(422, "Invalid account action")

    try:
        result = session.scalar(text("""
            SELECT platform_actions.apply_account_action(:operator, :account, :action, :reason, :deadline)
        """), {"operator": access.user_id, "account": payload.account_id, "action": payload.action,
                "reason": payload.reason, "deadline": deadline})
        if result == "expired":
            if pending is not None and utc_value(pending.expires_at) == deadline:
                raise HTTPException(409, {"code": "confirmation_expired", "message": "Operator confirmation has expired"})
            raise HTTPException(409, {"code": "action_authorization_expired", "message": "Account action authorization expired"})
        if result == "unavailable":
            raise HTTPException(409, {"code": "account_action_unavailable", "message": "Account action is unavailable"})
        if result != "applied":
            raise HTTPException(503, "Account action is unavailable")
        if payload.action != "revoke_sessions":
            repository = AccountActionRepository(session)
            previous = repository.get_suspension(payload.account_id)
            target = session.get(User, payload.account_id, populate_existing=True)
            assert target is not None
            if payload.action == "suspend":
                assert review_mailbox is not None
                if previous is not None:
                    session.delete(previous)
                    session.flush()
                suspension = AccountSuspension(user_id=target.id, reason=payload.reason)
                repository.add_suspension(suspension)
                notification_sender.send(suspension_notice(target, suspension, review_mailbox))
            else:
                suspension = previous
                if suspension is None:
                    suspension = AccountSuspension(user_id=target.id)
                    repository.add_suspension(suspension)
                suspension.reactivated_at = target.updated_at
                notification_sender.send(reactivation_notice(target, suspension, get_settings()))
        if pending is not None:
            session.delete(pending)
        clear_step_up(access)
        session.commit()
    except (EmailDeliveryError, SQLAlchemyError):
        session.rollback()
        raise HTTPException(503, "Account action is unavailable") from None
