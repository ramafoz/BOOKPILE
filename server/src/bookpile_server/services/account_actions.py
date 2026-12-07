from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from urllib.parse import urlencode
from uuid import UUID, uuid4

from ..config import Settings
from ..email_delivery import EmailSender, OutgoingEmail
from ..email_templates import (
    password_reset_email,
    resolve_email_locale,
    verification_email,
)
from ..models import AccountActionToken, AccountSuspension, User
from ..repositories.account_actions import AccountActionRepository
from ..security.identities import IdentityValidationError, normalize_email
from ..security.passwords import PasswordPolicyError, hash_password
from .suspension_notices import account_review_mailbox, suspension_notice


EMAIL_VERIFICATION_LIFETIME = timedelta(hours=24)
PASSWORD_RESET_LIFETIME = timedelta(minutes=30)
SUSPENSION_NOTICE_RESEND_INTERVAL = timedelta(hours=1)


def hash_action_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def utc_value(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class InvalidAccountActionTokenError(Exception):
    pass


class PasswordResetValidationError(Exception):
    pass


class AccountActionService:
    def __init__(
        self,
        repository: AccountActionRepository,
        email_sender: EmailSender,
        settings: Settings,
    ) -> None:
        self._repository = repository
        self._email_sender = email_sender
        self._settings = settings

    def send_verification_for_user(
        self, user_id: UUID, *, ip_address: str | None = None
    ) -> bool:
        user = self._repository.get_user(user_id)
        if user is None or user.state != "pending_verification":
            return False
        raw_token, token = self._issue_token(
            user=user,
            purpose="email_verification",
            lifetime=EMAIL_VERIFICATION_LIFETIME,
            event_type="email_verification_requested",
            ip_address=ip_address,
        )
        query = urlencode({"token": raw_token})
        rendered = verification_email(
            f"{self._settings.public_base_url.rstrip('/')}/verify-email?{query}",
            locale=resolve_email_locale(user.preferred_locale),
        )
        self._email_sender.send(
            OutgoingEmail(
                recipient=user.email,
                subject=rendered.subject,
                text=rendered.text,
                html=rendered.html,
                message_key=f"account-action:{token.id}",
                purpose="EMAIL_VERIFICATION",
                account_action_token_id=token.id,
            )
        )
        self._repository.commit()
        return True

    def resend_verification(
        self, email: str, *, ip_address: str | None = None
    ) -> None:
        try:
            normalized = normalize_email(email)
        except IdentityValidationError:
            return
        user = self._repository.find_user_by_email(normalized)
        if user is not None:
            self.send_verification_for_user(user.id, ip_address=ip_address)

    def verify_email(self, raw_token: str, *, ip_address: str | None = None) -> None:
        now = datetime.now(UTC)
        token = self._repository.get_token_for_update(
            token_hash=hash_action_token(raw_token),
            purpose="email_verification",
        )
        if token is None or not self._is_usable(token, now=now):
            self._repository.rollback()
            raise InvalidAccountActionTokenError
        user = token.user
        if user.state != "pending_verification":
            self._repository.rollback()
            raise InvalidAccountActionTokenError
        token.consumed_at = now
        user.email_verified_at = now
        user.state = "active"
        user.updated_at = now
        self._repository.revoke_open_tokens(
            user_id=user.id,
            purpose="email_verification",
            now=now,
        )
        self._repository.add_event(
            "email_verified", user_id=user.id, ip_address=ip_address
        )
        self._repository.commit()

    def request_password_reset(
        self, email: str, *, ip_address: str | None = None
    ) -> None:
        try:
            normalized = normalize_email(email)
        except IdentityValidationError:
            return
        user = self._repository.find_user_by_email(normalized)
        if user is None:
            return
        if user.state == "suspended":
            self._resend_suspension_notice(user.id, normalized)
            return
        if user.state != "active":
            return
        raw_token, token = self._issue_token(
            user=user,
            purpose="password_reset",
            lifetime=PASSWORD_RESET_LIFETIME,
            event_type="password_reset_requested",
            ip_address=ip_address,
        )
        query = urlencode({"token": raw_token})
        rendered = password_reset_email(
            f"{self._settings.public_base_url.rstrip('/')}/reset-password?{query}",
            locale=resolve_email_locale(user.preferred_locale),
        )
        self._email_sender.send(
            OutgoingEmail(
                recipient=user.email,
                subject=rendered.subject,
                text=rendered.text,
                html=rendered.html,
                message_key=f"account-action:{token.id}",
                purpose="PASSWORD_RESET",
                account_action_token_id=token.id,
            )
        )
        self._repository.commit()

    def _resend_suspension_notice(self, user_id: UUID, email: str) -> None:
        mailbox = account_review_mailbox(self._settings)
        if mailbox is None:
            return
        # Account actions lock the same user row. This serializes public resend
        # requests and prevents queuing a notice for an intervening reactivation.
        user = self._repository.lock_user(user_id)
        if user is None or user.email != email or user.state != "suspended" or user.email_verified_at is None:
            return
        pending = self._repository.get_suspension(user.id)
        now = datetime.now(UTC)
        if pending is None:
            pending = AccountSuspension(user_id=user.id)
            self._repository.add_suspension(pending)
        if pending.reactivated_at is not None:
            return
        if (pending.last_notice_resent_at is not None
            and now < utc_value(pending.last_notice_resent_at) + SUSPENSION_NOTICE_RESEND_INTERVAL):
            return
        pending.last_notice_resent_at = now
        self._email_sender.send(suspension_notice(user, pending, mailbox))
        self._repository.commit()

    def reset_password(
        self,
        *,
        raw_token: str,
        password: str,
        password_confirmation: str,
        ip_address: str | None = None,
    ) -> None:
        if password != password_confirmation:
            raise PasswordResetValidationError("Passwords do not match.")
        try:
            password_hash = hash_password(password)
        except PasswordPolicyError as exc:
            raise PasswordResetValidationError(str(exc)) from exc

        now = datetime.now(UTC)
        token = self._repository.get_token_for_update(
            token_hash=hash_action_token(raw_token),
            purpose="password_reset",
        )
        if token is None or not self._is_usable(token, now=now):
            self._repository.rollback()
            raise InvalidAccountActionTokenError
        user = token.user
        if user.state != "active":
            self._repository.rollback()
            raise InvalidAccountActionTokenError
        user.password_hash = password_hash
        user.updated_at = now
        token.consumed_at = now
        self._repository.revoke_open_tokens(
            user_id=user.id, purpose="password_reset", now=now
        )
        self._repository.revoke_user_sessions(user.id, now)
        self._repository.add_event(
            "password_reset_completed", user_id=user.id, ip_address=ip_address
        )
        self._repository.commit()

    def _issue_token(
        self,
        *,
        user: User,
        purpose: str,
        lifetime: timedelta,
        event_type: str,
        ip_address: str | None,
    ) -> tuple[str, AccountActionToken]:
        now = datetime.now(UTC)
        self._repository.revoke_open_tokens(
            user_id=user.id, purpose=purpose, now=now
        )
        raw_token = token_urlsafe(32)
        token = AccountActionToken(
            id=uuid4(),
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_action_token(raw_token),
            created_at=now,
            expires_at=now + lifetime,
        )
        self._repository.add_token(token)
        self._repository.add_event(
            event_type, user_id=user.id, ip_address=ip_address
        )
        return raw_token, token

    @staticmethod
    def _is_usable(token: AccountActionToken, *, now: datetime) -> bool:
        return (
            token.consumed_at is None
            and token.revoked_at is None
            and now < utc_value(token.expires_at)
        )
