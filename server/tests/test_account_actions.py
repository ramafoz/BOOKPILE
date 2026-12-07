from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from bookpile_server.config import get_settings
from bookpile_server.models import AccountActionToken, AccountSuspension, User, UserSession
from bookpile_server.security.passwords import hash_password, verify_password
from bookpile_server.services.account_actions import hash_action_token


OLD_PASSWORD = "the original valid password"
NEW_PASSWORD = "the replacement valid password"


def add_active_user(session: Session) -> User:
    now = datetime.now(UTC)
    user = User(
        email="active.reader@example.com",
        username="active_reader",
        password_hash=hash_password(OLD_PASSWORD),
        state="active",
        email_verified_at=now,
    )
    session.add(user)
    session.commit()
    return user


def token_from_email(text: str) -> str:
    url = next(line for line in text.splitlines() if "?token=" in line)
    return parse_qs(urlparse(url).query)["token"][0]


def test_password_reset_is_generic_changes_hash_and_revokes_sessions(
    client, session: Session, email_sender
) -> None:
    user = add_active_user(session)
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": user.username, "password": OLD_PASSWORD},
    )
    assert login.status_code == 200

    requested = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "ACTIVE.READER@example.com"},
    )
    unknown = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unknown@example.com"},
    )
    assert requested.status_code == unknown.status_code == 202
    assert requested.content == unknown.content
    assert len(email_sender.emails) == 1
    assert email_sender.emails[0].subject == "BOOKPILE: Reset your password"
    assert email_sender.emails[0].html is not None
    raw_token = token_from_email(email_sender.emails[0].text)

    reset = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": raw_token,
            "password": NEW_PASSWORD,
            "password_confirmation": NEW_PASSWORD,
        },
    )
    assert reset.status_code == 204
    session.expire_all()
    user = session.get(User, user.id)
    assert user is not None
    assert verify_password(user.password_hash, NEW_PASSWORD)
    assert not verify_password(user.password_hash, OLD_PASSWORD)
    assert all(
        item.revoked_at is not None
        for item in session.scalars(select(UserSession))
    )
    assert client.get("/api/v1/auth/me").status_code == 401

    old_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "active_reader", "password": OLD_PASSWORD},
    )
    new_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "active_reader", "password": NEW_PASSWORD},
    )
    assert old_login.status_code == 401
    assert new_login.status_code == 200

    reused = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": raw_token,
            "password": "another valid replacement",
            "password_confirmation": "another valid replacement",
        },
    )
    assert reused.status_code == 400


def test_suspended_password_reset_resends_private_notice_with_a_cooldown(client, session, email_sender, monkeypatch):
    monkeypatch.setenv("BOOKPILE_SERVER_ACCOUNT_REVIEW_EMAIL", "reviews@example.com")
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL", "operator@example.com")
    get_settings.cache_clear()
    try:
        user = add_active_user(session)
        user.state = "suspended"
        user.preferred_locale = "es"
        notice = AccountSuspension(user_id=user.id, reason="account-security")
        session.add(notice)
        session.commit()
        path = "/api/v1/auth/password-reset/request"
        first = client.post(path, json={"email": user.email})
        repeated = client.post(path, json={"email": user.email})
        unknown = client.post(path, json={"email": "missing@example.com"})
        assert first.status_code == repeated.status_code == unknown.status_code == 202
        assert first.content == repeated.content == unknown.content
        assert len(email_sender.emails) == 1
        email = email_sender.emails[0]
        assert email.recipient == user.email
        assert email.reply_to == "reviews@example.com"
        assert email.account_suspension_id == notice.id
        assert email.purpose == "ACCOUNT_SUSPENSION_NOTICE"
        assert "Tu cuenta está suspendida" in email.text
        assert "Seguridad de la cuenta" in email.text
        assert 'href="mailto:reviews@example.com"' in email.html
        assert "operator@example.com" not in email.text
        assert session.scalar(select(AccountActionToken)) is None
        notice.last_notice_resent_at = datetime.now(UTC) - timedelta(hours=1, seconds=1)
        session.commit()
        assert client.post(path, json={"email": user.email}).status_code == 202
        assert len(email_sender.emails) == 2
    finally:
        get_settings.cache_clear()


def test_password_reset_uses_account_locale_at_send_time(
    client, session: Session, email_sender
) -> None:
    user = add_active_user(session)
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": user.username, "password": OLD_PASSWORD},
    )
    csrf = login.cookies.get("bookpile_csrf")
    assert login.status_code == 200 and csrf
    changed = client.put(
        "/api/v1/auth/locale",
        json={"preferred_locale": "gl"},
        headers={"X-CSRF-Token": csrf},
    )
    assert changed.status_code == 200
    response = client.post(
        "/api/v1/auth/password-reset/request", json={"email": user.email}
    )
    assert response.status_code == 202
    assert email_sender.emails[0].subject == "BOOKPILE: Restablece o contrasinal"
    assert '<html lang="gl">' in email_sender.emails[0].html


def test_invalid_password_reset_does_not_consume_token(
    client, session: Session, email_sender
) -> None:
    user = add_active_user(session)
    client.post(
        "/api/v1/auth/password-reset/request", json={"email": user.email}
    )
    raw_token = token_from_email(email_sender.emails[0].text)

    mismatch = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": raw_token,
            "password": NEW_PASSWORD,
            "password_confirmation": "does not match",
        },
    )
    assert mismatch.status_code == 422
    token = session.scalar(
        select(AccountActionToken).where(
            AccountActionToken.token_hash == hash_action_token(raw_token)
        )
    )
    assert token is not None
    assert token.consumed_at is None


def test_expired_action_tokens_are_rejected(client, session: Session) -> None:
    user = add_active_user(session)
    for purpose, endpoint, payload in (
        (
            "email_verification",
            "/api/v1/auth/verification/confirm",
            {"token": "v" * 43},
        ),
        (
            "password_reset",
            "/api/v1/auth/password-reset/confirm",
            {
                "token": "r" * 43,
                "password": NEW_PASSWORD,
                "password_confirmation": NEW_PASSWORD,
            },
        ),
    ):
        raw_token = payload["token"]
        session.add(
            AccountActionToken(
                user_id=user.id,
                purpose=purpose,
                token_hash=hash_action_token(raw_token),
                expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
        session.commit()
        response = client.post(endpoint, json=payload)
        assert response.status_code == 400
