from uuid import uuid4

from ..config import Settings
from ..email_delivery import OutgoingEmail
from ..email_templates import account_reactivation_email, account_suspension_email, resolve_email_locale
from ..models import AccountSuspension, User
from ..security.identities import IdentityValidationError, normalize_email


def account_review_mailbox(settings: Settings) -> str | None:
    review = settings.account_review_email
    if review is None:
        return None
    try:
        address = normalize_email(review.get_secret_value())
        operator = settings.admin_operator_email
        if operator and address == normalize_email(operator.get_secret_value()):
            return None
    except IdentityValidationError:
        return None
    return address


def suspension_notice(user: User, suspension: AccountSuspension, review_email: str) -> OutgoingEmail:
    rendered = account_suspension_email(suspension.reason, review_email, resolve_email_locale(user.preferred_locale))
    return OutgoingEmail(
        recipient=user.email, subject=rendered.subject, text=rendered.text, html=rendered.html,
        message_key=f"account-suspension:{uuid4()}", purpose="ACCOUNT_SUSPENSION_NOTICE",
        account_suspension_id=suspension.id, reply_to=review_email,
    )


def reactivation_notice(user: User, suspension: AccountSuspension, settings: Settings) -> OutgoingEmail:
    sign_in_url = f"{settings.public_base_url.rstrip('/')}/login"
    rendered = account_reactivation_email(sign_in_url, resolve_email_locale(user.preferred_locale))
    return OutgoingEmail(
        recipient=user.email, subject=rendered.subject, text=rendered.text, html=rendered.html,
        message_key=f"account-reactivation:{uuid4()}", purpose="ACCOUNT_REACTIVATION_NOTICE",
        account_suspension_id=suspension.id, reply_to=account_review_mailbox(settings),
    )
