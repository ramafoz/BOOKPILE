from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from uuid import UUID, uuid4

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Response
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select

from bookpile_server.api.admin_page import PAGE_COOKIE
from bookpile_server.api.dependencies import get_email_sender, get_private_object_storage
from bookpile_server.api.routes import admin_access, admin_security_cases
from bookpile_server import console_evidence
from bookpile_server.api.routes.admin_account_actions import get_confirmation_sender
from bookpile_server.config import get_settings
from bookpile_server.database import get_session
from bookpile_server.main import create_app
from bookpile_server.models import (
    AccountStorageEntitlement, AdminSecurityCase, AdminSecurityCaseEvent, Library, LibraryMembership, LibraryStorageAllocation,
    PlatformAdminAccess, PlatformRole, RateLimitBucket, SecurityEvent, User, UserProfile, UserProfileImage, UserSession,
)
from bookpile_server.services.auth import hash_session_secret
from bookpile_server.services.storage_accounting import calculate_account_data_bytes
from bookpile_server.services.storage_domain import logical_record_bytes


ORIGIN = "https://testserver"
PREFIX = "/api/v1/admin/access"
CODE = "synthetic-operator-confirmation"
CSRF = "synthetic-normal-csrf"


def encoded(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode()


class Authenticator:
    """Generate a real P-256 registration and signed WebAuthn assertions."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = uuid4().bytes
        self.counter = 0

    def proof(self, options, *, origin=ORIGIN, rp="testserver", verified=True, cross_origin=False):
        registration = options["ceremony"] == "registration"
        client = json.dumps({
            "type": "webauthn.create" if registration else "webauthn.get",
            "challenge": options["public_key"]["challenge"],
            "origin": origin,
            "crossOrigin": cross_origin,
        }).encode()
        rp_hash = sha256(rp.encode()).digest()
        flags = 1 | (4 if verified else 0) | (64 if registration else 0)
        auth_data = rp_hash + bytes([flags]) + self.counter.to_bytes(4, "big")
        response = {"clientDataJSON": encoded(client)}
        if registration:
            numbers = self.key.public_key().public_numbers()
            cose_key = cbor2.dumps({1: 2, 3: -7, -1: 1,
                                   -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")})
            auth_data += bytes(16) + len(self.credential_id).to_bytes(2, "big") + self.credential_id + cose_key
            response["attestationObject"] = encoded(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data}))
        else:
            response["authenticatorData"] = encoded(auth_data)
            response["signature"] = encoded(self.key.sign(auth_data + sha256(client).digest(), ec.ECDSA(hashes.SHA256())))
        self.counter += 1
        return {"credential": {"id": encoded(self.credential_id), "rawId": encoded(self.credential_id),
                               "type": "public-key", "response": response}}


@pytest.fixture
def operator(session, monkeypatch):
    monkeypatch.setenv("BOOKPILE_SERVER_PUBLIC_BASE_URL", ORIGIN)
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_WEBAUTHN_ENABLED", "true")
    get_settings.cache_clear()
    settings = get_settings()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session

    @app.post(f"{PREFIX}/test-protected-action", status_code=204)
    def protected_action(_step_up: admin_access.AdminStepUp):
        return Response(status_code=204)

    now = datetime.now(UTC)
    user = User(username="test_operator", email="operator@example.test", password_hash="unused",
                state="active", email_verified_at=now)
    session.add(user)
    session.flush()
    library = Library(name="Operator library", slug="operator-library", created_by_user_id=user.id)
    foreign = Library(name="Other library", slug="other-library")
    session.add_all([library, foreign])
    session.flush()
    session.add(LibraryMembership(user_id=user.id, library_id=library.id, role="OWNER"))
    session.add_all(UserSession(user_id=user.id, token_hash=hash_session_secret(raw),
                                csrf_token_hash=hash_session_secret(CSRF), last_seen_at=now,
                                expires_at=now + timedelta(days=1), absolute_expires_at=now + timedelta(days=1))
                    for raw in ("primary", "alternate"))
    session.commit()
    try:
        with TestClient(app, base_url=ORIGIN, client=("192.0.2.8", 12345),
                        headers={"Origin": ORIGIN, "X-CSRF-Token": CSRF}) as browser:
            browser.cookies.set(settings.session_cookie_name, "primary")
            yield browser, user.id, library.id, foreign.id
    finally:
        get_settings.cache_clear()


def prepare(session, user_id):
    session.add(PlatformRole(user_id=user_id, role="SYSTEM_ADMIN"))
    session.flush()
    access = PlatformAdminAccess(user_id=user_id, bootstrap_hash=hash_session_secret(CODE),
                                 bootstrap_expires_at=datetime.now(UTC) + timedelta(minutes=10))
    session.add(access)
    session.commit()
    return access


def options(browser):
    response = browser.post(f"{PREFIX}/options")
    assert response.status_code == 200, response.json()
    return response.json()


def open_session(browser, key=None):
    key = key or Authenticator()
    registration = key.proof(options(browser))
    registered = browser.post(f"{PREFIX}/verify", json={**registration, "confirmation": CODE})
    assert registered.json() == {"registered": True}
    assert not registered.headers.get_list("set-cookie")
    assert browser.post(f"{PREFIX}/verify", json={**registration, "confirmation": CODE}).status_code == 403
    assertion = key.proof(options(browser))
    authenticated = browser.post(f"{PREFIX}/verify", json=assertion)
    assert authenticated.json() == {"registered": False}
    cookie = next(value for value in authenticated.headers.get_list("set-cookie")
                  if value.startswith(f"{admin_access.ADMIN_COOKIE}="))
    assert {"HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=1800"} <= set(cookie.split("; ")[1:])
    assert browser.post(f"{PREFIX}/verify", json=assertion).status_code == 403
    return {"X-Admin-CSRF-Token": browser.cookies[admin_access.ADMIN_CSRF_COOKIE]}


def test_host_recovery_requires_same_email_code_to_register_new_key(operator, session, monkeypatch):
    from bookpile_server.models import PlatformAdminRecoveryCode
    from bookpile_server.platform_recovery import RecoveryRequest, _recover_with_confirmed_email

    browser, user_id, _, _ = operator
    prepare(session, user_id)
    old_key = Authenticator()
    admin_headers = open_session(browser, old_key)
    raw_code = bytes(range(16))
    session.add(PlatformAdminRecoveryCode(user_id=user_id, code_hash=sha256(raw_code).digest()))
    session.commit()
    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", lambda *_: None)
    request = RecoveryRequest(user_id, "test-operator", "incident-response", uuid4())
    email_code = "synthetic-recovery-confirmation"
    assert _recover_with_confirmed_email(
        session.get_bind(), request, operator_email="independent@example.test", confirmation=email_code,
        expires_at=datetime.now(UTC) + timedelta(minutes=10), recovery_code=raw_code.hex(),
    )
    session.expire_all()
    assert browser.post(f"{PREFIX}/session", headers=admin_headers).status_code == 401
    new_key = Authenticator()
    wrong = new_key.proof(options(browser))
    assert browser.post(f"{PREFIX}/verify", json={**wrong, "confirmation": "wrong"}).status_code == 403
    right = new_key.proof(options(browser))
    registered = browser.post(f"{PREFIX}/verify", json={**right, "confirmation": email_code})
    assert registered.json() == {"registered": True}
    assert not registered.headers.get_list("set-cookie")
    assert browser.post(f"{PREFIX}/session", headers=admin_headers).status_code == 401
    new_options = options(browser)
    assert new_options["public_key"]["allowCredentials"] == [
        {"id": encoded(new_key.credential_id), "type": "public-key"}
    ]
    assert browser.post(f"{PREFIX}/verify", json=old_key.proof(new_options)).status_code == 403
    assertion = new_key.proof(options(browser))
    assert browser.post(f"{PREFIX}/verify", json=assertion).json() == {"registered": False}


def test_real_passkey_stepup_authorizes_host_issuance_once(operator, session, monkeypatch):
    from bookpile_server.models import PlatformAdminRecoveryCode
    from bookpile_server.platform_recovery import RecoveryRequest, _activate_confirmed_material
    from bookpile_server.recovery_material import EncryptedRecoveryMaterial

    browser, user_id, _, _ = operator
    prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    request = RecoveryRequest(user_id, "test-operator", "bootstrap", uuid4())
    material = EncryptedRecoveryMaterial(request.reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))
    arguments = dict(operator_email="independent@example.test", material=material,
                     confirmation_expires_at=datetime.now(UTC) + timedelta(minutes=10))
    monkeypatch.setattr("bookpile_server.platform_recovery.append_in_transaction", lambda *_: None)
    assert not _activate_confirmed_material(session.get_bind(), request, **arguments)
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    assert _activate_confirmed_material(session.get_bind(), request, **arguments)
    session.expire_all()
    assert len(session.scalars(select(PlatformAdminRecoveryCode)).all()) == 10
    assert not _activate_confirmed_material(session.get_bind(), request, **arguments)


CASES = "/api/v1/admin/security-cases"


def synthetic_case(session, *, closed=False):
    now = datetime.now(UTC)
    case = AdminSecurityCase(
        id=uuid4(), opened_at=now, closed_at=now if closed else None,
        window_start=now - timedelta(minutes=5), window_end=now - timedelta(minutes=1),
    )
    session.add(case)
    session.commit()
    return case


@pytest.mark.parametrize("operation", ["query", "open", "close", "events", "reveal"])
@pytest.mark.parametrize("state, expected", [
    ("signed_out", 401), ("ordinary", 403), ("owner", 403), ("viewer", 403),
    ("normal_session_only", 401), ("revoked", 403),
    ("idle_expiry", 401), ("absolute_expiry", 401),
    ("other_normal_session", 401), ("bad_origin", 403),
    ("missing_normal_csrf", 403), ("wrong_normal_csrf", 403),
    ("missing_admin_csrf", 403), ("wrong_admin_csrf", 403), ("valid", None),
])
def test_security_case_route_authorization_matrix(operator, session, monkeypatch, operation, state, expected):
    """Exercise real routes/guards; isolate only PostgreSQL writes and the host socket.

    SQL lifecycle/audit and host audit ordering have dedicated integration tests.
    Each denial gets a fresh fixture so rate limits cannot mask authorization.
    """
    browser, user_id, library_id, _ = operator
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_CASES_ENABLED", "true")
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_IP_REVEAL_ENABLED", "true")
    get_settings.cache_clear()
    case = synthetic_case(session)
    event_id = "e" * 64
    session.add(AdminSecurityCaseEvent(case_id=case.id, event_id=event_id))
    session.commit()
    payloads = {
        "query": {"status": "open"},
        "open": {"window_start": case.window_start.isoformat(), "window_end": case.window_end.isoformat()},
        "close": {"case_id": str(case.id)},
        "events": {"case_id": str(case.id)},
        "reveal": {"case_id": str(case.id), "event_id": event_id, "reason": "confirm_attribution"},
    }
    calls = []

    def change(database, access, case_id, window=None):
        assert database is session and access.user_id == user_id
        if operation == "open":
            assert window.window_start == case.window_start
            assert window.window_end == case.window_end
        else:
            assert case_id == case.id and window is None
        calls.append(operation)

    def events(context):
        assert context["operator"] == str(user_id)
        assert context["incident"] == admin_security_cases.case_reference(case.id)
        calls.append("events")
        return []

    def reveal(context, selected, reason, deadline):
        assert context["operator"] == str(user_id)
        assert context["incident"] == admin_security_cases.case_reference(case.id)
        assert selected == event_id and reason == "confirm_attribution"
        assert deadline > datetime.now(UTC)
        calls.append("reveal")
        return "192.0.2.41"

    monkeypatch.setattr(admin_security_cases, "change_case", change)
    monkeypatch.setattr(console_evidence, "list_events", events)
    monkeypatch.setattr(console_evidence, "reveal_address", reveal)
    normal_cookie = get_settings().session_cookie_name
    headers = {}
    if state == "signed_out":
        browser.cookies.delete(normal_cookie)
    elif state in {"ordinary", "viewer"}:
        membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
        if state == "ordinary":
            session.delete(membership)
        else:
            membership.role = "VIEWER"
            membership.viewer_scope = "CATALOG_ONLY"
        session.commit()
    elif state != "owner":
        access = prepare(session, user_id)
        if state != "normal_session_only":
            key = Authenticator()
            headers = open_session(browser, key)
            if operation == "reveal":
                proof = step_up_proof(browser, headers, key)
                assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
            if state == "revoked":
                session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
                session.commit()
            elif state in {"idle_expiry", "absolute_expiry"}:
                session.refresh(access)
                if state == "absolute_expiry":
                    access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
                    session.commit()
                freeze_admin_clock(monkeypatch, admin_access.session_deadline(access))
            elif state == "other_normal_session":
                browser.cookies.set(normal_cookie, "alternate")
            elif state == "bad_origin":
                headers["Origin"] = "https://other.example"
            elif state == "missing_normal_csrf":
                del browser.headers["X-CSRF-Token"]
            elif state == "wrong_normal_csrf":
                headers["X-CSRF-Token"] = "wrong"
            elif state == "missing_admin_csrf":
                headers = {}
            elif state == "wrong_admin_csrf":
                headers["X-Admin-CSRF-Token"] = "wrong"

    response = browser.post(f"{CASES}/{operation}", headers=headers, json=payloads[operation])
    assert response.status_code == (expected or {"open": 201, "close": 204}.get(operation, 200))
    if expected is not None:
        assert calls == []
        assert "client_ip" not in response.json()
    else:
        assert response.headers["Cache-Control"] == "no-store"
        assert calls == ([] if operation == "query" else [operation])
        if operation == "query":
            assert [item["id"] for item in response.json()["cases"]] == [str(case.id)]
        elif operation == "open":
            assert response.json()["case_id"]
        elif operation == "events":
            assert response.json() == {"events": [], "admin_step_up_rejected": 0}
        elif operation == "reveal":
            assert response.json() == {"client_ip": "192.0.2.41"}


def test_security_case_review_is_session_bound_and_links_only_normalized_events(operator, session, monkeypatch):
    browser, user_id, _, _ = operator
    case = synthetic_case(session)
    closed = synthetic_case(session, closed=True)
    assert browser.post(f"{CASES}/query", json={"status": "open"}).status_code == 404
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_CASES_ENABLED", "true")
    get_settings.cache_clear()
    assert browser.post(f"{CASES}/query", json={"status": "open"}).status_code == 403
    prepare(session, user_id)
    assert browser.post(f"{CASES}/query", json={"status": "open"}).status_code == 401
    headers = open_session(browser)
    assert browser.post(f"{CASES}/query", json={"status": "open"}).status_code == 403
    response = browser.post(f"{CASES}/query", headers=headers, json={"status": "closed"})
    assert [item["id"] for item in response.json()["cases"]] == [str(closed.id)]
    response = browser.post(f"{CASES}/query", headers=headers, json={"status": "open"})
    assert [item["id"] for item in response.json()["cases"]] == [str(case.id)]
    event = console_evidence.NormalizedEvent(
        client_correlation="a" * 64, deployment_revision="b" * 40, event_class="health_request",
        event_id="c" * 64, health_class="live", occurred_at=case.window_start, outcome="observed",
    )
    calls = []

    def evidence(context):
        calls.append(context)
        return [event]

    monkeypatch.setattr(console_evidence, "list_events", evidence)
    for rejected_case in (closed.id, uuid4()):
        assert browser.post(f"{CASES}/events", headers=headers, json={
            "case_id": str(rejected_case),
        }).status_code == 409
    assert not calls
    tick = timedelta(microseconds=1)
    for when in [case.window_start - tick, case.window_start, case.window_end - tick, case.window_end]:
        session.add(SecurityEvent(
            occurred_at=when, event_type="admin_step_up_rejected",
            details={"private": "must-not-escape"},
        ))
    session.add(SecurityEvent(occurred_at=case.window_start, event_type="login_failed", details={}))
    session.commit()
    for _ in range(2):
        response = browser.post(f"{CASES}/events", headers=headers, json={"case_id": str(case.id)})
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert response.json() == {
            "events": [event.model_dump(mode="json")], "admin_step_up_rejected": 2,
        }
    assert calls[0]["operator"] == str(user_id)
    assert calls[0]["incident"] == f"INC-{str(case.id).upper()}"
    assert session.get(AdminSecurityCaseEvent, (case.id, event.event_id)) is not None
    assert browser.post(f"{CASES}/events", headers=headers, json={
        "case_id": str(case.id), "search": "unsupported",
    }).status_code == 400


def test_console_evidence_projection_rejects_an_extra_sensitive_field(monkeypatch):
    def exchange(_):
        return json.dumps({
            "privacy": "normalized_without_client_ip", "result_count": 1,
            "events": [{
                "event_id": "c" * 64, "occurred_at": datetime.now(UTC).isoformat(),
                "client_correlation": "a" * 64, "deployment_revision": "b" * 40,
                "event_class": "health_request", "health_class": "live", "outcome": "observed",
                "client_ip": "192.0.2.1",
            }],
        }).encode()

    monkeypatch.setattr(console_evidence, "exchange", exchange)
    with pytest.raises(console_evidence.EvidenceUnavailable):
        console_evidence.list_events({})


def test_reveal_requires_linked_event_fresh_single_use_step_up_and_audit(operator, session, monkeypatch):
    browser, user_id, _, _ = operator
    active = synthetic_case(session)
    closed = synthetic_case(session, closed=True)
    foreign = synthetic_case(session)
    event_id = "d" * 64
    session.add_all([
        AdminSecurityCaseEvent(case_id=active.id, event_id=event_id),
        AdminSecurityCaseEvent(case_id=closed.id, event_id=event_id),
    ])
    session.commit()
    payload = {"case_id": str(active.id), "event_id": event_id, "reason": "confirm_attribution"}
    url = f"{CASES}/reveal"
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_CASES_ENABLED", "true")
    get_settings.cache_clear()
    assert browser.post(url, json=payload).status_code == 404
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_IP_REVEAL_ENABLED", "true")
    get_settings.cache_clear()
    assert browser.post(url, json=payload).status_code == 403
    access = prepare(session, user_id)
    assert browser.post(url, json=payload).status_code == 401
    key = Authenticator()
    headers = open_session(browser, key)
    assert browser.post(url, headers=headers, json=payload).status_code == 403
    calls = []

    def broker(context, selected, reason, deadline):
        calls.append((context, selected, reason, deadline))
        if len(calls) == 1:
            raise console_evidence.EvidenceUnavailable
        return "192.0.2.41"

    monkeypatch.setattr(console_evidence, "reveal_address", broker)
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    access.step_up_verified_at = datetime.now(UTC) - timedelta(minutes=5)
    session.commit()
    assert browser.post(url, headers=headers, json=payload).status_code == 403
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    assert browser.post(url, json=payload).status_code == 403
    for rejected_case in (closed.id, foreign.id, uuid4()):
        assert browser.post(url, headers=headers, json={
            **payload, "case_id": str(rejected_case),
        }).status_code == 409
    assert browser.post(url, headers=headers, json={**payload, "reason": ""}).status_code == 400
    assert browser.post(url, headers=headers, json={**payload, "ip": "192.0.2.41"}).status_code == 400
    assert browser.post(url, headers=headers, json={**payload, "event_id": [event_id]}).status_code == 429
    assert not calls
    # Start with a fresh bucket for the audit-failure and single-use assertions.
    session.execute(delete(RateLimitBucket))
    session.commit()
    assert browser.post(url, headers=headers, json={**payload, "event_id": [event_id]}).status_code == 400
    failed = browser.post(url, headers=headers, json=payload)
    assert failed.status_code == 503 and "client_ip" not in failed.json()
    assert browser.post(url, headers=headers, json=payload).status_code == 403
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    result = browser.post(url, headers=headers, json=payload)
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    assert result.json() == {"client_ip": "192.0.2.41"}
    assert calls[-1][:3] == ({
        "operator": str(user_id), "incident": f"INC-{str(active.id).upper()}",
        "window_start": admin_access.utc_value(active.window_start).isoformat(),
        "window_end": admin_access.utc_value(active.window_end).isoformat(),
    }, event_id, "confirm_attribution")
    assert browser.post(url, headers=headers, json=payload).status_code == 403
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 403


def test_new_reverification_invalidates_previous_grant_for_real_reveal(operator, session, monkeypatch):
    browser, user_id, *_ = operator
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_CASES_ENABLED", "true")
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_SECURITY_IP_REVEAL_ENABLED", "true")
    get_settings.cache_clear()
    case = synthetic_case(session)
    event_id = "f" * 64
    session.add(AdminSecurityCaseEvent(case_id=case.id, event_id=event_id))
    session.commit()
    prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    calls = []
    monkeypatch.setattr(console_evidence, "reveal_address", lambda *args: calls.append(args) or "192.0.2.41")
    path = f"{CASES}/reveal"
    payload = {"case_id": str(case.id), "event_id": event_id, "reason": "confirm_attribution"}
    verify = f"{PREFIX}/step-up/verify"
    assert browser.post(verify, headers=headers, json=step_up_proof(browser, headers, key)).status_code == 200
    rejected = step_up_proof(browser, headers, key, verified=False)
    assert browser.post(path, headers=headers, json=payload).status_code == 403
    assert browser.post(verify, headers=headers, json=rejected).status_code == 403
    assert browser.post(path, headers=headers, json=payload).status_code == 403
    assert not calls
    assert browser.post(verify, headers=headers, json=step_up_proof(browser, headers, key)).status_code == 200
    assert browser.post(path, headers=headers, json=payload).status_code == 200
    assert len(calls) == 1


def test_explicit_role_and_webauthn_preserve_library_permissions(operator, session):
    browser, user_id, library_id, foreign_id = operator
    own = f"/api/v1/libraries/{library_id}/members"
    foreign = f"/api/v1/libraries/{foreign_id}/members"
    before = browser.get(own)
    assert before.status_code == 200
    assert browser.get(foreign).status_code == 404
    assert browser.post(f"{PREFIX}/options").status_code == 403
    prepare(session, user_id)
    assert browser.get("/api/v1/auth/me").status_code == 200
    page_proof = {"Cookie": f"{PAGE_COOKIE}={browser.cookies[PAGE_COOKIE]}"}
    page_gate = "/internal/admin-page-eligibility"
    assert browser.get(page_gate, headers=page_proof).status_code == 204
    assert browser.post(f"{PREFIX}/session").status_code == 401
    assert browser.post(f"{PREFIX}/options", headers={"Origin": "https://other.example"}).status_code == 403
    assert browser.post(f"{PREFIX}/options", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    headers = open_session(browser)
    assert browser.post(f"{PREFIX}/session").status_code == 403
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
    assert browser.get(own).json() == before.json()
    assert browser.get(foreign).status_code == 404
    assert browser.post(f"{PREFIX}/logout", headers=headers).status_code == 204
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 401
    assert browser.get(page_gate, headers=page_proof).status_code == 204
    assert options(browser)["ceremony"] == "authentication"
    assert browser.get(own).json() == before.json()


@pytest.mark.parametrize("absolute", [False, True])
def test_admin_session_expires_at_both_limits(operator, session, monkeypatch, absolute):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    headers = open_session(browser)
    started = admin_access.utc_value(access.last_active_at)

    class Clock(datetime):
        current = started

        @classmethod
        def now(cls, tz=None):
            return cls.current

    monkeypatch.setattr(admin_access, "datetime", Clock)
    Clock.current = started + timedelta(minutes=14)
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
    if absolute:
        Clock.current = started + timedelta(minutes=28)
        assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
        Clock.current = started + timedelta(minutes=30)
    else:
        Clock.current = started + timedelta(minutes=29)
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 401
    assert browser.get("/api/v1/auth/me").status_code == 200


def test_challenge_and_admin_session_are_bound_to_the_normal_session(operator, session):
    browser, user_id, *_ = operator
    prepare(session, user_id)
    cookie = get_settings().session_cookie_name
    registration = Authenticator().proof(options(browser))
    browser.cookies.set(cookie, "alternate")
    assert browser.post(f"{PREFIX}/verify", json={**registration, "confirmation": CODE}).status_code == 403
    browser.cookies.set(cookie, "primary")
    headers = open_session(browser)
    browser.cookies.set(cookie, "alternate")
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 401
    browser.cookies.set(cookie, "primary")
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 403


def test_registration_confirmation_and_proof_limits(operator, session):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    key = Authenticator()
    for proof, code in (
        ({}, "invalid"), ({"origin": "https://different.example"}, CODE),
        ({"verified": False}, CODE), ({"cross_origin": True}, CODE),
    ):
        payload = key.proof(options(browser), **proof)
        assert browser.post(f"{PREFIX}/verify", json={**payload, "confirmation": code}).status_code == 403
    assert access.credential_id is None
    for _ in range(6):
        assert browser.post(f"{PREFIX}/verify", json={}).status_code == 403
    # Forwarding headers from an untrusted peer cannot evade the limit.
    assert browser.post(f"{PREFIX}/verify", json={}, headers={"X-Forwarded-For": "192.0.2.9"}).status_code == 429


def step_up_proof(browser, headers, key, **kwargs):
    response = browser.post(f"{PREFIX}/step-up/options", headers=headers)
    assert response.status_code == 200
    public_key = response.json()["public_key"]
    assert public_key["userVerification"] == "required"
    assert public_key["allowCredentials"] == [{"id": encoded(key.credential_id), "type": "public-key"}]
    return key.proof(response.json(), **kwargs)


def freeze_admin_clock(monkeypatch, start):
    class Clock(datetime):
        current = start

        @classmethod
        def now(cls, tz=None):
            return cls.current

    monkeypatch.setattr(admin_access, "datetime", Clock)
    return Clock


@pytest.mark.parametrize("route", ["session", "logout", "step-up/options", "step-up/verify"])
@pytest.mark.parametrize("state, expected", [
    ("signed_out", 401), ("ordinary", 403), ("owner", 403), ("viewer", 403),
    ("normal_only", 401), ("revoked", 403), ("idle_expiry", 401),
    ("absolute_expiry", 401), ("other_session", 401), ("bad_origin", 403),
    ("normal_csrf", 403), ("admin_csrf", 403), ("valid", None),
])
def test_admin_session_routes_authorization_matrix(operator, session, monkeypatch, route, state, expected):
    browser, user_id, library_id, _ = operator
    normal_cookie = get_settings().session_cookie_name
    headers, payload = {}, {}
    access = None
    if state == "signed_out":
        browser.cookies.delete(normal_cookie)
    elif state in {"ordinary", "viewer"}:
        membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
        if state == "ordinary":
            session.delete(membership)
        else:
            membership.role, membership.viewer_scope = "VIEWER", "CATALOG_ONLY"
        session.commit()
    elif state != "owner":
        access = prepare(session, user_id)
        if state != "normal_only":
            key = Authenticator()
            headers = open_session(browser, key)
            if route == "step-up/verify":
                payload = step_up_proof(browser, headers, key)
            if state == "revoked":
                session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
                session.commit()
            elif state in {"idle_expiry", "absolute_expiry"}:
                session.refresh(access)
                if state == "absolute_expiry":
                    access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
                    session.commit()
                freeze_admin_clock(monkeypatch, admin_access.session_deadline(access))
            elif state == "other_session":
                browser.cookies.set(normal_cookie, "alternate")
            elif state == "bad_origin":
                headers["Origin"] = "https://other.example"
            elif state == "normal_csrf":
                headers["X-CSRF-Token"] = "wrong"
            elif state == "admin_csrf":
                headers["X-Admin-CSRF-Token"] = "wrong"

    old_admin_cookie = browser.cookies.get(admin_access.ADMIN_COOKIE)
    old_csrf_cookie = browser.cookies.get(admin_access.ADMIN_CSRF_COOKIE)
    response = browser.post(f"{PREFIX}/{route}", headers=headers, json=payload)
    assert response.status_code == (expected if expected is not None else (204 if route == "logout" else 200))
    if expected is None:
        assert response.headers["Cache-Control"] == "no-store"
        if route == "logout":
            browser.cookies.set(admin_access.ADMIN_COOKIE, old_admin_cookie)
            browser.cookies.set(admin_access.ADMIN_CSRF_COOKIE, old_csrf_cookie)
            assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 401
            assert browser.get("/api/v1/auth/me").status_code == 200
        elif route == "step-up/options":
            assert response.json()["ceremony"] == "authentication"
        elif route == "step-up/verify":
            assert "expires_at" in response.json()
        else:
            assert "absolute_expires_at" in response.json()


@pytest.mark.parametrize("route", ["options", "verify"])
@pytest.mark.parametrize("state, expected", [
    ("signed_out", 401), ("ordinary", 403), ("owner", 403), ("viewer", 403),
    ("revoked", 403), ("bad_origin", 403), ("normal_csrf", 403), ("valid", 200),
])
def test_admin_sign_in_routes_authorization_matrix(operator, session, route, state, expected):
    browser, user_id, library_id, _ = operator
    headers, payload = {}, {}
    if state == "signed_out":
        browser.cookies.delete(get_settings().session_cookie_name)
    elif state in {"ordinary", "viewer"}:
        membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
        if state == "ordinary":
            session.delete(membership)
        else:
            membership.role, membership.viewer_scope = "VIEWER", "CATALOG_ONLY"
        session.commit()
    elif state != "owner":
        prepare(session, user_id)
        if route == "verify":
            payload = {**Authenticator().proof(options(browser)), "confirmation": CODE}
        if state == "revoked":
            session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
            session.commit()
        elif state == "bad_origin":
            headers["Origin"] = "https://other.example"
        elif state == "normal_csrf":
            headers["X-CSRF-Token"] = "wrong"
    response = browser.post(f"{PREFIX}/{route}", headers=headers, json=payload)
    assert response.status_code == expected
    if state == "valid":
        assert response.headers["Cache-Control"] == "no-store"
        if route == "verify":
            assert response.json() == {"registered": True}
        else:
            assert response.json()["ceremony"] == "registration"


@pytest.mark.parametrize("route", ["options", "verify"])
@pytest.mark.parametrize("state, expected", [
    ("valid", 200), ("revoked", 403), ("bad_origin", 403),
    ("normal_csrf", 403), ("other_session", 403),
])
def test_registered_admin_sign_in_authorization(operator, session, route, state, expected):
    browser, user_id, *_ = operator
    prepare(session, user_id)
    key = Authenticator()
    open_session(browser, key)
    headers, payload = {}, {}
    if route == "verify":
        payload = key.proof(options(browser))
    if state == "revoked":
        session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
        session.commit()
    elif state == "bad_origin":
        headers["Origin"] = "https://other.example"
    elif state == "normal_csrf":
        headers["X-CSRF-Token"] = "wrong"
    elif state == "other_session":
        browser.cookies.set(get_settings().session_cookie_name, "alternate")
        if route == "options":
            expected = 200  # A new challenge belongs to the current ordinary session.
    response = browser.post(f"{PREFIX}/{route}", headers=headers, json=payload)
    assert response.status_code == expected
    if expected == 200:
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["registered" if route == "verify" else "ceremony"] == (
            False if route == "verify" else "authentication")


@pytest.mark.parametrize("absolute", [False, True])
def test_registered_admin_can_sign_in_after_admin_session_expiry(operator, session, monkeypatch, absolute):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    session.refresh(access)
    if absolute:
        access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
        session.commit()
    freeze_admin_clock(monkeypatch, admin_access.session_deadline(access))
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 401
    challenge = browser.post(f"{PREFIX}/options")
    assert challenge.status_code == 200 and challenge.json()["ceremony"] == "authentication"
    result = browser.post(f"{PREFIX}/verify", json=key.proof(challenge.json()))
    assert result.status_code == 200 and result.json() == {"registered": False}
    new_headers = {"X-Admin-CSRF-Token": browser.cookies[admin_access.ADMIN_CSRF_COOKIE]}
    assert browser.post(f"{PREFIX}/session", headers=new_headers).status_code == 200


def test_step_up_requires_its_own_assertion_and_expires_at_five_minutes(operator, session, monkeypatch):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    key = Authenticator()
    protected = f"{PREFIX}/test-protected-action"
    verify = f"{PREFIX}/step-up/verify"
    assert browser.post(f"{PREFIX}/step-up/options").status_code == 401
    assert browser.post(verify, json={}).status_code == 401
    assert browser.post(protected).status_code == 401
    headers = open_session(browser, key)
    started = admin_access.utc_value(access.last_active_at)
    clock = freeze_admin_clock(monkeypatch, started)
    assert browser.post(protected, headers=headers).status_code == 403
    proof = step_up_proof(browser, headers, key)
    assert browser.post(protected, headers=headers).status_code == 403
    clock.current += timedelta(seconds=10)
    verified = browser.post(verify, headers=headers, json=proof)
    assert verified.status_code == 200
    assert not verified.headers.get_list("set-cookie")
    expires = clock.current + timedelta(minutes=5)
    assert datetime.fromisoformat(verified.json()["expires_at"]) == expires
    assert browser.post(verify, headers=headers, json=proof).status_code == 403
    assert browser.post(protected, headers=headers).status_code == 204
    clock.current = expires - timedelta(microseconds=1)
    assert browser.get("/api/v1/auth/me").status_code == 200
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
    assert browser.post(protected, headers=headers).status_code == 204
    clock.current = expires
    assert browser.post(protected, headers=headers).status_code == 403
    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200


def test_step_up_enforces_origin_csrf_rp_and_user_verification(operator, session):
    browser, user_id, *_ = operator
    prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    verify = f"{PREFIX}/step-up/verify"
    protected = f"{PREFIX}/test-protected-action"
    valid = step_up_proof(browser, headers, key)
    for invalid in ({"Origin": "https://other.example"}, {"X-CSRF-Token": "wrong"}, {"X-Admin-CSRF-Token": "wrong"}):
        for route in ("step-up/options", "step-up/verify"):
            assert browser.post(f"{PREFIX}/{route}", headers=headers | invalid, json=valid).status_code == 403
    assert browser.post(verify, headers=headers, json=valid).status_code == 200
    for invalid in ({"Origin": "https://other.example"}, {"X-CSRF-Token": "wrong"}, {"X-Admin-CSRF-Token": "wrong"}):
        assert browser.post(protected, headers=headers | invalid).status_code == 403

    for invalid in ({"origin": "https://other.example"}, {"rp": "other.example"},
                    {"verified": False}, {"cross_origin": True}):
        proof = step_up_proof(browser, headers, key, **invalid)
        assert browser.post(verify, headers=headers, json=proof).json()["detail"] == "WebAuthn proof was rejected"
        assert browser.post(verify, headers=headers, json=proof).json()["detail"] == "WebAuthn challenge is unavailable"

    rejected = session.scalars(
        select(SecurityEvent).where(SecurityEvent.event_type == "admin_step_up_rejected")
    ).all()
    assert len(rejected) == 4
    for event in rejected:
        assert event.ip_address is None
        assert event.details == {"deployment_revision": admin_access.get_settings().deployment_revision}


def test_step_up_challenge_and_proof_follow_the_admin_session_and_role(operator, session):
    browser, user_id, *_ = operator
    prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    verify = f"{PREFIX}/step-up/verify"
    protected = f"{PREFIX}/test-protected-action"
    proof = step_up_proof(browser, headers, key)
    normal_cookie = get_settings().session_cookie_name
    browser.cookies.set(normal_cookie, "alternate")
    assert browser.post(verify, headers=headers, json=proof).status_code == 401
    browser.cookies.set(normal_cookie, "primary")
    assert browser.post(verify, headers=headers, json=proof).status_code == 200
    pending = step_up_proof(browser, headers, key)
    browser.cookies.set(normal_cookie, "alternate")
    assert browser.post(protected, headers=headers).status_code == 401
    browser.cookies.set(normal_cookie, "primary")
    assert browser.post(f"{PREFIX}/verify", json=key.proof(options(browser))).status_code == 200
    headers = {"X-Admin-CSRF-Token": browser.cookies[admin_access.ADMIN_CSRF_COOKIE]}
    assert browser.post(verify, headers=headers, json=pending).status_code == 403
    assert browser.post(protected, headers=headers).status_code == 403
    assert browser.post(verify, headers=headers, json=step_up_proof(browser, headers, key)).status_code == 200
    pending = step_up_proof(browser, headers, key)
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(verify, headers=headers, json=pending).status_code == 403
    assert browser.post(protected, headers=headers).status_code == 403


@pytest.mark.parametrize("absolute", [False, True])
def test_step_up_respects_admin_idle_and_absolute_deadlines(operator, session, monkeypatch, absolute):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    started = admin_access.utc_value(access.last_active_at)
    clock = freeze_admin_clock(monkeypatch, started)
    deadline = started + timedelta(minutes=30 if absolute else 15)
    if absolute:
        clock.current = started + timedelta(minutes=14)
        assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
        clock.current += timedelta(minutes=14)
        assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
    last_active_at = admin_access.utc_value(access.last_active_at)
    clock.current = deadline - timedelta(seconds=30)
    verify = f"{PREFIX}/step-up/verify"
    result = browser.post(verify, headers=headers, json=step_up_proof(browser, headers, key))
    assert result.status_code == 200
    assert datetime.fromisoformat(result.json()["expires_at"]) == deadline
    assert admin_access.utc_value(access.last_active_at) == last_active_at
    protected = f"{PREFIX}/test-protected-action"
    assert browser.post(protected, headers=headers).status_code == 204
    pending = step_up_proof(browser, headers, key)
    assert browser.post(protected, headers=headers).status_code == 403
    clock.current = deadline
    assert browser.post(protected, headers=headers).status_code == 401
    assert browser.post(verify, headers=headers, json=pending).status_code == 401
    assert browser.post(f"{PREFIX}/step-up/options", headers=headers).status_code == 401


def test_step_up_challenge_cannot_be_used_for_sign_in_and_expires(operator, session, monkeypatch):
    browser, user_id, *_ = operator
    access = prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    clock = freeze_admin_clock(monkeypatch, admin_access.utc_value(access.last_active_at))
    proof = step_up_proof(browser, headers, key)
    login_options = options(browser)
    assert browser.post(f"{PREFIX}/verify", json=proof).status_code == 403
    verify = f"{PREFIX}/step-up/verify"
    assert browser.post(verify, headers=headers, json=key.proof(login_options)).status_code == 403
    proof = step_up_proof(browser, headers, key)
    clock.current += admin_access.CHALLENGE_LIFETIME
    assert browser.post(verify, headers=headers, json=proof).status_code == 403
    assert browser.post(f"{PREFIX}/test-protected-action", headers=headers).status_code == 403


def test_account_invitation_revocation_checks_role_session_csrf_and_origin(operator, session):
    browser, user_id, *_ = operator
    path = "/api/v1/admin/account-invitations/revoke"
    payload = {"invitation_id": str(uuid4())}
    normal_cookie = get_settings().session_cookie_name
    browser.cookies.delete(normal_cookie)
    assert browser.post(path, json=payload).status_code == 401
    browser.cookies.set(normal_cookie, "primary")
    assert browser.post(path, json=payload).status_code == 403
    prepare(session, user_id)
    assert browser.post(path, json=payload).status_code == 401
    key = Authenticator()
    headers = open_session(browser, key)
    assert browser.post(path, headers=headers, json=payload).status_code == 403
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    for invalid in ({"Origin": "https://other.example"}, {"X-CSRF-Token": "wrong"}, {"X-Admin-CSRF-Token": "wrong"}):
        assert browser.post(path, headers=headers | invalid, json=payload).status_code == 403
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(path, headers=headers, json=payload).status_code == 403


@pytest.mark.parametrize("absolute", [False, True])
def test_account_invitation_creation_rejects_unauthorized_requests(operator, session, monkeypatch, absolute):
    browser, user_id, library_id, _ = operator
    path = "/api/v1/admin/account-invitations/create"
    normal_cookie = get_settings().session_cookie_name
    browser.cookies.delete(normal_cookie)
    assert browser.post(path).status_code == 401
    browser.cookies.set(normal_cookie, "primary")
    assert browser.post(path).status_code == 403  # Owner
    membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
    membership.role = "VIEWER"
    membership.viewer_scope = "CATALOG_ONLY"
    session.commit()
    assert browser.post(path).status_code == 403
    session.delete(membership)
    session.commit()
    assert browser.post(path).status_code == 403  # Ordinary account

    access = prepare(session, user_id)
    assert browser.post(path).status_code == 401
    headers = open_session(browser)
    for invalid in (
        {"Origin": "https://other.example"}, {"Origin": ""},
        {"X-CSRF-Token": "wrong"}, {"X-Admin-CSRF-Token": "wrong"},
    ):
        assert browser.post(path, headers=headers | invalid).status_code == 403
    assert browser.post(path).status_code == 403  # Missing admin CSRF header
    browser.cookies.set(normal_cookie, "alternate")
    assert browser.post(path, headers=headers).status_code == 401
    browser.cookies.set(normal_cookie, "primary")

    session.refresh(access)
    if absolute:
        access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
        session.commit()
    with monkeypatch.context() as clock:
        freeze_admin_clock(clock, admin_access.session_deadline(access))
        assert browser.post(path, headers=headers).status_code == 401
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(path, headers=headers).status_code == 403


@pytest.mark.parametrize("operation", ["request-state-confirmation", "apply-action"])
def test_account_actions_check_platform_session_and_origin(operator, session, operation):
    browser, user_id, *_ = operator
    path = f"/api/v1/admin/accounts/{operation}"
    payload = {"account_id": str(uuid4()), "action": "suspend", "reason": "account-security"}
    assert browser.post(path, json=payload).status_code == 403
    prepare(session, user_id)
    assert browser.post(path, json=payload).status_code == 401
    headers = open_session(browser)
    for invalid in ({"Origin": "https://other.example"}, {"X-CSRF-Token": "wrong"},
                    {"X-Admin-CSRF-Token": "wrong"}):
        assert browser.post(path, headers=headers | invalid, json=payload).status_code == 403
    expected = 503 if operation == "request-state-confirmation" else 403
    assert browser.post(path, headers=headers, json=payload).status_code == expected
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(path, headers=headers, json=payload).status_code == 403


@pytest.mark.parametrize("operation, action", [
    ("request-state-confirmation", "suspend"), ("request-state-confirmation", "reactivate"),
    ("apply-action", "suspend"), ("apply-action", "reactivate"),
    ("apply-action", "revoke_sessions"), ("revoke", None),
])
@pytest.mark.parametrize("state, expected", [
    ("signed_out", 401), ("ordinary", 403), ("owner", 403), ("viewer", 403),
    ("normal_only", 401), ("revoked", 403), ("idle_expiry", 401),
    ("absolute_expiry", 401), ("other_session", 401), ("bad_origin", 403),
    ("normal_csrf", 403), ("admin_csrf", 403), ("no_step_up", 403), ("valid", None),
])
def test_account_action_authorization_matrix(operator, session, monkeypatch, email_sender, operation, action, state, expected):
    """Use real guards and routes; PostgreSQL transactional writes are tested separately."""
    browser, user_id, library_id, _ = operator
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL", "operator-mailbox@example.com")
    monkeypatch.setenv("BOOKPILE_SERVER_ACCOUNT_REVIEW_EMAIL", "review@example.com")
    get_settings.cache_clear()
    browser.app.dependency_overrides[get_confirmation_sender] = lambda: email_sender
    browser.app.dependency_overrides[get_email_sender] = lambda: email_sender
    target = User(username="synthetic_target", email="target@example.test", password_hash="unused",
                  state="suspended" if action == "reactivate" else "active", email_verified_at=datetime.now(UTC))
    session.add(target)
    session.commit()
    account_path = "/api/v1/admin/accounts"
    path = ("/api/v1/admin/account-invitations/revoke" if operation == "revoke"
            else f"{account_path}/{operation}")
    payload = ({"invitation_id": str(uuid4())} if operation == "revoke" else
               {"account_id": str(target.id), "action": action, "reason": "account-security"})
    normal_cookie = get_settings().session_cookie_name
    headers = {}
    if state == "signed_out":
        browser.cookies.delete(normal_cookie)
    elif state in {"ordinary", "viewer"}:
        membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
        if state == "ordinary":
            session.delete(membership)
        else:
            membership.role, membership.viewer_scope = "VIEWER", "CATALOG_ONLY"
        session.commit()
    elif state != "owner":
        access = prepare(session, user_id)
        if state != "normal_only":
            key = Authenticator()
            headers = open_session(browser, key)
            if operation != "request-state-confirmation" and state != "no_step_up":
                proof = step_up_proof(browser, headers, key)
                assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
            if state == "revoked":
                session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
                session.commit()
            elif state in {"idle_expiry", "absolute_expiry"}:
                session.refresh(access)
                if state == "absolute_expiry":
                    access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
                    session.commit()
                freeze_admin_clock(monkeypatch, admin_access.session_deadline(access))
            elif state == "other_session":
                browser.cookies.set(normal_cookie, "alternate")
            elif state == "bad_origin":
                headers["Origin"] = "https://other.example"
            elif state == "normal_csrf":
                headers["X-CSRF-Token"] = "wrong"
            elif state == "admin_csrf":
                headers["X-Admin-CSRF-Token"] = "wrong"

    # Confirmation requests do not require step-up; prove successful access.
    if operation == "request-state-confirmation" and state == "no_step_up":
        expected = None
    if expected is None and operation == "apply-action" and action != "revoke_sessions":
        confirmation = browser.post(f"{account_path}/request-state-confirmation", headers=headers, json=payload)
        assert confirmation.status_code == 200
        payload["confirmation"] = email_sender.emails[-1].text.split(
            "Single-use code (valid for ten minutes): ")[1].splitlines()[0]
    original_scalar = session.scalar
    calls = []

    def scalar(statement, *args, **kwargs):
        sql = str(statement)
        if "platform_actions.apply_account_action" in sql or "platform_actions.revoke_account_invitation" in sql:
            calls.append(args[0])
            return "revoked" if operation == "revoke" else "applied"
        return original_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", scalar)
    response = browser.post(path, headers=headers, json=payload)
    assert response.status_code == (expected if expected is not None else (200 if operation == "request-state-confirmation" else 204))
    if expected is not None:
        assert not calls and not email_sender.emails
    else:
        assert response.headers["Cache-Control"] == "no-store"
        assert len(calls) == (0 if operation == "request-state-confirmation" else 1)
        if calls:
            assert calls[0]["operator"] == user_id
            assert calls[0]["account" if operation == "apply-action" else "invitation"] == (
                target.id if operation == "apply-action" else UUID(payload["invitation_id"]))


def test_new_account_confirmation_reference_matches_email_and_replaces_the_old_code(
    operator, session, monkeypatch, email_sender,
):
    browser, user_id, *_ = operator
    monkeypatch.setenv("BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL", "operator@example.com")
    get_settings.cache_clear()
    browser.app.dependency_overrides[get_confirmation_sender] = lambda: email_sender
    target = User(username="synthetic_suspended", email="suspended@example.com", state="suspended",
                  email_verified_at=datetime.now(UTC), password_hash="unused")
    session.add(target)
    session.commit()
    prepare(session, user_id)
    key = Authenticator()
    headers = open_session(browser, key)
    path = "/api/v1/admin/accounts"
    payload = {"account_id": str(target.id), "action": "reactivate", "reason": "review-complete"}

    def request_code():
        response = browser.post(f"{path}/request-state-confirmation", headers=headers, json=payload)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        reference = response.json()["reference"]
        email = email_sender.emails[-1]
        assert f"[{reference}]" in email.subject
        assert f"Reference: {reference}" in email.text
        code = email.text.split("Single-use code (valid for ten minutes): ")[1].splitlines()[0]
        if code in response.text:
            pytest.fail("Operator code appeared in the response", pytrace=False)
        return reference, code

    first_reference, first_code = request_code()
    latest_reference, _ = request_code()
    assert first_reference != latest_reference
    proof = step_up_proof(browser, headers, key)
    assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200
    response = browser.post(f"{path}/apply-action", headers=headers, json={**payload, "confirmation": first_code})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "confirmation_incorrect"
    if first_code in response.text:
        pytest.fail("Operator code appeared in the rejection", pytrace=False)


@pytest.mark.parametrize("query", ["list", "detail", "health", "storage-capacity"])
@pytest.mark.parametrize("absolute", [False, True])
def test_read_only_queries_enforce_admin_session(operator, session, monkeypatch, tmp_path, query, absolute):
    browser, user_id, library_id, _ = operator
    path = f"{PREFIX}/health" if query == "health" else f"/api/v1/admin/accounts/{query}"
    payload = {"account_id": str(user_id)} if query == "detail" else {}
    monkeypatch.setattr(admin_access, "REPORT_DIRECTORY", tmp_path)
    normal_cookie = get_settings().session_cookie_name
    browser.cookies.delete(normal_cookie)
    assert browser.post(path, json=payload).status_code == 401
    browser.cookies.set(normal_cookie, "primary")
    assert browser.post(path, json=payload).status_code == 403  # Owner
    membership = session.query(LibraryMembership).filter_by(user_id=user_id, library_id=library_id).one()
    membership.role = "VIEWER"
    membership.viewer_scope = "CATALOG_ONLY"
    session.commit()
    assert browser.post(path, json=payload).status_code == 403  # Viewer
    session.delete(membership)
    session.commit()
    assert browser.post(path, json=payload).status_code == 403  # Ordinary user without membership

    access = prepare(session, user_id)
    assert browser.post(path, json=payload).status_code == 401  # Assignment with ordinary session only
    headers = open_session(browser)
    assert browser.post(path, json=payload).status_code == 403
    for invalid in (
        {"Origin": "https://other.example"}, {"X-CSRF-Token": "wrong"}, {"X-Admin-CSRF-Token": "wrong"},
    ):
        assert browser.post(path, headers=headers | invalid, json=payload).status_code == 403
    browser.cookies.set(normal_cookie, "alternate")
    assert browser.post(path, headers=headers, json=payload).status_code == 401
    browser.cookies.set(normal_cookie, "primary")

    response = browser.post(path, headers=headers, json=payload)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    if query == "health":
        assert set(response.json()) == {"service", "backup", "email", "deep", "d5"}
        assert response.json()["backup"] == {"state": "missing", "checked_at": None}
    if query == "storage-capacity":
        assert response.json() == {"allocated_quota_bytes": 0, "used_bytes": 0, "remaining_quota_bytes": 0}
    session.refresh(access)
    if absolute:
        access.last_active_at = admin_access.utc_value(access.absolute_expires_at) - timedelta(minutes=1)
        session.commit()
    with monkeypatch.context() as clock:
        freeze_admin_clock(clock, admin_access.session_deadline(access))
        assert browser.post(path, headers=headers, json=payload).status_code == 401
    session.execute(delete(PlatformRole).where(PlatformRole.user_id == user_id))
    session.commit()
    assert browser.post(path, headers=headers, json=payload).status_code == 403


def test_admin_health_returns_only_aggregate_results_and_does_not_extend_session(
    operator, session, monkeypatch, tmp_path,
):
    browser, user_id, _, _ = operator
    access = prepare(session, user_id)
    headers = open_session(browser)
    session.refresh(access)
    last_active = access.last_active_at
    monkeypatch.setattr(admin_access, "REPORT_DIRECTORY", tmp_path)
    now = datetime.now(UTC)
    (tmp_path / "email.json").write_text(json.dumps({
        "checked_at": now.isoformat(), "status": "attention", "failed": 2, "overdue": 1,
        "recipient": "disposable@example.test", "body": "synthetic content",
    }))
    (tmp_path / "backup.json").write_text(json.dumps({
        "checked_at": (now - timedelta(hours=1)).isoformat(), "backup_id": "synthetic-backup",
    }))

    def unavailable_storage():
        class Storage:
            def check_ready(self):
                raise RuntimeError("synthetic private endpoint details")
        return Storage()

    monkeypatch.setitem(browser.app.dependency_overrides, get_private_object_storage, unavailable_storage)
    response = browser.post(f"{PREFIX}/health", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert set(body["service"]) == {"checked_at", "database", "private_objects"}
    assert body["service"]["database"] == "ready"
    assert body["service"]["private_objects"] == "unavailable"
    assert body["email"] == {
        "checked_at": now.isoformat(), "state": "current", "status": "attention", "failed": 2, "overdue": 1,
    }
    assert body["backup"] == {"checked_at": (now - timedelta(hours=1)).isoformat(), "state": "stale"}
    assert "synthetic" not in response.text
    session.refresh(access)
    assert access.last_active_at == last_active


def test_admin_api_route_inventory_has_authorization_evidence():
    # Keep the inventory tied to actual registered endpoints, not source-file
    # guesses. Adding an admin endpoint requires an explicit evidence mapping.
    routes = {
        "/api/v1/admin/access/options": test_admin_sign_in_routes_authorization_matrix,
        "/api/v1/admin/access/verify": test_admin_sign_in_routes_authorization_matrix,
        "/api/v1/admin/access/step-up/options": test_admin_session_routes_authorization_matrix,
        "/api/v1/admin/access/step-up/verify": test_admin_session_routes_authorization_matrix,
        "/api/v1/admin/access/session": test_admin_session_routes_authorization_matrix,
        "/api/v1/admin/access/logout": test_admin_session_routes_authorization_matrix,
        "/api/v1/admin/access/health": test_read_only_queries_enforce_admin_session,
        "/api/v1/admin/accounts/list": test_read_only_queries_enforce_admin_session,
        "/api/v1/admin/accounts/detail": test_read_only_queries_enforce_admin_session,
        "/api/v1/admin/accounts/storage-capacity": test_read_only_queries_enforce_admin_session,
        "/api/v1/admin/accounts/request-state-confirmation": test_account_action_authorization_matrix,
        "/api/v1/admin/accounts/apply-action": test_account_action_authorization_matrix,
        "/api/v1/admin/account-invitations/create": test_account_invitation_creation_rejects_unauthorized_requests,
        "/api/v1/admin/account-invitations/revoke": test_account_action_authorization_matrix,
        "/api/v1/admin/security-cases/query": test_security_case_route_authorization_matrix,
        "/api/v1/admin/security-cases/open": test_security_case_route_authorization_matrix,
        "/api/v1/admin/security-cases/close": test_security_case_route_authorization_matrix,
        "/api/v1/admin/security-cases/events": test_security_case_route_authorization_matrix,
        "/api/v1/admin/security-cases/reveal": test_security_case_route_authorization_matrix,
    }
    contexts = list(iter_route_contexts(create_app().routes))
    registered = {route.path for route in contexts if route.path.startswith("/api/v1/admin/")}
    assert registered == set(routes)
    assert all(callable(test) for test in routes.values())
    assert all("POST" in route.methods for route in contexts if route.path in registered)


def test_account_directory_paginates_and_returns_only_account_facts(operator, session):
    browser, user_id, library_id, inactive_library_id = operator
    now = datetime.now(UTC).replace(microsecond=0)
    last_success = now - timedelta(days=2)
    candidates = [
        User(username=f"synthetic_{idx:02}", email=f"synthetic_{idx:02}@example.test", password_hash="unused")
        for idx in range(25)
    ]
    owner, viewer = candidates[:2]
    owner.state = "suspended"
    session.add_all(candidates)
    session.get(Library, inactive_library_id).state = "pending_deletion"
    session.flush()
    session.add_all([
        LibraryMembership(user_id=owner.id, library_id=library_id, role="OWNER"),
        LibraryMembership(user_id=owner.id, library_id=inactive_library_id, role="OWNER"),
        LibraryMembership(user_id=viewer.id, library_id=library_id, role="VIEWER", viewer_scope="CATALOG_ONLY"),
        AccountStorageEntitlement(user_id=owner.id, limit_bytes=100_000_000),
        AccountStorageEntitlement(user_id=viewer.id, limit_bytes=100_000_000),
        UserProfile(user_id=owner.id, display_name="Synthetic private profile"),
        SecurityEvent(user_id=owner.id, event_type="login_succeeded", occurred_at=now - timedelta(days=8)),
        SecurityEvent(user_id=owner.id, event_type="login_succeeded", occurred_at=last_success,
                      ip_address="192.0.2.10", details={"synthetic_private_detail": True}),
        SecurityEvent(user_id=owner.id, event_type="login_failed", occurred_at=now),
        SecurityEvent(user_id=viewer.id, event_type="login_succeeded", occurred_at=now),
    ])
    session.flush()
    session.add_all([
        LibraryStorageAllocation(user_id=owner.id, library_id=library_id, allocated_bytes=320),
        LibraryStorageAllocation(user_id=user_id, library_id=library_id, allocated_bytes=680),
        LibraryStorageAllocation(user_id=owner.id, library_id=inactive_library_id, allocated_bytes=900),
    ])
    session.commit()
    prepare(session, user_id)
    headers = open_session(browser)
    directory = "/api/v1/admin/accounts"

    first = browser.post(f"{directory}/list", headers=headers, json={}).json()
    assert len(first["accounts"]) == first["next_offset"] == 25
    assert [item["username"] for item in first["accounts"]] == [account.username for account in candidates]
    assert first["accounts"][0] == {
        "account_id": str(owner.id), "username": owner.username, "state": "suspended", "is_system_admin": False,
    }
    second = browser.post(f"{directory}/list", headers=headers, json={"offset": first["next_offset"]}).json()
    assert second == {"accounts": [{
        "account_id": str(user_id), "username": "test_operator", "state": "active", "is_system_admin": True,
    }], "next_offset": None}
    assert browser.post(f"{directory}/list", headers=headers, json={"offset": -1}).status_code == 422

    def detail(account_id):
        return browser.post(f"{directory}/detail", headers=headers, json={"account_id": str(account_id)})

    owner_detail = detail(owner.id).json()
    assert datetime.fromisoformat(owner_detail["last_successful_login_at"]) == last_success
    assert owner_detail == {
        **first["accounts"][0],
        "last_successful_login_at": owner_detail["last_successful_login_at"],
        "storage_used_bytes": 320 + calculate_account_data_bytes(session, owner.id),
        "storage_limit_bytes": 100_000_000,
        "state_confirmation_available": False,
        "suspension_review_available": False,
    }
    assert detail(viewer.id).json()["storage_used_bytes"] == calculate_account_data_bytes(session, viewer.id) == 0
    missing = detail(candidates[2].id).json()
    assert missing["last_successful_login_at"] is missing["storage_used_bytes"] is missing["storage_limit_bytes"] is None
    assert detail(uuid4()).status_code == 404
    assert detail("invalid-id").status_code == 422

    image = UserProfileImage(
        user_id=owner.id, object_key="synthetic-private-object", media_type="image/webp",
        byte_size=512, width_px=1, height_px=1, sha256="a" * 64, created_at=now, updated_at=now,
    )
    session.add(image)
    session.add(UserProfile(user_id=candidates[2].id, display_name="Unentitled profile"))
    session.commit()
    image_record = session.execute(select(UserProfileImage.__table__)).mappings().one()
    expected_used = owner_detail["storage_used_bytes"] + logical_record_bytes("user_profile_images", image_record) + 512
    response = browser.post(f"{directory}/storage-capacity", headers=headers)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "allocated_quota_bytes": 200_000_000,
        "used_bytes": expected_used,
        "remaining_quota_bytes": 200_000_000 - expected_used,
    }

    session.add(AccountStorageEntitlement(user_id=user_id, limit_bytes=60_000_000))
    session.commit()
    response = browser.post(f"{directory}/storage-capacity", headers=headers)
    assert response.json() == {
        "allocated_quota_bytes": 260_000_000,
        "used_bytes": expected_used + 680,
        "remaining_quota_bytes": 260_000_000 - expected_used - 680,
    }
