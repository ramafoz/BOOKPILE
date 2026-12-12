"""Opt-in PostgreSQL gate for Phase 1.

Set BOOKPILE_SERVER_TEST_DATABASE_URL to a disposable database whose name ends
in `_test`. The safety suffix prevents this test from targeting a normal or
production database accidentally.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from json import dumps
from multiprocessing import get_context
from pathlib import Path
from threading import Barrier
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from bookpile_server import platform_enrolment
from bookpile_server.admin_audit import verify
from bookpile_server.api import dependencies as api_dependencies
from bookpile_server.api.routes.admin_account_actions import get_confirmation_sender
from bookpile_server.api.routes import admin_access
from bookpile_server.api.routes.admin_access import ADMIN_CSRF_COOKIE
from bookpile_server.config import Settings, get_settings
from bookpile_server.cover_storage import FilesystemCoverStorage
from bookpile_server.database import get_session
from bookpile_server.email_outbox import EmailPayloadCipher, TransactionalOutboxEmailSender
from bookpile_server.general_api_limits import GeneralApiRateLimitMiddleware
from bookpile_server.main import create_app
from bookpile_server.models import (
    AccountStorageEntitlement,
    AccountInvitation,
    AccountActionToken,
    Book,
    BookContributor,
    Bookcase,
    Container,
    ContributorRole,
    EmailOutboxMessage,
    Library,
    LibraryAuditEvent,
    LibraryInvitation,
    LibraryMembership,
    Loan,
    PersonalBookRecord,
    PlatformAdminAccess,
    PlatformAdminRecoveryCode,
    PlatformAdminRecoveryState,
    PlatformRole,
    PlatformAccountConfirmation,
    OperationLease,
    RateLimitBucket,
    ReadingSession,
    SecurityEvent,
    Shelf,
    User,
    UserSession,
    VisualBookcaseLayout,
    VisualContainerLayout,
    VisualOutsideArea,
    VisualShelfLayout,
)
from bookpile_server.operational_backup import PostgresTools
from bookpile_server.platform_recovery import (
    RecoveryRequest, _emergency_with_confirmed_email, _recover_with_confirmed_email,
)
from bookpile_server.operational_backup import OperationalBackupService
from bookpile_server.cli.operational_backup import table_counts
from bookpile_server.repositories.account_actions import AccountActionRepository
from bookpile_server.repositories.account_invitations import (
    AccountInvitationRepository,
)
from bookpile_server.repositories.auth import AuthRepository
from bookpile_server.repositories.books import BookRepository
from bookpile_server.repositories.libraries import LibraryRepository
from bookpile_server.repositories.loans import LoanRepository
from bookpile_server.repositories.operation_leases import OperationLeaseRepository
from bookpile_server.repositories.readings import ReadingRepository
from bookpile_server.repositories.storage import StorageRepository
from bookpile_server.security.passwords import hash_password
from bookpile_server.services.account_invitations import (
    AccountInvitationError,
    AccountInvitationService,
    hash_invitation_token,
)
from bookpile_server.services.auth import AuthService, InvalidSessionError, hash_session_secret
from bookpile_server.services.libraries import FinalOwnerError, LibraryService
from bookpile_server.services.library_access import LibraryNotFoundError
from bookpile_server.services.loans import LoanConflictError, LoanService
from bookpile_server.services.operation_leases import (
    LeaseRequest,
    OperationLeaseManager,
    OperationLeaseUnavailableError,
    RenewableOperationLeaseGuard,
)
from bookpile_server.services.readings import ReadingConflictError, ReadingService
from bookpile_server.services.storage import StorageService
from bookpile_server.services.storage_accounting import calculate_library_logical_bytes

from test_account_invitations import registration_payload
from test_operational_backup import MemoryRepository
from test_admin_access import Authenticator, CODE, CSRF, ORIGIN, PREFIX, options, step_up_proof
from bookpile_server.services.storage_domain import InsufficientSharedCapacity


TEST_DATABASE_URL = os.getenv("BOOKPILE_SERVER_TEST_DATABASE_URL")
RESTORE_TEST_DATABASE_URL = os.getenv("BOOKPILE_SERVER_RESTORE_TEST_DATABASE_URL")


@pytest.mark.skipif(not TEST_DATABASE_URL, reason="Disposable PostgreSQL database required")
def test_postgresql_simultaneous_recovery_consumes_one_code(monkeypatch):
    from hashlib import sha256

    url = make_url(TEST_DATABASE_URL)
    assert url.get_backend_name() == "postgresql" and (url.database or "").endswith("_test")
    monkeypatch.setenv("BOOKPILE_SERVER_DATABASE_URL", TEST_DATABASE_URL)
    engine = create_engine(url)
    alembic = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(alembic, "head")
    user_id = uuid4()
    now = datetime.now(UTC)
    code = bytes(range(16))
    try:
        with Session(engine) as session, session.begin():
            session.add(User(id=user_id, username="recovery-race", email="race@example.test",
                             password_hash="unused", state="active", email_verified_at=now))
            session.flush()
            session.add(PlatformRole(user_id=user_id, role="SYSTEM_ADMIN"))
            session.flush()
            session.add(PlatformAdminAccess(user_id=user_id, bootstrap_hash="a" * 64,
                                            bootstrap_expires_at=now, credential_id=b"race-key",
                                            public_key=b"race-public-key", sign_count=1))
            session.add(PlatformAdminRecoveryCode(user_id=user_id, code_hash=sha256(code).digest()))
        barrier = Barrier(2)

        def attempt(_):
            request = RecoveryRequest(user_id, "test-operator", "incident-response", uuid4())
            barrier.wait()
            return _recover_with_confirmed_email(
                engine, request, operator_email="independent@example.test", confirmation="synthetic-mail-code",
                expires_at=datetime.now(UTC) + timedelta(minutes=10), recovery_code=code.hex(),
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        assert sorted(results) == [False, True]
        with Session(engine) as session:
            assert session.get(PlatformAdminRecoveryCode, (user_id, sha256(code).digest())).consumed_at is not None
            assert session.get(PlatformAdminAccess, user_id).credential_id is None
            assert session.get(PlatformAdminRecoveryState, user_id).pending_recovery is not None
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
            # This test owns a fresh disposable `_test` database. The audit
            # migration intentionally refuses downgrade until its rows are removed.
            connection.execute(text("TRUNCATE admin_audit.entries"))
            connection.execute(text(
                "UPDATE admin_audit.chain_state SET last_sequence_id = 0, last_hash = repeat('0', 64)"
            ))
        command.downgrade(alembic, "base")
        engine.dispose()


@pytest.mark.skipif(not TEST_DATABASE_URL or not RESTORE_TEST_DATABASE_URL,
                    reason="Two disposable PostgreSQL databases required")
def test_restore_incomplete_recovery_allows_fresh_emergency(monkeypatch, tmp_path):
    source_url, target_url = make_url(TEST_DATABASE_URL), make_url(RESTORE_TEST_DATABASE_URL)
    assert source_url.get_backend_name() == target_url.get_backend_name() == "postgresql"
    assert (source_url.database or "").endswith("_test") and (target_url.database or "").endswith("_test")
    assert source_url != target_url
    monkeypatch.setenv("BOOKPILE_SERVER_DATABASE_URL", TEST_DATABASE_URL)
    source, target = create_engine(source_url), create_engine(target_url)
    alembic = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    service = OperationalBackupService(MemoryRepository(), encryption_secret="synthetic-test-secret",
                                       staging_root=tmp_path / "staging")
    source_objects = FilesystemCoverStorage(tmp_path / "source")
    target_objects = FilesystemCoverStorage(tmp_path / "target")
    user_id, old_reference = uuid4(), uuid4()
    target_was_empty = False
    try:
        command.upgrade(alembic, "head")
        now = datetime.now(UTC)
        with Session(source) as session, session.begin():
            session.add(User(id=user_id, username="incomplete-recovery", email="incomplete@example.test",
                             password_hash="unused", state="active", email_verified_at=now))
            session.flush()
            session.add(PlatformRole(user_id=user_id, role="SYSTEM_ADMIN"))
            session.flush()
            session.add(PlatformAdminAccess(user_id=user_id, bootstrap_hash="a" * 64,
                                            bootstrap_expires_at=now + timedelta(minutes=10)))
            session.add(PlatformAdminRecoveryState(user_id=user_id, pending_recovery=old_reference))
        with source.connect() as connection:
            transaction = connection.begin()
            connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            snapshot = connection.scalar(text("SELECT pg_export_snapshot()"))
            counts = table_counts(connection)
            result = service.create(
                create_database_dump=lambda path: PostgresTools(TEST_DATABASE_URL).dump(path, snapshot=snapshot),
                source_objects=source_objects, expected_objects=[], table_counts=counts,
                schema_revision="0035_admin_recovery_state", deployment_revision="synthetic",
            )
            transaction.rollback()

        def verify_empty():
            nonlocal target_was_empty
            assert not inspect(target).get_table_names(schema="public")
            target_was_empty = True

        def restored_counts():
            with target.connect() as connection:
                return table_counts(connection, restored_schema=True)

        service.restore(result.backup_id, target_objects=target_objects, ensure_database_empty=verify_empty,
                        restore_database=PostgresTools(RESTORE_TEST_DATABASE_URL).restore,
                        read_table_counts=restored_counts)
        with Session(target) as session:
            assert session.get(PlatformAdminAccess, user_id).credential_id is None
            assert session.get(PlatformAdminRecoveryState, user_id) is None
            assert session.get(PlatformAdminAccess, user_id).bootstrap_expires_at <= datetime.now(UTC)
        new_reference = uuid4()
        request = RecoveryRequest(user_id, "test-operator", "incident-response", new_reference)
        assert _emergency_with_confirmed_email(
            target, request, operator_email="independent@example.test", confirmation="new-synthetic-confirmation",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        with Session(target) as session:
            assert session.get(PlatformAdminRecoveryState, user_id).pending_recovery == new_reference
            assert session.get(PlatformAdminAccess, user_id).bootstrap_hash == hash_session_secret(
                "new-synthetic-confirmation"
            )
            assert session.scalar(select(PlatformAdminRecoveryCode)) is None
    finally:
        if target_was_empty:
            with target.begin() as connection:
                connection.execute(text("DROP SCHEMA IF EXISTS platform_actions CASCADE"))
                connection.execute(text("DROP SCHEMA IF EXISTS admin_audit CASCADE"))
                connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
                connection.execute(text("CREATE SCHEMA public"))
        with source.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
        command.downgrade(alembic, "base")
        source.dispose()
        target.dispose()


@pytest.mark.skipif(not TEST_DATABASE_URL or not RESTORE_TEST_DATABASE_URL,
                    reason="Two disposable PostgreSQL databases required")
def test_restore_snapshot_before_recovery_storage(monkeypatch, tmp_path):
    source_url, target_url = make_url(TEST_DATABASE_URL), make_url(RESTORE_TEST_DATABASE_URL)
    assert source_url.get_backend_name() == target_url.get_backend_name() == "postgresql"
    assert (source_url.database or "").endswith("_test") and (target_url.database or "").endswith("_test")
    assert source_url != target_url
    monkeypatch.setenv("BOOKPILE_SERVER_DATABASE_URL", TEST_DATABASE_URL)
    source, target = create_engine(source_url), create_engine(target_url)
    alembic = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    service = OperationalBackupService(MemoryRepository(), encryption_secret="synthetic-test-secret",
                                       staging_root=tmp_path / "staging")
    source_objects = FilesystemCoverStorage(tmp_path / "source")
    target_objects = FilesystemCoverStorage(tmp_path / "target")
    target_was_empty = False
    try:
        command.upgrade(alembic, "0033_admin_security_cases")
        with source.begin() as connection:
            connection.execute(text("""
                INSERT INTO users (id, username, email, password_hash)
                VALUES (:id, 'old-snapshot', 'old@example.test', 'unused')
            """), {"id": uuid4()})
        with source.connect() as connection:
            transaction = connection.begin()
            connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            snapshot = connection.scalar(text("SELECT pg_export_snapshot()"))
            counts = table_counts(connection, restored_schema=True)
            assert "platform_admin_recovery_codes" not in counts
            result = service.create(
                create_database_dump=lambda path: PostgresTools(TEST_DATABASE_URL).dump(path, snapshot=snapshot),
                source_objects=source_objects, expected_objects=[], table_counts=counts,
                schema_revision="0033_admin_security_cases", deployment_revision="synthetic",
            )
            transaction.rollback()

        def verify_empty():
            nonlocal target_was_empty
            assert not inspect(target).get_table_names(schema="public")
            target_was_empty = True

        def restored_counts():
            with target.connect() as connection:
                return table_counts(connection, restored_schema=True)

        manifest = service.restore(result.backup_id, target_objects=target_objects,
                                   ensure_database_empty=verify_empty,
                                   restore_database=PostgresTools(RESTORE_TEST_DATABASE_URL).restore,
                                   read_table_counts=restored_counts)
        assert manifest["table_counts"] == counts == restored_counts()
        with target.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM users")) == 1
            assert connection.scalar(text("SELECT to_regclass('public.platform_admin_recovery_codes')")) is None
    finally:
        # This target is explicitly disposable and must be empty for the next
        # independent cross-cluster restore in this integration suite.
        if target_was_empty:
            with target.begin() as connection:
                connection.execute(text("DROP SCHEMA IF EXISTS platform_actions CASCADE"))
                connection.execute(text("DROP SCHEMA IF EXISTS admin_audit CASCADE"))
                connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
                connection.execute(text("CREATE SCHEMA public"))
        with source.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE username = 'old-snapshot'"))
        command.downgrade(alembic, "base")
        source.dispose()
        target.dispose()


@pytest.mark.skipif(not TEST_DATABASE_URL, reason="Disposable PostgreSQL database required")
def test_postgresql_admin_recovery_storage_boundary(monkeypatch):
    url = make_url(TEST_DATABASE_URL)
    assert url.get_backend_name() == "postgresql" and (url.database or "").endswith("_test")
    monkeypatch.setenv("BOOKPILE_SERVER_DATABASE_URL", TEST_DATABASE_URL)
    engine = create_engine(url)
    alembic = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(alembic, "head")
    target = uuid4()
    insert_code = text("""
        INSERT INTO platform_admin_recovery_codes (user_id, code_hash)
        VALUES (:id, :digest)
    """)
    data = {"id": target, "digest": b"a" * 32}
    try:
        with engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO users (id, username, email, password_hash)
                VALUES (:id, 'recovery-fixture', 'recovery@example.test', 'unused')
            """), {"id": target})
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(insert_code, data)
            connection.execute(text("INSERT INTO platform_roles VALUES (:id, 'SYSTEM_ADMIN')"), {"id": target})
            connection.execute(insert_code, data)
            for invalid in (data, {**data, "digest": b"short"}, {**data, "id": uuid4()}):
                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(insert_code, invalid)
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(text("""
                    UPDATE platform_admin_recovery_codes SET consumed_at = created_at - interval '1 second'
                """))
        # A failed downgrade leaves both schema version and stored evidence intact.
        with pytest.raises(DBAPIError, match="administrator recovery code data"):
            command.downgrade(alembic, "0033_admin_security_cases")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT count(*) FROM platform_admin_recovery_codes")) == 1
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0035_admin_recovery_state"
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            for statement in (
                "SELECT * FROM platform_admin_recovery_codes",
                "INSERT INTO platform_admin_recovery_codes (user_id, code_hash) VALUES (:id, :digest)",
                "UPDATE platform_admin_recovery_codes SET consumed_at = now()",
                "DELETE FROM platform_admin_recovery_codes",
                "TRUNCATE platform_admin_recovery_codes",
                "SELECT * FROM platform_admin_recovery_state",
                "INSERT INTO platform_admin_recovery_state (user_id) VALUES (:id)",
                "UPDATE platform_admin_recovery_state SET failed_attempts = 0",
                "DELETE FROM platform_admin_recovery_state",
                "TRUNCATE platform_admin_recovery_state",
            ):
                with pytest.raises(DBAPIError) as denied, connection.begin_nested():
                    connection.execute(text(statement), data)
                assert denied.value.orig.sqlstate == "42501"
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM platform_roles WHERE user_id = :id"), {"id": target})
            connection.execute(text("INSERT INTO platform_roles VALUES (:id, 'SYSTEM_ADMIN')"), {"id": target})
            assert connection.scalar(text("SELECT count(*) FROM platform_admin_recovery_codes")) == 0
        command.downgrade(alembic, "0033_admin_security_cases")
        command.upgrade(alembic, "head")
        command.upgrade(alembic, "head")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM platform_admin_recovery_codes")) == 0
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": target})
        command.downgrade(alembic, "base")
        engine.dispose()


@pytest.mark.skipif(not TEST_DATABASE_URL, reason="Disposable PostgreSQL database required")
def test_postgresql_security_case_lifecycle_and_audit(monkeypatch):
    url = make_url(TEST_DATABASE_URL)
    assert url.get_backend_name() == "postgresql" and (url.database or "").endswith("_test")
    monkeypatch.setenv("BOOKPILE_SERVER_DATABASE_URL", TEST_DATABASE_URL)
    engine = create_engine(url)
    alembic = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    try:
        command.upgrade(alembic, "head")
        with Session(engine) as session, session.begin():
            now = session.scalar(text("SELECT clock_timestamp()"))
            operator = User(username="d6_operator", email="d6-operator@example.test",
                            password_hash="unused", state="active", email_verified_at=now)
            session.add(operator)
            session.flush()
            operator_id = operator.id
            session.execute(text("INSERT INTO platform_roles (user_id, role) VALUES (:id, 'SYSTEM_ADMIN')"),
                            {"id": operator_id})
        case_id = uuid4()
        call = text("SELECT platform_actions.change_security_case(:operator, :id, :deadline, :start, :end)")
        data = {"operator": operator_id, "id": case_id, "deadline": now + timedelta(minutes=5),
                "start": now - timedelta(minutes=3), "end": now - timedelta(minutes=1)}
        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            assert connection.scalar(call, {**data, "operator": uuid4()}) == "unavailable"
            assert connection.scalar(call, data) == "saved"
            assert connection.scalar(text("SELECT closed_at FROM admin_security_cases WHERE id = :id"), data) is None
        with engine.begin() as connection:
            connection.execute(text("""
                ALTER TABLE admin_audit.entries ADD CONSTRAINT test_deny_security_case_close
                    CHECK (action <> 'security_case.close') NOT VALID
            """))
        with pytest.raises(DBAPIError), engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            connection.scalar(call, {**data, "start": None, "end": None})
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT closed_at FROM admin_security_cases WHERE id = :id"), data) is None
            connection.execute(text("ALTER TABLE admin_audit.entries DROP CONSTRAINT test_deny_security_case_close"))
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            assert connection.scalar(call, {**data, "start": None, "end": None}) == "saved"
        with engine.connect() as connection:
            assert connection.execute(text("""
                SELECT action, result FROM admin_audit.entries WHERE correlation_id = :reference ORDER BY sequence_id
            """), {"reference": f"INC-{str(case_id).upper()}"}).all() == [
                ("security_case.open", "succeeded"), ("security_case.close", "succeeded"),
            ]
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM platform_roles"))
            connection.execute(text("TRUNCATE admin_audit.entries"))
            connection.execute(text(
                "UPDATE admin_audit.chain_state SET last_sequence_id = 0, last_hash = repeat('0', 64)"
            ))
        command.downgrade(alembic, "base")
        engine.dispose()


def _request_general_api_limit_from_process(
    database_url: str,
    ready_queue,
    start_event,
    result_queue,
) -> None:
    """Exercise one independent API-worker middleware stack."""
    engine = create_engine(database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    settings = Settings(
        environment="test",
        database_url=database_url,
        deployment_revision="git-postgres-multiprocess",
        rate_limit_key_secret="integration-secret",
        general_api_limit_mode="enforce",
    ).model_copy(update={"general_api_attempts_per_ip_per_minute": 1})
    app = FastAPI()
    app.add_middleware(
        GeneralApiRateLimitMiddleware,
        settings=settings,
        session_factory=factory,
    )
    try:
        with TestClient(app, client=("198.51.100.24", 12345)) as client:
            ready_queue.put(os.getpid())
            if not start_event.wait(timeout=30):
                raise RuntimeError("Multiprocess limit gate did not start")
            response = client.get("/api/v1/not-a-route")
            result_queue.put(
                (
                    os.getpid(),
                    response.status_code,
                    response.json(),
                    response.headers.get("retry-after"),
                )
            )
    finally:
        engine.dispose()


@pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="BOOKPILE_SERVER_TEST_DATABASE_URL is not configured",
)
def test_postgresql_host_platform_enrolment_is_atomic_and_audited(monkeypatch, email_sender, caplog, tmp_path) -> None:
    assert TEST_DATABASE_URL is not None
    url = make_url(TEST_DATABASE_URL)
    assert url.get_backend_name() == "postgresql"
    assert (url.database or "").endswith("_test")
    alembic = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    alembic.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    engine = create_engine(url)
    command.upgrade(alembic, "head")
    target = uuid4()
    operator_email = "operator@example.com"
    enrol = platform_enrolment.EnrolmentRequest(
        "enrol", target, "operator-01", "bootstrap", uuid4()
    )
    revoke = platform_enrolment.EnrolmentRequest(
        "revoke", target, "operator-01", "access-retirement", uuid4()
    )
    apply = platform_enrolment.record_enrolment
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (id, username, email, password_hash, state, email_verified_at) "
                    "VALUES (:id, 'synthetic_owner', 'owner@example.test', 'unused', 'active', now())"
                ),
                {"id": target},
            )
            connection.execute(
                text("INSERT INTO libraries (id, name, slug) VALUES (:id, 'A1', 'a1-host')"),
                {"id": target},
            )
            connection.execute(
                text(
                    "INSERT INTO library_memberships (id, library_id, user_id, role) "
                    "VALUES (:id, :id, :id, 'OWNER')"
                ),
                {"id": target},
            )
        assert platform_enrolment.target_is_eligible(engine, enrol, operator_email)
        assert not platform_enrolment.target_is_eligible(engine, enrol, "owner@example.test")
        assert not apply(engine, enrol, operator_email, confirmed=False)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM platform_roles")) == 0

        # Serialize overlapping requests against the same account.
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [
                pool.submit(
                    apply, engine,
                    platform_enrolment.EnrolmentRequest(
                        "enrol", target, "operator-01", "bootstrap", uuid4()
                    ),
                    operator_email, confirmed=True,
                )
                for _ in range(2)
            ]
            assert sorted(attempt.result(timeout=10) for attempt in attempts) == [False, True]
        assert verify(engine)["rows_verified"] == 3

        original_append = platform_enrolment.append_in_transaction

        def fail_after_appending(connection, entry):
            original_append(connection, entry)
            connection.execute(text("SELECT 1/0"))

        with monkeypatch.context() as failure:
            failure.setattr(platform_enrolment, "append_in_transaction", fail_after_appending)
            with pytest.raises(DBAPIError):
                apply(engine, revoke, operator_email, confirmed=True)
        assert verify(engine)["rows_verified"] == 3
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT user_id FROM platform_roles")) == target

        prepare = platform_enrolment.EnrolmentRequest(
            "prepare-passkey", target, "operator-01", "bootstrap", uuid4()
        )
        with monkeypatch.context() as failure:
            failure.setattr(platform_enrolment, "append_in_transaction", fail_after_appending)
            with pytest.raises(DBAPIError):
                platform_enrolment.prepare_first_passkey(engine, prepare, operator_email, CODE, lambda: True)
        with Session(engine) as session:
            assert session.get(PlatformAdminAccess, target) is None
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(
                platform_enrolment.prepare_first_passkey, engine,
                platform_enrolment.EnrolmentRequest(
                    prepare.action, target, prepare.operator, prepare.reason, uuid4(),
                ), operator_email, CODE, lambda: True,
            ) for _ in range(2)]
            assert sorted(attempt.result(timeout=10) for attempt in attempts) == [False, True]
        assert verify(engine)["rows_verified"] == 5

        now = datetime.now(UTC)
        with Session(engine) as session, session.begin():
            access = session.get(PlatformAdminAccess, target)
            assert access.bootstrap_hash == hash_session_secret(CODE)
            assert now < access.bootstrap_expires_at <= now + timedelta(minutes=10)
            session.add(UserSession(
                user_id=target, token_hash=hash_session_secret("test-normal-session"),
                csrf_token_hash=hash_session_secret(CSRF), last_seen_at=now,
                expires_at=now + timedelta(days=1), absolute_expires_at=now + timedelta(days=1),
            ))
            session.add(AccountStorageEntitlement(user_id=target))
            session.add(SecurityEvent(user_id=target, event_type="login_succeeded", occurred_at=now))
        with engine.begin() as connection:
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            for statement in (
                "INSERT INTO platform_admin_access SELECT * FROM platform_admin_access",
                "UPDATE platform_admin_access SET bootstrap_hash = 'forbidden'",
                "DELETE FROM platform_admin_access",
            ):
                with pytest.raises(DBAPIError) as rejection, connection.begin_nested():
                    connection.execute(text(statement))
                assert rejection.value.orig.sqlstate == "42501"
        with pytest.raises(DBAPIError, match="administrator access data"):
            command.downgrade(alembic, "0026_platform_roles")

        runtime = create_engine(url, connect_args={"options": "-c role=bookpile_runtime"})

        def runtime_session():
            with Session(runtime, expire_on_commit=False) as session:
                yield session

        try:
            with monkeypatch.context() as app_settings:
                app_settings.setenv("BOOKPILE_SERVER_PUBLIC_BASE_URL", ORIGIN)
                app_settings.setenv("BOOKPILE_SERVER_ADMIN_WEBAUTHN_ENABLED", "true")
                app_settings.setenv("BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL", operator_email)
                app_settings.setenv("BOOKPILE_SERVER_ACCOUNT_REVIEW_EMAIL", "reviews@example.com")
                get_settings.cache_clear()
                app_settings.setattr(admin_access, "REPORT_DIRECTORY", tmp_path)
                app = create_app()
                app.dependency_overrides[get_session] = runtime_session
                app.dependency_overrides[api_dependencies.get_private_object_storage] = (
                    lambda: FilesystemCoverStorage(tmp_path / "objects")
                )
                app.dependency_overrides[api_dependencies.get_email_sender] = lambda: email_sender
                operator_sender = type(email_sender)()
                app.dependency_overrides[get_confirmation_sender] = lambda: operator_sender
                headers = {"Origin": ORIGIN, "X-CSRF-Token": CSRF}
                cookies = {get_settings().session_cookie_name: "test-normal-session"}
                key = Authenticator()
                with TestClient(app, base_url=ORIGIN, headers=headers, cookies=cookies) as browser:
                    registration = key.proof(options(browser))
                    assert browser.post(f"{PREFIX}/verify", json={**registration, "confirmation": CODE}).status_code == 200
                    assertion = key.proof(options(browser))
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        attempts = [pool.submit(browser.post, f"{PREFIX}/verify", json=assertion) for _ in range(2)]
                        assert sorted(attempt.result(timeout=10).status_code for attempt in attempts) == [200, 403]

                    headers = {"X-Admin-CSRF-Token": browser.cookies[ADMIN_CSRF_COOKIE]}
                    health = browser.post(f"{PREFIX}/health", headers=headers)
                    assert health.status_code == 200 and health.headers["Cache-Control"] == "no-store"
                    assert health.json()["service"]["database"] == "ready"
                    assert health.json()["service"]["private_objects"] == "ready"
                    assert health.json()["d5"] == {"state": "missing", "checked_at": None}
                    directory = "/api/v1/admin/accounts"
                    listing = browser.post(f"{directory}/list", headers=headers, json={})
                    assert listing.status_code == 200
                    summary = {
                        "account_id": str(target), "username": "synthetic_owner", "state": "active",
                        "is_system_admin": True,
                    }
                    assert listing.json() == {"accounts": [summary], "next_offset": None}
                    detail = browser.post(f"{directory}/detail", headers=headers, json={"account_id": str(target)})
                    assert detail.status_code == 200
                    body = detail.json()
                    assert datetime.fromisoformat(body.pop("last_successful_login_at")) == now
                    assert body == {**summary, "storage_used_bytes": 0, "storage_limit_bytes": 100_000_000,
                                    "state_confirmation_available": True, "suspension_review_available": True}
                    capacity = browser.post(f"{directory}/storage-capacity", headers=headers)
                    assert capacity.status_code == 200 and capacity.headers["Cache-Control"] == "no-store"
                    assert capacity.json() == {
                        "allocated_quota_bytes": 100_000_000, "used_bytes": 0, "remaining_quota_bytes": 100_000_000,
                    }

                    invitation_path = "/api/v1/admin/account-invitations"
                    create_path = f"{invitation_path}/create"
                    with engine.begin() as connection:
                        connection.execute(text("""
                            ALTER TABLE admin_audit.entries ADD CONSTRAINT test_denied_invitation_creation_audit
                            CHECK (action <> 'account_invitation.create') NOT VALID
                        """))
                    try:
                        failure = browser.post(create_path, headers=headers)
                        assert failure.status_code == 503
                        if failure.json() != {"detail": "Account invitation creation is unavailable"}:
                            pytest.fail("Creation failure contains unexpected details", pytrace=False)
                        with engine.connect() as connection:
                            assert connection.scalar(text("SELECT count(*) FROM account_invitations")) == 0
                            assert connection.scalar(text("""
                                SELECT count(*) FROM admin_audit.entries WHERE action = 'account_invitation.create'
                            """)) == 0
                    finally:
                        with engine.begin() as connection:
                            connection.execute(text("""
                                ALTER TABLE admin_audit.entries DROP CONSTRAINT test_denied_invitation_creation_audit
                            """))

                    # Creation works immediately after admin sign-in, before step-up.
                    def create_invitation():
                        response = browser.post(create_path, headers=headers)
                        assert response.status_code == 201
                        assert response.headers["Cache-Control"] == "no-store"
                        invitation = response.json()
                        assert set(invitation) == {"invitation_id", "raw_token", "expires_at"}
                        invitation_id = UUID(invitation["invitation_id"])
                        token_hash = hash_invitation_token(invitation["raw_token"])
                        with Session(engine) as session:
                            row = session.get(AccountInvitation, invitation_id)
                            assert row.created_by_user_id == target
                            if row.token_hash != token_hash:
                                pytest.fail("Stored invitation digest mismatch", pytrace=False)
                            assert row.expires_at == datetime.fromisoformat(invitation["expires_at"])
                            assert row.expires_at - row.created_at == timedelta(days=7)
                            audit = session.execute(text("""
                                SELECT operator_id, action, target_id, reason, correlation_id, result
                                FROM admin_audit.entries WHERE target_id = :target
                            """), {"target": str(invitation_id)}).one()
                            assert audit[:4] == (str(target), "account_invitation.create", str(invitation_id),
                                                 "console-creation")
                            assert audit.result == "succeeded"
                            assert all(secret not in dumps(list(audit))
                                       for secret in (invitation["raw_token"], token_hash))
                        return invitation_id, invitation["raw_token"]

                    _, usable_token = create_invitation()
                    expired_id, expired_token = create_invitation()
                    invitation_id, revoked_token = create_invitation()
                    with engine.begin() as connection:
                        connection.execute(text("""
                            UPDATE account_invitations SET expires_at = now() - interval '1 second' WHERE id = :id
                        """), {"id": expired_id})

                    revoke_path = f"{invitation_path}/revoke"
                    payload = {"invitation_id": str(invitation_id)}
                    assert browser.post(revoke_path, headers=headers, json=payload).status_code == 403
                    proof = step_up_proof(browser, headers, key)
                    start = Barrier(2)

                    def verify_step_up():
                        start.wait(timeout=5)
                        return browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof)

                    with ThreadPoolExecutor(max_workers=2) as pool:
                        attempts = [pool.submit(verify_step_up) for _ in range(2)]
                        accepted, rejected = sorted((attempt.result(timeout=10) for attempt in attempts),
                                                    key=lambda response: response.status_code)
                    assert accepted.status_code == 200
                    assert rejected.status_code == 403
                    assert rejected.json()["detail"] == "WebAuthn challenge is unavailable"
                    with Session(engine) as session:
                        access = session.get(PlatformAdminAccess, target)
                        assert access.step_up_challenge is access.step_up_challenge_expires_at is None
                        assert access.step_up_verified_at is not None
                        assert access.sign_count == key.counter - 1

                    with engine.begin() as connection:
                        connection.execute(text("""
                            ALTER TABLE admin_audit.entries ADD CONSTRAINT test_denied_invitation_audit
                            CHECK (action <> 'account_invitation.revoke') NOT VALID
                        """))
                    try:
                        assert browser.post(revoke_path, headers=headers, json=payload).status_code == 503
                        with Session(engine) as session:
                            assert session.get(AccountInvitation, invitation_id).revoked_at is None
                    finally:
                        with engine.begin() as connection:
                            connection.execute(text("""
                                ALTER TABLE admin_audit.entries DROP CONSTRAINT test_denied_invitation_audit
                            """))
                    assert browser.post(revoke_path, headers=headers, json={"invitation_id": str(uuid4())}).status_code == 404
                    assert browser.post(revoke_path, headers=headers, json=payload).status_code == 204
                    assert browser.post(revoke_path, headers=headers, json=payload).status_code == 204
                    with Session(engine) as session:
                        assert session.get(AccountInvitation, invitation_id).revoked_at is not None
                        assert session.execute(text("""
                            SELECT operator_id, target_id, result FROM admin_audit.entries
                            WHERE action = 'account_invitation.revoke'
                        """)).one() == (str(target), str(invitation_id), "succeeded")
                    with engine.begin() as connection:
                        connection.execute(text("""
                            UPDATE platform_admin_access SET step_up_verified_at = now() - interval '5 minutes'
                            WHERE user_id = :user_id
                        """), {"user_id": target})
                    assert browser.post(revoke_path, headers=headers, json=payload).status_code == 403

                    with TestClient(app, base_url=ORIGIN) as invitee:
                        def register(token, username):
                            return invitee.post("/api/v1/auth/register", json=registration_payload(
                                token, email=f"{username}@example.com", username=username,
                            ))

                        registered = register(usable_token, "synthetic_invitee")
                        assert registered.status_code == 201
                        assert registered.json()["state"] == "pending_verification"
                        assert registered.json()["verification_email_sent"] is True
                        assert len(email_sender.emails) == 1
                        for token, username in ((usable_token, "synthetic_reuse"),
                                                (expired_token, "synthetic_expired"),
                                                (revoked_token, "synthetic_revoked")):
                            rejected = register(token, username)
                            assert rejected.status_code == 400
                            if rejected.json() != {"detail": "Account invitation is invalid or expired"}:
                                pytest.fail("Registration failure contains unexpected details", pytrace=False)
                        assert len(email_sender.emails) == 1
                    logs_are_private = all(
                        token not in caplog.text and hash_invitation_token(token) not in caplog.text
                        for token in (usable_token, expired_token, revoked_token)
                    )
                    caplog.clear()
                    assert logs_are_private

                    _exercise_account_actions(app, engine, browser, headers, key, target, operator_sender, caplog)

                    command.downgrade(alembic, "0027_platform_admin_access")
                    command.upgrade(alembic, "head")
                    with Session(engine) as session:
                        access = session.get(PlatformAdminAccess, target)
                        assert access.credential_id == key.credential_id
                        assert access.sign_count == key.counter - 1
                        assert access.step_up_session_hash is access.step_up_verified_at is None
                    assert browser.post(f"{PREFIX}/session", headers=headers).status_code == 200
        finally:
            get_settings.cache_clear()
            runtime.dispose()

        with engine.begin() as connection:
            connection.execute(text("UPDATE users SET state = 'suspended' WHERE id = :id"), {"id": target})
        assert not platform_enrolment.target_is_eligible(engine, enrol, operator_email)
        assert platform_enrolment.target_is_eligible(engine, revoke, operator_email)
        assert apply(engine, revoke, operator_email, confirmed=True)
        assert verify(engine)["rows_verified"] == 13
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM platform_roles")) == 0
            assert connection.scalar(text("SELECT count(*) FROM platform_admin_access")) == 0
            assert connection.scalar(text("SELECT role FROM library_memberships")) == "OWNER"
            records = connection.execute(
                text(
                    "SELECT operator_id, action, target_id, reason, correlation_id, result "
                    "FROM admin_audit.entries ORDER BY sequence_id"
                )
            ).all()
        assert records[0] == (
            "operator-01", "platform_admin.enrol", str(target), "bootstrap",
            str(enrol.correlation_id), "failed",
        )
        assert records[-1] == (
            "operator-01", "platform_admin.revoke", str(target), "access-retirement",
            str(revoke.correlation_id), "succeeded",
        )
        assert {record.result for record in records[1:3]} == {"failed", "succeeded"}
    finally:
        # This integration gate owns a fresh disposable database.
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM platform_roles WHERE user_id = :id"), {"id": target})
            connection.execute(text("TRUNCATE admin_audit.entries"))
            connection.execute(text(
                "UPDATE admin_audit.chain_state SET last_sequence_id = 0, last_hash = repeat('0', 64)"
            ))
        command.downgrade(alembic, "base")
        engine.dispose()


def _exercise_account_actions(app, engine, browser, headers, key, operator_id, operator_sender, caplog):
    def notification_queue(session: api_dependencies.SessionDependency):
        return TransactionalOutboxEmailSender(session, get_settings())

    app.dependency_overrides[api_dependencies.get_email_sender] = notification_queue
    password = "synthetic account password for integration"
    with Session(engine) as session, session.begin():
        account = User(username="synthetic_state_target", email="state-target@example.com", state="active",
                       email_verified_at=datetime.now(UTC), password_hash=hash_password(password))
        session.add(account)
        session.flush()
        account_id = account.id
    path = "/api/v1/admin/accounts"
    suspend = {"account_id": str(account_id), "action": "suspend", "reason": "account-security"}
    reactivate = {**suspend, "action": "reactivate", "reason": "review-complete"}
    revoke = {**suspend, "action": "revoke_sessions"}

    def apply(payload, expected_error=None):
        response = browser.post(f"{path}/apply-action", headers=headers, json=payload)
        if expected_error is not None:
            assert response.json()["detail"]["code"] == expected_error
        return response.status_code

    def reverify():
        proof = step_up_proof(browser, headers, key)
        assert browser.post(f"{PREFIX}/step-up/verify", headers=headers, json=proof).status_code == 200

    def request_code(payload):
        response = browser.post(f"{path}/request-state-confirmation", headers=headers, json=payload)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert f"[{response.json()['reference']}]" in operator_sender.emails[-1].subject
        return operator_sender.emails[-1].text.split("Single-use code (valid for ten minutes): ")[1].splitlines()[0]

    with TestClient(app, base_url=ORIGIN) as ordinary:
        login = {"identifier": "synthetic_state_target", "password": password}
        assert ordinary.post("/api/v1/auth/login", json=login).status_code == 200

        assert apply(revoke) == 403  # Earlier step-up expired.
        reverify()

        expired_code = request_code(suspend)
        assert apply({**suspend, "reason": "support-request", "confirmation": expired_code},
                     "confirmation_required") == 409
        with engine.begin() as connection:
            connection.execute(text("UPDATE platform_account_confirmations SET expires_at = now()"))
        assert apply({**suspend, "confirmation": expired_code}, "confirmation_expired") == 409

        suspend_code = request_code(suspend)
        with engine.begin() as connection:
            connection.execute(text("""ALTER TABLE admin_audit.entries ADD CONSTRAINT test_deny_account_action
                    CHECK (action <> 'account.suspend') NOT VALID"""))
        try:
            assert apply({**suspend, "confirmation": suspend_code}) == 503
            assert ordinary.get("/api/v1/auth/me").status_code == 200
            with Session(engine) as session:
                assert session.scalar(select(EmailOutboxMessage)) is None
        finally:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE admin_audit.entries DROP CONSTRAINT test_deny_account_action"))

        assert apply({**suspend, "confirmation": suspend_code}) == 204
        with Session(engine) as session:
            message = session.scalar(select(EmailOutboxMessage))
            assert message is not None and message.purpose == "ACCOUNT_SUSPENSION_NOTICE"
            cipher = EmailPayloadCipher(get_settings().email_outbox_encryption_secret.get_secret_value())
            notification = cipher.decrypt(message)
            assert notification.reply_to == "reviews@example.com"
            assert "Account security" in notification.text
        assert ordinary.get("/api/v1/auth/me").status_code == 401
        assert ordinary.post("/api/v1/auth/login", json=login).status_code == 401
        assert apply({**suspend, "confirmation": suspend_code}) == 403
        reverify()
        assert apply({**suspend, "confirmation": suspend_code}) == 409

        reactivate_code = request_code(reactivate)
        assert apply({**reactivate, "confirmation": reactivate_code}) == 204
        with Session(engine) as session:
            applied = session.scalar(select(EmailOutboxMessage).where(
                EmailOutboxMessage.purpose == "ACCOUNT_REACTIVATION_NOTICE",
            ))
            assert applied is not None
            notification = cipher.decrypt(applied)
            assert notification.reply_to == "reviews@example.com"
            assert "Your account is active again" in notification.text
            assert f"{ORIGIN}/login" in notification.text
        assert ordinary.get("/api/v1/auth/me").status_code == 401
        assert ordinary.post("/api/v1/auth/login", json=login).status_code == 200

        reverify()
        # A rotation that already authenticated before the admin action must
        # still recheck the session after taking the account lock.
        with Session(engine) as stale_session:
            auth = AuthService(AuthRepository(stale_session))
            stale = auth.authenticate(ordinary.cookies.get(get_settings().session_cookie_name))
            assert apply(revoke) == 204
            with pytest.raises(InvalidSessionError):
                auth.rotate(stale, user_agent=None, ip_address=None)
        assert ordinary.get("/api/v1/auth/me").status_code == 401
        reverify()
        assert apply({**revoke, "account_id": str(operator_id)}, "account_action_unavailable") == 409

    with engine.connect() as connection:
        actions = connection.execute(text("""
            SELECT action, reason, operator_id, result FROM admin_audit.entries
            WHERE target_id = :target ORDER BY sequence_id
        """), {"target": str(account_id)}).all()
        assert actions == [
            ("account.suspend", "account-security", str(operator_id), "succeeded"),
            ("account.reactivate", "review-complete", str(operator_id), "succeeded"),
            ("account.revoke_sessions", "account-security", str(operator_id), "succeeded"),
        ]
        assert connection.scalar(text("SELECT count(*) FROM platform_account_confirmations")) == 0
    logs_are_private = all(code not in caplog.text for code in (expired_code, suspend_code, reactivate_code))
    caplog.clear()
    assert logs_are_private


def _request_mutation_limit_from_process(
    database_url: str,
    raw_session_token: str,
    library_id: str,
    user_mode: str,
    library_mode: str,
    ready_queue,
    start_event,
    result_queue,
) -> None:
    """Exercise one independent mutation-dependency worker stack."""
    engine = create_engine(database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    settings = Settings(
        environment="test",
        database_url=database_url,
        deployment_revision="git-mutation-multiprocess",
        rate_limit_key_secret="integration-secret",
        mutation_user_limit_mode=user_mode,
        mutation_library_limit_mode=library_mode,
    ).model_copy(
        update={
            "mutation_attempts_per_user_per_15_minutes": 1,
            "mutation_attempts_per_library_per_15_minutes": 1,
        }
    )
    api_dependencies.get_settings = lambda: settings
    app = FastAPI()

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session

    @app.put(
        "/api/v1/libraries/{library_id}/mutation-probe",
        name=(
            "select_reading_perspective"
            if library_mode != "off"
            else "update_preferred_locale"
        ),
        dependencies=[Depends(api_dependencies.apply_mutation_limits)],
    )
    def mutation_probe(library_id: str) -> dict[str, str]:
        return {"status": "accepted", "library_id": library_id}

    try:
        with TestClient(app, client=("198.51.100.24", 12345)) as client:
            client.cookies.set(settings.session_cookie_name, raw_session_token)
            ready_queue.put(os.getpid())
            if not start_event.wait(timeout=30):
                raise RuntimeError("Multiprocess mutation gate did not start")
            response = client.put(f"/api/v1/libraries/{library_id}/mutation-probe")
            result_queue.put(
                (
                    os.getpid(),
                    response.status_code,
                    response.json(),
                    response.headers.get("retry-after"),
                )
            )
    finally:
        engine.dispose()


@pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="BOOKPILE_SERVER_TEST_DATABASE_URL is not configured",
)
def test_postgresql_migration_and_tenant_scope(tmp_path: Path) -> None:
    assert TEST_DATABASE_URL is not None
    url = make_url(TEST_DATABASE_URL)
    assert url.get_backend_name() == "postgresql"
    assert (url.database or "").endswith("_test"), (
        "PostgreSQL integration tests require a disposable database ending "
        "in '_test'"
    )

    server_directory = Path(__file__).resolve().parents[1]
    alembic = Config(server_directory / "alembic.ini")
    alembic.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    engine = create_engine(TEST_DATABASE_URL)

    try:
        # Create Phase 1 catalogue rows before 0007 so the migration must
        # preserve real pre-existing IDs, titles, and legacy Author text.
        command.upgrade(alembic, "0006_library_memberships")
        first_library_id = uuid4()
        second_library_id = uuid4()
        first_book_id = uuid4()
        second_book_id = uuid4()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO libraries (id, name, slug) "
                    "VALUES (:id, :name, :slug)"
                ),
                [
                    {
                        "id": first_library_id,
                        "name": "First",
                        "slug": "postgres-first",
                    },
                    {
                        "id": second_library_id,
                        "name": "Second",
                        "slug": "postgres-second",
                    },
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO books (id, library_id, title, author) "
                    "VALUES (:id, :library_id, :title, :author)"
                ),
                [
                    {
                        "id": first_book_id,
                        "library_id": first_library_id,
                        "title": "One",
                        "author": "Author A",
                    },
                    {
                        "id": second_book_id,
                        "library_id": second_library_id,
                        "title": "Two",
                        "author": "Author B",
                    },
                ],
            )

        # Phase 5E must never silently discard an unexpected legacy shared
        # Goodreads value. Prove the guard aborts, then clear the synthetic
        # value and finish the migration.
        command.upgrade(alembic, "0012_personal_readings")
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE books SET goodreads_url = :url WHERE id = :id"),
                {
                    "id": first_book_id,
                    "url": "https://www.goodreads.com/review/show/legacy",
                },
            )
        with pytest.raises(RuntimeError, match="require manual migration"):
            command.upgrade(alembic, "head")
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE books SET goodreads_url = NULL WHERE id = :id"),
                {"id": first_book_id},
            )
            connection.execute(
                text(
                    "DO $backup$ BEGIN "
                    "IF NOT EXISTS ("
                    "SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup'"
                    ") THEN "
                    "CREATE ROLE bookpile_backup NOLOGIN NOSUPERUSER "
                    "NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; "
                    "END IF; END $backup$"
                )
            )
        platform_user_id = uuid4()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (id, username, email, password_hash) "
                    "VALUES (:id, 'system_admin', 'system_admin@example.test', 'unused')"
                ),
                {"id": platform_user_id},
            )
        command.upgrade(alembic, "head")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT count(*) FROM platform_roles")) == 0
            assignment = text(
                "INSERT INTO platform_roles (user_id, role) VALUES (:id, :role)"
            )
            connection.execute(assignment, {"id": platform_user_id, "role": "SYSTEM_ADMIN"})
            for user_id, role, sqlstate in (
                (platform_user_id, "OWNER", "23514"),
                (uuid4(), "SYSTEM_ADMIN", "23503"),
                (platform_user_id, "SYSTEM_ADMIN", "23505"),
            ):
                with pytest.raises(DBAPIError) as rejection, connection.begin_nested():
                    connection.execute(assignment, {"id": user_id, "role": role})
                assert rejection.value.orig.sqlstate == sqlstate

            assert connection.scalar(
                text("SELECT has_table_privilege('bookpile_backup', 'platform_roles', 'SELECT')")
            )
            connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            assert connection.scalar(text("SELECT user_id FROM platform_roles")) == platform_user_id
            for statement in (
                "INSERT INTO platform_roles SELECT * FROM platform_roles",
                "UPDATE platform_roles SET role = 'SYSTEM_ADMIN'",
                "DELETE FROM platform_roles",
                "TRUNCATE platform_roles",
            ):
                with pytest.raises(DBAPIError) as rejection, connection.begin_nested():
                    connection.execute(text(statement))
                assert rejection.value.orig.sqlstate == "42501"

        with pytest.raises(DBAPIError, match="existing platform role assignments"):
            command.downgrade(alembic, "0025_immutable_admin_audit")

        with engine.connect() as connection:
            assert connection.scalar(
                text(
                    "SELECT pg_has_role("
                    "'bookpile_backup', 'bookpile_admin_audit_backup', 'MEMBER'"
                    ")"
                )
            )
            assert connection.scalar(
                text(
                    "SELECT has_schema_privilege("
                    "'bookpile_backup', 'admin_audit', 'USAGE')"
                )
            )
            assert connection.scalar(
                text(
                    "SELECT has_table_privilege("
                    "'bookpile_backup', 'admin_audit.entries', 'SELECT')"
                )
            )
        assert "goodreads_url" not in {
            column["name"] for column in inspect(engine).get_columns("books")
        }
        assert {
            "libraries",
            "books",
            "users",
            "user_sessions",
            "security_events",
            "account_invitations",
            "account_action_tokens",
            "email_outbox_messages",
            "rate_limit_buckets",
            "operation_leases",
            "library_memberships",
            "library_invitations",
            "library_audit_events",
            "contributor_roles",
            "book_contributors",
            "bookcases",
            "shelves",
            "containers",
            "visual_bookcase_layouts",
            "visual_shelf_layouts",
            "visual_container_layouts",
            "visual_outside_areas",
            "reading_sessions",
            "personal_book_records",
            "loans",
            "user_profiles",
            "user_profile_field_visibilities",
            "user_profile_images",
            "account_storage_entitlements",
            "library_storage_usages",
            "library_storage_allocations",
            "library_deletion_tombstones",
        } <= set(inspect(engine).get_table_names())
        email_outbox_columns = {
            column["name"]
            for column in inspect(engine).get_columns("email_outbox_messages")
        }
        assert {"smtp_response_code", "provider_queue_id"} <= email_outbox_columns
        user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
        assert "preferred_locale" in user_columns

        # A3's writer can append through one function but cannot read, rewrite,
        # delete or truncate the immutable ledger. Concurrent writes must form
        # one contiguous chain, and privileged tampering must be detectable.
        def append_admin_audit(index: int) -> int:
            with engine.begin() as audit_connection:
                audit_connection.execute(
                    text("SET LOCAL ROLE bookpile_admin_audit_writer")
                )
                return int(
                    audit_connection.scalar(
                        text(
                            "SELECT sequence_id FROM admin_audit.append_entry("
                            ":operator, :action, :target, :reason, :correlation, "
                            ":result)"
                        ),
                        {
                            "operator": "postgres-test",
                            "action": "host_evidence.list",
                            "target": f"event-{index}",
                            "reason": "Exercise the immutable administration ledger.",
                            "correlation": "INC-POSTGRES-A3",
                            "result": "succeeded",
                        },
                    )
                )

        with ThreadPoolExecutor(max_workers=8) as executor:
            audit_sequences = sorted(executor.map(append_admin_audit, range(16)))
        assert audit_sequences == list(range(1, 17))

        with engine.connect() as audit_connection:
            transaction = audit_connection.begin()
            audit_connection.execute(
                text("SET LOCAL ROLE bookpile_admin_audit_writer")
            )
            rolled_back_sequence = audit_connection.scalar(
                text(
                    "SELECT sequence_id FROM admin_audit.append_entry("
                    "'postgres-test', 'host_evidence.list', 'rolled-back', "
                    "'Exercise a transaction rollback without a chain gap.', "
                    "'INC-POSTGRES-A3', 'failed')"
                )
            )
            assert rolled_back_sequence == 17
            transaction.rollback()
        assert append_admin_audit(17) == 17

        for statement in (
            "SELECT * FROM admin_audit.entries",
            "UPDATE admin_audit.entries SET reason = 'tampered'",
            "DELETE FROM admin_audit.entries",
            "TRUNCATE admin_audit.entries",
        ):
            with engine.connect() as audit_connection:
                transaction = audit_connection.begin()
                audit_connection.execute(
                    text("SET LOCAL ROLE bookpile_admin_audit_writer")
                )
                with pytest.raises(DBAPIError):
                    audit_connection.execute(text(statement))
                transaction.rollback()

        with engine.connect() as audit_connection:
            transaction = audit_connection.begin()
            audit_connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            assert audit_connection.scalar(text("SELECT count(*) FROM books")) == 2
            with pytest.raises(DBAPIError):
                audit_connection.execute(text("SELECT * FROM admin_audit.entries"))
            transaction.rollback()
        with engine.connect() as audit_connection:
            transaction = audit_connection.begin()
            audit_connection.execute(text("SET LOCAL ROLE bookpile_runtime"))
            with pytest.raises(DBAPIError):
                audit_connection.execute(
                    text("UPDATE alembic_version SET version_num = 'forged'")
                )
            transaction.rollback()

        with engine.begin() as audit_connection:
            audit_connection.execute(
                text("SET LOCAL ROLE bookpile_admin_audit_verifier")
            )
            verification = audit_connection.execute(
                text(
                    "SELECT rows_verified, last_sequence_id "
                    "FROM admin_audit.verify_chain()"
                )
            ).one()
            assert verification == (17, 17)

        with engine.begin() as audit_connection:
            audit_connection.execute(
                text("SET LOCAL ROLE bookpile_admin_audit_retention")
            )
            retention = audit_connection.execute(
                text(
                    "SELECT rows_deleted, pruned_through_sequence_id "
                    "FROM admin_audit.prune_expired()"
                )
            ).one()
            assert retention == (0, 0)

        with engine.connect() as audit_connection:
            transaction = audit_connection.begin()
            audit_connection.execute(
                text(
                    "UPDATE admin_audit.entries SET reason = "
                    "'Privileged but detectable tampering.' WHERE sequence_id = 8"
                )
            )
            with pytest.raises(DBAPIError, match="row hash failed"):
                audit_connection.execute(
                    text("SELECT * FROM admin_audit.verify_chain()")
                ).all()
            transaction.rollback()

        with engine.begin() as audit_connection:
            verification = audit_connection.execute(
                text(
                    "SELECT rows_verified, last_sequence_id "
                    "FROM admin_audit.verify_chain()"
                )
            ).one()
            assert verification == (17, 17)

        if RESTORE_TEST_DATABASE_URL:
            restore_url = make_url(RESTORE_TEST_DATABASE_URL)
            assert (restore_url.database or "").endswith("_test")
            assert restore_url != url
            dump_path = tmp_path / "a3-recovery.dump"
            with Session(engine) as session, session.begin():
                now = datetime.now(UTC)
                session.add(PlatformAdminAccess(
                    user_id=platform_user_id, bootstrap_hash="a" * 64,
                    bootstrap_expires_at=now + timedelta(minutes=10), credential_id=b"credential",
                    public_key=b"public-key", sign_count=5, challenge=b"challenge",
                    challenge_session_id=uuid4(), challenge_expires_at=now + timedelta(minutes=2),
                    session_hash="b" * 64, csrf_hash="c" * 64, parent_session_id=uuid4(),
                    last_active_at=now, absolute_expires_at=now + timedelta(minutes=30),
                    step_up_session_hash="b" * 64, step_up_challenge=b"reverification-challenge",
                    step_up_challenge_expires_at=now + timedelta(minutes=2), step_up_verified_at=now,
                ))
                session.flush()
                session.add(PlatformAccountConfirmation(
                    operator_id=platform_user_id, target_id=platform_user_id, action="suspend",
                    reason="account-security", session_hash="b" * 64, code_hash="d" * 64,
                    expires_at=now + timedelta(minutes=10),
                ))
                # The snapshot contains one unused and one already consumed digest.
                session.add_all([
                    PlatformAdminRecoveryCode(user_id=platform_user_id, code_hash=b"a" * 32, created_at=now),
                    PlatformAdminRecoveryCode(user_id=platform_user_id, code_hash=b"b" * 32,
                                              created_at=now, consumed_at=now),
                ])
                session.add(PlatformAdminRecoveryState(
                    user_id=platform_user_id, active_issuance=uuid4(), failed_attempts=5,
                    blocked_until=now + timedelta(minutes=15), pending_recovery=uuid4(),
                ))
            with engine.connect() as connection:
                assert connection.scalar(text("""
                    SELECT has_table_privilege('bookpile_backup', 'platform_admin_recovery_codes', 'SELECT')
                """)) is True
                for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                    assert connection.scalar(text("""
                        SELECT has_table_privilege('bookpile_backup', 'platform_admin_recovery_codes', :privilege)
                    """), {"privilege": privilege}) is False
            with engine.connect() as snapshot_connection:
                transaction = snapshot_connection.begin()
                snapshot_connection.execute(
                    text(
                        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                    )
                )
                snapshot = snapshot_connection.scalar(
                    text("SELECT pg_export_snapshot()")
                )
                assert isinstance(snapshot, str)
                PostgresTools(TEST_DATABASE_URL).dump(dump_path, snapshot=snapshot)
                transaction.rollback()

            # Consume after the snapshot: replaying that old snapshot must not
            # restore this record as usable. No recovery command is enabled.
            with engine.begin() as connection:
                connection.execute(text("""
                    UPDATE platform_admin_recovery_codes SET consumed_at = now() WHERE consumed_at IS NULL
                """))
            PostgresTools(RESTORE_TEST_DATABASE_URL).restore(dump_path)
            restore_engine = create_engine(RESTORE_TEST_DATABASE_URL)
            try:
                with restore_engine.connect() as restored:
                    assert restored.scalar(text("SELECT count(*) FROM books")) == 2
                    assert restored.scalar(text("SELECT user_id FROM platform_roles")) == platform_user_id
                    assert restored.scalar(text("SELECT count(*) FROM platform_account_confirmations")) == 0
                    assert restored.scalar(text("SELECT count(*) FROM platform_admin_recovery_codes")) == 0
                    assert restored.scalar(text("SELECT count(*) FROM platform_admin_recovery_state")) == 0
                    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                        assert restored.scalar(text("""
                            SELECT has_table_privilege('bookpile_runtime', 'platform_admin_recovery_codes', :privilege)
                        """), {"privilege": privilege}) is False
                        assert restored.scalar(text("""
                            SELECT has_table_privilege('bookpile_runtime', 'platform_admin_recovery_state', :privilege)
                        """), {"privilege": privilege}) is False
                    assert restored.scalar(text("""
                        SELECT has_function_privilege('bookpile_runtime',
                            'platform_actions.apply_account_action(uuid, uuid, text, text, timestamptz)', 'EXECUTE')
                    """)) is True
                    assert restored.execute(text(
                        "SELECT credential_id, public_key, sign_count, bootstrap_expires_at <= now(), "
                        "challenge, challenge_session_id, challenge_expires_at, session_hash, csrf_hash, "
                        "parent_session_id, last_active_at, absolute_expires_at, step_up_session_hash, "
                        "step_up_challenge, step_up_challenge_expires_at, step_up_verified_at FROM platform_admin_access"
                    )).one() == (b"credential", b"public-key", 5, True, *([None] * 12))
                    assert restored.execute(text(
                        "SELECT has_column_privilege('bookpile_runtime', 'platform_admin_access', "
                        "'session_hash', 'UPDATE'), has_column_privilege('bookpile_runtime', "
                        "'platform_admin_access', 'step_up_verified_at', 'UPDATE'), "
                        "has_column_privilege('bookpile_runtime', "
                        "'platform_admin_access', 'bootstrap_hash', 'UPDATE'), "
                        "has_table_privilege('bookpile_runtime', 'platform_admin_access', 'INSERT')"
                    )).one() == (True, True, False, False)
                    assert restored.execute(text("""
                        SELECT has_function_privilege('bookpile_runtime',
                                   'platform_actions.revoke_account_invitation(uuid, uuid, timestamptz)', 'EXECUTE'),
                               has_function_privilege('bookpile_runtime',
                                   'platform_actions.create_account_invitation(uuid, uuid, text, timestamptz, timestamptz, timestamptz)', 'EXECUTE'),
                               has_schema_privilege('bookpile_runtime', 'admin_audit', 'USAGE'),
                               has_column_privilege('bookpile_admin_audit_owner',
                                   'public.account_invitations', 'token_hash', 'SELECT'),
                               has_column_privilege('bookpile_admin_audit_owner',
                                   'public.account_invitations', 'token_hash', 'INSERT')
                    """)).one() == (True, True, False, False, True)
                    for privilege, expected in (
                        ("SELECT", True), ("INSERT", False), ("UPDATE", False),
                        ("DELETE", False), ("TRUNCATE", False),
                    ):
                        assert restored.scalar(
                            text(
                                "SELECT has_table_privilege("
                                "'bookpile_runtime', 'public.platform_roles', :privilege)"
                            ),
                            {"privilege": privilege},
                        ) is expected
                    assert restored.scalar(
                        text("SELECT count(*) FROM admin_audit.entries")
                    ) == 17
                    assert restored.scalar(
                        text(
                            "SELECT nspowner::regrole::text = "
                            "'bookpile_admin_audit_owner' "
                            "FROM pg_namespace WHERE nspname = 'admin_audit'"
                        )
                    )
                    assert restored.scalar(
                        text(
                            "SELECT pg_has_role("
                            "'bookpile_runtime', 'bookpile_runtime', 'MEMBER')"
                        )
                    )
                    assert restored.scalar(
                        text(
                            "SELECT has_table_privilege("
                            "'bookpile_runtime', 'public.books', "
                            "'SELECT,INSERT,UPDATE,DELETE')"
                        )
                    )
                    assert not restored.scalar(
                        text(
                            "SELECT has_schema_privilege("
                            "'bookpile_runtime', 'admin_audit', 'USAGE')"
                        )
                    )
                    restored_groups = {
                        row[0]
                        for row in restored.execute(
                            text(
                                "SELECT rolname FROM pg_roles "
                                "WHERE rolname LIKE 'bookpile_admin_audit_%'"
                            )
                        )
                    }
                    assert restored_groups == {
                        "bookpile_admin_audit_owner",
                        "bookpile_admin_audit_writer",
                        "bookpile_admin_audit_reader",
                        "bookpile_admin_audit_backup",
                        "bookpile_admin_audit_verifier",
                        "bookpile_admin_audit_retention",
                    }
            finally:
                restore_engine.dispose()

        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM users WHERE id = :id"), {"id": platform_user_id}
            )
            assert connection.scalar(text("SELECT count(*) FROM platform_roles")) == 0

        with pytest.raises(RuntimeError, match="must be preserved"):
            command.downgrade(alembic, "0024_operation_leases")

        with engine.begin() as audit_connection:
            audit_connection.execute(text("TRUNCATE admin_audit.entries"))
            audit_connection.execute(
                text(
                    "UPDATE admin_audit.chain_state SET last_sequence_id = 0, "
                    "last_hash = repeat('0', 64)"
                )
            )
        command.downgrade(alembic, "0021_email_outbox")
        downgraded_user_columns = {
            column["name"] for column in inspect(engine).get_columns("users")
        }
        assert "preferred_locale" not in downgraded_user_columns
        assert "operation_leases" not in set(inspect(engine).get_table_names())
        downgraded_email_columns = {
            column["name"]
            for column in inspect(engine).get_columns("email_outbox_messages")
        }
        assert {"smtp_response_code", "provider_queue_id"}.isdisjoint(
            downgraded_email_columns
        )
        command.upgrade(alembic, "head")
        with Session(engine) as session:
            first = session.get(Library, first_library_id)
            second = session.get(Library, second_library_id)
            first_book = session.get(Book, first_book_id)
            second_book = session.get(Book, second_book_id)
            assert first is not None
            assert second is not None
            assert first_book is not None
            assert second_book is not None
            assert (first_book.title, first_book.author) == ("One", "Author A")
            assert first_book.translation_status == "UNKNOWN"
            assert first_book.is_original_collection is False
            assert first_book.updated_at is not None

            role_codes = list(
                session.scalars(
                    select(ContributorRole.code).order_by(
                        ContributorRole.sort_order
                    )
                )
            )
            assert role_codes == [
                "AUTHOR",
                "SCRIPTWRITER",
                "TRANSLATOR",
                "ILLUSTRATOR",
                "PENCILLER",
                "INKER",
                "COLORIST",
                "LETTERER",
                "COVER_ARTIST",
                "EDITOR",
                "COORDINATOR",
                "COMPILER",
                "PHOTOGRAPHER",
                "ADAPTER",
                "OTHER",
            ]

            first_bookcase = Bookcase(
                library_id=first.id,
                name="First bookcase",
                height_mm=2100,
                width_mm=800,
                depth_mm=300,
            )
            second_bookcase = Bookcase(
                library_id=second.id,
                name="Second bookcase",
            )
            session.add_all([first_bookcase, second_bookcase])
            session.flush()
            first_shelf = Shelf(
                library_id=first.id,
                bookcase_id=first_bookcase.id,
                shelf_number=1,
                usable_width_mm=760,
            )
            second_shelf = Shelf(
                library_id=second.id,
                bookcase_id=second_bookcase.id,
                shelf_number=1,
            )
            session.add_all([first_shelf, second_shelf])
            session.flush()
            first_container = Container(
                library_id=first.id,
                shelf_id=first_shelf.id,
                container_type="ROW",
                layer="BACKGROUND",
                container_number=1,
            )
            second_container = Container(
                library_id=second.id,
                shelf_id=second_shelf.id,
                container_type="ROW",
                layer="BACKGROUND",
                container_number=1,
            )
            session.add_all([first_container, second_container])
            session.flush()
            second_container_id = second_container.id
            first_book.container_id = first_container.id
            first_book.position = 1
            first_book.page_count = 320
            first_book.language = "Galician"
            first_book.original_language = "English"
            first_book.translation_status = "TRANSLATED"
            first_book.height_mm = 235
            first_book.width_mm = 155
            first_book.thickness_mm = 28
            session.add_all(
                [
                    BookContributor(
                        library_id=first.id,
                        book_id=first_book.id,
                        role_code="AUTHOR",
                        position=1,
                        name="Author A",
                    ),
                    VisualBookcaseLayout(
                        library_id=first.id,
                        bookcase_id=first_bookcase.id,
                        x_mm=Decimal("-400"),
                        floor_y_mm=Decimal("1700"),
                        width_mm=Decimal("500"),
                        height_mm=Decimal("1600"),
                        frame_left_mm=Decimal("12.5"), frame_right_mm=Decimal("12.5"),
                        top_closure_mm=Decimal("40"), bottom_closure_mm=Decimal("40"),
                        separator_thickness_mm=Decimal("12.5"),
                    ),
                    VisualShelfLayout(
                        library_id=first.id,
                        shelf_id=first_shelf.id,
                        height_weight=Decimal("1"),
                        x_mm=Decimal("12.5"), floor_y_mm=Decimal("40"),
                        width_mm=Decimal("475"), height_mm=Decimal("1520"),
                        left_frame_mm=Decimal("12.5"), right_frame_mm=Decimal("12.5"),
                        top_closure_mm=Decimal("40"), bottom_board_mm=Decimal("40"),
                    ),
                    VisualContainerLayout(
                        library_id=first.id,
                        container_id=first_container.id,
                        x=Decimal("0"),
                        y=Decimal("0"),
                        width=Decimal("100"),
                        height=Decimal("100"),
                        row_anchor="LEFT",
                    ),
                    VisualOutsideArea(
                        library_id=first.id,
                        area_kind="READING",
                        x_mm=Decimal("1000"),
                        y_mm=Decimal("1400"),
                        width_mm=Decimal("400"),
                        height_mm=Decimal("360"),
                    ),
                ]
            )
            now = datetime.now(UTC)
            user = User(
                email="reader@example.test",
                username="reader_one",
                password_hash="not-a-real-password-hash",
                state="active",
                email_verified_at=now,
            )
            session.add(user)
            session.flush()
            first.created_by_user_id = user.id
            session.add(
                LibraryMembership(
                    library_id=first.id,
                    user_id=user.id,
                    role="OWNER",
                    selected_reading_user_id=user.id,
                )
            )
            session.add(
                LibraryInvitation(
                    library_id=first.id,
                    token_hash="e" * 64,
                    role="VIEWER",
                    viewer_scope="CATALOG_ONLY",
                    created_by_user_id=user.id,
                    expires_at=now + timedelta(days=7),
                )
            )
            session.add(
                LibraryAuditEvent(
                    library_id=first.id,
                    actor_user_id=user.id,
                    event_type="membership_foundation_test",
                    details={"source": "postgresql-integration"},
                )
            )
            session.add(
                UserSession(
                    user_id=user.id,
                    token_hash=hash_session_secret("postgres-test-session"),
                    csrf_token_hash=hash_session_secret("postgres-test-csrf"),
                    last_seen_at=now,
                    expires_at=now + timedelta(days=7),
                    absolute_expires_at=now + timedelta(days=30),
                )
            )
            session.add(
                SecurityEvent(
                    user_id=user.id,
                    event_type="identity_foundation_test",
                    details={"source": "postgresql-integration"},
                )
            )
            session.add(
                AccountInvitation(
                    token_hash="c" * 64,
                    expires_at=now + timedelta(days=7),
                )
            )
            session.add(
                AccountActionToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash="d" * 64,
                    expires_at=now + timedelta(hours=24),
                )
            )
            session.add_all(
                [
                    ReadingSession(
                        library_id=first.id,
                        book_id=first_book.id,
                        user_id=user.id,
                        state="COMPLETED",
                        dates_unknown=True,
                    ),
                    PersonalBookRecord(
                        library_id=first.id,
                        book_id=first_book.id,
                        user_id=user.id,
                        goodreads_url="https://www.goodreads.com/review/show/1",
                    ),
                ]
            )
            session.commit()

            def start_same_copy_concurrently(number: int) -> bool:
                try:
                    with Session(engine, expire_on_commit=False) as concurrent_session:
                        ReadingService(ReadingRepository(concurrent_session)).start(
                            library_id=first.id,
                            book_id=first_book.id,
                            actor_user_id=user.id,
                            started=date(2026, 9, number),
                        )
                except ReadingConflictError:
                    return False
                return True

            with ThreadPoolExecutor(max_workers=2) as executor:
                reading_results = list(
                    executor.map(start_same_copy_concurrently, (1, 2))
                )
            assert sorted(reading_results) == [False, True]
            assert (
                session.query(ReadingSession)
                .filter(ReadingSession.state == "ACTIVE")
                .count()
                == 1
            )

            loan_race_book = Book(
                library_id=first.id,
                title="Loan race",
                author="Concurrency",
            )
            session.add(loan_race_book)
            session.commit()

            def loan_same_copy_concurrently(number: int) -> bool:
                try:
                    with Session(engine, expire_on_commit=False) as concurrent_session:
                        LoanService(LoanRepository(concurrent_session)).start(
                            library_id=first.id,
                            book_id=loan_race_book.id,
                            actor_user_id=user.id,
                            loaned_to=f"Borrower {number}",
                            notes=None,
                            loaned_date=None,
                            expected_return_date=None,
                        )
                except LoanConflictError:
                    return False
                return True

            with ThreadPoolExecutor(max_workers=2) as executor:
                loan_results = list(
                    executor.map(loan_same_copy_concurrently, (1, 2))
                )
            assert sorted(loan_results) == [False, True]
            assert (
                session.query(Loan)
                .filter(Loan.book_id == loan_race_book.id, Loan.state == "ACTIVE")
                .count()
                == 1
            )
            session.query(Loan).filter(Loan.book_id == loan_race_book.id).delete()
            session.delete(loan_race_book)
            session.commit()

            membership_password = "valid concurrent membership password"
            membership_password_hash = hash_password(membership_password)
            membership_users = [
                User(
                    email=f"membership-race-{number}@example.test",
                    username=f"membership_race_{number}",
                    password_hash=membership_password_hash,
                    state="active",
                    email_verified_at=now,
                )
                for number in (1, 2)
            ]
            membership_library = Library(
                name="Concurrent membership library",
                slug=f"concurrent-membership-{uuid4().hex}",
            )
            session.add_all([membership_library, *membership_users])
            session.flush()
            session.add_all(
                [
                    AccountStorageEntitlement(user_id=member.id)
                    for member in membership_users
                ]
                + [
                    LibraryMembership(
                        library_id=membership_library.id,
                        user_id=member.id,
                        role="OWNER",
                        selected_reading_user_id=member.id,
                    )
                    for member in membership_users
                ]
            )
            session.commit()
            membership_library_id = membership_library.id
            membership_user_ids = [member.id for member in membership_users]

            def remove_other_owner_concurrently(number: int) -> bool:
                actor_id = membership_user_ids[number]
                target_id = membership_user_ids[1 - number]
                try:
                    with Session(engine, expire_on_commit=False) as concurrent_session:
                        LibraryService(
                            LibraryRepository(concurrent_session)
                        ).change_member(
                            library_id=membership_library_id,
                            actor_user_id=actor_id,
                            target_user_id=target_id,
                            action="REMOVE",
                            viewer_scope=None,
                            current_password=membership_password,
                            acknowledge_equal_owner_power=False,
                        )
                except (FinalOwnerError, LibraryNotFoundError):
                    return False
                return True

            with ThreadPoolExecutor(max_workers=2) as executor:
                membership_results = list(
                    executor.map(remove_other_owner_concurrently, (0, 1))
                )
            assert sorted(membership_results) == [False, True]
            session.expire_all()
            remaining_members = list(
                session.scalars(
                    select(LibraryMembership).where(
                        LibraryMembership.library_id == membership_library_id
                    )
                )
            )
            assert len(remaining_members) == 1
            assert remaining_members[0].role == "OWNER"
            session.query(LibraryAuditEvent).filter(
                LibraryAuditEvent.library_id == membership_library_id
            ).delete(synchronize_session=False)
            session.query(LibraryMembership).filter(
                LibraryMembership.library_id == membership_library_id
            ).delete(synchronize_session=False)
            session.delete(membership_library)
            for member in membership_users:
                session.delete(member)
            session.commit()

            books = BookRepository(session).list_for_library(first.id)
            assert [book.title for book in books] == ["One"]

            app = create_app()

            def override_session():
                yield session

            app.dependency_overrides[get_session] = override_session
            with TestClient(app) as client:
                client.cookies.set(
                    get_settings().session_cookie_name,
                    "postgres-test-session",
                )
                response = client.get(
                    f"/api/v1/libraries/{first.id}/catalogue",
                    params={"search": "one"},
                )
                client.cookies.set(
                    get_settings().csrf_cookie_name,
                    "postgres-test-csrf",
                )
                created_response = client.post(
                    f"/api/v1/libraries/{first.id}/catalogue",
                    headers={"X-CSRF-Token": "postgres-test-csrf"},
                    json={
                        "title": "PostgreSQL catalogue write",
                        "author": "Multiple authors",
                        "isbn_13": "9780441478125",
                        "page_count": 240,
                        "language": "English",
                        "original_language": "Spanish",
                        "translation_status": "TRANSLATED",
                        "genre_text": "Testing; Science Fiction",
                        "contributors": [
                            {"role_code": "AUTHOR", "name": "First Writer"},
                            {"role_code": "AUTHOR", "name": "Second Writer"},
                            {"role_code": "TRANSLATOR", "name": "Translator"},
                        ],
                    },
                )
                placement_response = client.put(
                    f"/api/v1/libraries/{first.id}/physical-library/books/"
                    f"{created_response.json()['id']}/placement",
                    headers={"X-CSRF-Token": "postgres-test-csrf"},
                    json={"container_id": str(first_container.id), "position": 1},
                )
                options_response = client.get(
                    f"/api/v1/libraries/{first.id}/catalogue/metadata-options"
                )
                physical_response = client.get(
                    f"/api/v1/libraries/{first.id}/physical-library"
                )
                postgresql_layout = physical_response.json()["layout"]
                postgresql_layout["containers"][0]["row_anchor"] = "RIGHT"
                layout_response = client.put(
                    f"/api/v1/libraries/{first.id}/physical-library/layout",
                    headers={"X-CSRF-Token": "postgres-test-csrf"},
                    json=postgresql_layout,
                )
                created_bookcase_response = client.post(
                    f"/api/v1/libraries/{first.id}/physical-library/bookcases",
                    headers={"X-CSRF-Token": "postgres-test-csrf"},
                    json={"name": "PostgreSQL physical service"},
                )
                inaccessible_physical_response = client.get(
                    f"/api/v1/libraries/{second.id}/physical-library"
                )
            assert response.status_code == 200
            assert response.json()["total"] == 1
            assert [book["title"] for book in response.json()["books"]] == [
                "One"
            ]
            assert "Two" not in response.text
            assert created_response.status_code == 201, created_response.text
            assert created_response.json()["display_author"] == (
                "First Writer & Second Writer"
            )
            assert created_response.json()["genre_text"] == (
                "Science Fiction, Testing"
            )
            assert placement_response.status_code == 200, placement_response.text
            placed_books = {
                item["id"]: item for item in placement_response.json()["books"]
            }
            assert placed_books[str(created_response.json()["id"])]["position"] == 1
            assert placed_books[str(first_book_id)]["position"] == 2
            assert options_response.status_code == 200, options_response.text
            assert options_response.json()["languages"] == ["English", "Galician"]
            assert options_response.json()["genres"] == [
                "Science Fiction",
                "Testing",
            ]
            assert options_response.json()["contributor_roles"][0]["code"] == (
                "AUTHOR"
            )
            assert physical_response.status_code == 200, physical_response.text
            assert physical_response.json()["bookcases"][0]["book_count"] == 2
            assert layout_response.status_code == 200, layout_response.text
            assert layout_response.json()["layout"]["containers"][0][
                "row_anchor"
            ] == "RIGHT"
            assert created_bookcase_response.status_code == 201, (
                created_bookcase_response.text
            )
            assert {
                item["name"]
                for item in created_bookcase_response.json()["bookcases"]
            } == {"First bookcase", "PostgreSQL physical service"}
            assert inaccessible_physical_response.status_code == 404

            locked_action = AccountActionRepository(session).get_token_for_update(
                token_hash="d" * 64,
                purpose="email_verification",
            )
            assert locked_action is not None
            assert locked_action.user.id == user.id

            invitation_result = AccountInvitationService(
                AccountInvitationRepository(session)
            ).create()

        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE books SET container_id = :container_id, "
                        "position = 2 WHERE id = :book_id"
                    ),
                    {
                        "container_id": second_container_id,
                        "book_id": first_book_id,
                    },
                )

        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO book_contributors "
                        "(id, library_id, book_id, role_code, position, name) "
                        "VALUES (:id, :library_id, :book_id, "
                        "'AUTHOR', 2, ' author a ')"
                    ),
                    {
                        "id": uuid4(),
                        "library_id": first_library_id,
                        "book_id": first_book_id,
                    },
                )

        def register_concurrently(number: int) -> bool:
            with Session(engine) as concurrent_session:
                service = AccountInvitationService(
                    AccountInvitationRepository(concurrent_session)
                )
                try:
                    service.register(
                        raw_token=invitation_result.raw_token,
                        email=f"concurrent{number}@example.com",
                        username=f"concurrent_{number}",
                        password="a valid concurrent password",
                        password_confirmation="a valid concurrent password",
                        ip_address="127.0.0.1",
                    )
                except AccountInvitationError:
                    return False
                return True

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(register_concurrently, (1, 2)))
        assert sorted(results) == [False, True]
        with Session(engine) as session:
            assert (
                session.query(User)
                .filter(User.username.in_(("concurrent_1", "concurrent_2")))
                .count()
                == 1
            )

        process_context = get_context("spawn")
        ready_queue = process_context.Queue()
        start_event = process_context.Event()
        result_queue = process_context.Queue()
        workers = [
            process_context.Process(
                target=_request_general_api_limit_from_process,
                args=(
                    TEST_DATABASE_URL,
                    ready_queue,
                    start_event,
                    result_queue,
                ),
            )
            for _ in range(2)
        ]
        try:
            for worker in workers:
                worker.start()
            ready_processes = {ready_queue.get(timeout=30) for _ in workers}
            assert len(ready_processes) == 2
            start_event.set()
            process_results = [result_queue.get(timeout=30) for _ in workers]
        finally:
            start_event.set()
            for worker in workers:
                worker.join(timeout=30)
                if worker.is_alive():
                    worker.terminate()
                    worker.join(timeout=5)

        assert {result[0] for result in process_results} == ready_processes
        assert sorted(result[1] for result in process_results) == [404, 429]
        blocked_result = next(
            result for result in process_results if result[1] == 429
        )
        assert blocked_result[2] == {
            "detail": "Too many requests. Try again later."
        }
        assert blocked_result[3] is not None
        assert int(blocked_result[3]) > 0
        assert all(worker.exitcode == 0 for worker in workers)
        with Session(engine) as session:
            bucket = session.scalar(
                select(RateLimitBucket).where(
                    RateLimitBucket.scope == "general_api_ip"
                )
            )
            assert bucket is not None
            assert bucket.attempt_count == 2
            events = list(
                session.scalars(
                    select(SecurityEvent).where(
                        SecurityEvent.event_type == "rate_limit_blocked",
                        SecurityEvent.details["scope"].as_string()
                        == "general_api_ip",
                    )
                )
            )
            assert len(events) == 1
            event = events[0]
            assert event.ip_address is None
            assert event.details == {
                "scope": "general_api_ip",
                "mode": "enforce",
                "deployment_revision": "git-postgres-multiprocess",
            }

        mutation_coowner_token = "postgres-mutation-coowner-session"
        with Session(engine, expire_on_commit=False) as session:
            mutation_coowner = User(
                email="mutation-coowner@example.test",
                username="mutation_coowner",
                password_hash="not-a-real-password-hash",
                state="active",
                email_verified_at=datetime.now(UTC),
            )
            session.add(mutation_coowner)
            session.flush()
            mutation_coowner_id = mutation_coowner.id
            session.add_all(
                (
                    LibraryMembership(
                        library_id=first_library_id,
                        user_id=mutation_coowner.id,
                        role="OWNER",
                        selected_reading_user_id=mutation_coowner.id,
                    ),
                    UserSession(
                        user_id=mutation_coowner.id,
                        token_hash=hash_session_secret(mutation_coowner_token),
                        csrf_token_hash=hash_session_secret(
                            "postgres-mutation-coowner-csrf"
                        ),
                        last_seen_at=datetime.now(UTC),
                        expires_at=datetime.now(UTC) + timedelta(days=7),
                        absolute_expires_at=datetime.now(UTC) + timedelta(days=30),
                    ),
                )
            )
            session.commit()

        def exercise_mutation_workers(
            tokens: tuple[str, str], *, user_mode: str, library_mode: str
        ) -> list[tuple[int, int, dict[str, str], str | None]]:
            context = get_context("spawn")
            ready = context.Queue()
            start = context.Event()
            results = context.Queue()
            processes = [
                context.Process(
                    target=_request_mutation_limit_from_process,
                    args=(
                        TEST_DATABASE_URL,
                        token,
                        str(first_library_id),
                        user_mode,
                        library_mode,
                        ready,
                        start,
                        results,
                    ),
                )
                for token in tokens
            ]
            try:
                for process in processes:
                    process.start()
                ready_processes = {ready.get(timeout=30) for _ in processes}
                assert len(ready_processes) == 2
                start.set()
                responses = [results.get(timeout=30) for _ in processes]
            finally:
                start.set()
                for process in processes:
                    process.join(timeout=30)
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=5)
            assert {response[0] for response in responses} == ready_processes
            assert all(process.exitcode == 0 for process in processes)
            return responses

        user_limit_results = exercise_mutation_workers(
            ("postgres-test-session", "postgres-test-session"),
            user_mode="enforce",
            library_mode="off",
        )
        assert sorted(result[1] for result in user_limit_results) == [200, 429]
        user_blocked = next(
            result for result in user_limit_results if result[1] == 429
        )
        assert user_blocked[2] == {
            "detail": "Too many requests. Try again later."
        }
        assert user_blocked[3] is not None

        library_limit_results = exercise_mutation_workers(
            ("postgres-test-session", mutation_coowner_token),
            user_mode="off",
            library_mode="enforce",
        )
        assert sorted(result[1] for result in library_limit_results) == [200, 429]
        library_blocked = next(
            result for result in library_limit_results if result[1] == 429
        )
        assert library_blocked[2] == {
            "detail": "Too many requests. Try again later."
        }
        assert library_blocked[3] is not None

        with Session(engine) as session:
            mutation_buckets = {
                bucket.scope: bucket
                for bucket in session.scalars(
                    select(RateLimitBucket).where(
                        RateLimitBucket.scope.in_(
                            ("mutation_user", "mutation_library")
                        )
                    )
                )
            }
            assert mutation_buckets["mutation_user"].attempt_count == 2
            assert mutation_buckets["mutation_library"].attempt_count == 2
            mutation_events = list(
                session.scalars(
                    select(SecurityEvent).where(
                        SecurityEvent.event_type == "rate_limit_blocked",
                        SecurityEvent.details["scope"].as_string().in_(
                            ("mutation_user", "mutation_library")
                        ),
                    )
                )
            )
            assert len(mutation_events) == 2
            assert {event.details["scope"] for event in mutation_events} == {
                "mutation_user",
                "mutation_library",
            }
            assert all(event.ip_address is None for event in mutation_events)
            assert all(
                event.details["deployment_revision"]
                == "git-mutation-multiprocess"
                for event in mutation_events
            )

        # This identity exists only for the two-Owner race. Remove it before
        # the historical downgrade assertions, whose original two-user
        # fixture is itself part of the migration contract.
        with Session(engine) as session:
            mutation_coowner = session.get(User, mutation_coowner_id)
            assert mutation_coowner is not None
            session.delete(mutation_coowner)
            session.commit()

        def acquire_operation_lease_concurrently(_: int) -> bool:
            with Session(engine) as concurrent_session:
                manager = OperationLeaseManager(
                    OperationLeaseRepository(concurrent_session),
                    "integration-secret",
                    ttl=timedelta(minutes=2),
                )
                try:
                    manager.acquire(
                        [LeaseRequest("postgres_import", "same-library")],
                    )
                except OperationLeaseUnavailableError:
                    return False
                return True

        with ThreadPoolExecutor(max_workers=2) as executor:
            lease_results = list(
                executor.map(acquire_operation_lease_concurrently, (1, 2))
            )
        assert sorted(lease_results) == [False, True]
        with Session(engine) as session:
            lease = session.scalar(
                select(OperationLease).where(
                    OperationLease.scope == "postgres_import"
                )
            )
            assert lease is not None
            assert lease.fencing_token == 1

        with Session(engine) as session:
            manager = OperationLeaseManager(
                OperationLeaseRepository(session),
                "integration-secret",
                ttl=timedelta(seconds=4),
            )
            handles = manager.acquire(
                [LeaseRequest("postgres_heartbeat", "same-library")]
            )
        with Session(engine) as session:
            first_renewal = session.scalar(
                select(OperationLease.renewed_at).where(
                    OperationLease.scope == "postgres_heartbeat"
                )
            )
        assert first_renewal is not None
        guard = RenewableOperationLeaseGuard(
            handles,
            lambda: Session(engine),
            "integration-secret",
            ttl=timedelta(seconds=4),
            heartbeat=timedelta(seconds=1),
        )
        renewed_at = first_renewal
        deadline = monotonic() + 5
        while renewed_at <= first_renewal and monotonic() < deadline:
            sleep(0.1)
            guard.ensure_owned()
            with Session(engine) as session:
                renewed_at = session.scalar(
                    select(OperationLease.renewed_at).where(
                        OperationLease.scope == "postgres_heartbeat"
                    )
                )
            assert renewed_at is not None
        guard.close()
        assert renewed_at > first_renewal
        with Session(engine) as session:
            heartbeat_lease = session.scalar(
                select(OperationLease).where(
                    OperationLease.scope == "postgres_heartbeat"
                )
            )
            assert heartbeat_lease is not None
            assert heartbeat_lease.released_at is not None

        # Two growth transactions that individually fit but jointly exceed the
        # entitlement must serialize at the quota boundary; exactly one wins.
        quota_user_id = uuid4()
        quota_library_id = uuid4()
        with Session(engine) as session:
            session.add_all(
                [
                    User(
                        id=quota_user_id,
                        email="quota-race@example.test",
                        username="quota_race",
                        password_hash="not-a-real-hash",
                        state="active",
                    ),
                    Library(
                        id=quota_library_id,
                        name="Quota race",
                        slug="postgres-quota-race",
                    ),
                ]
            )
            session.flush()
            session.add(
                LibraryMembership(
                    library_id=quota_library_id,
                    user_id=quota_user_id,
                    role="OWNER",
                )
            )
            session.commit()
            StorageService(StorageRepository(session)).rebuild_owned_library_usage()
            probe = Book(
                library_id=quota_library_id,
                title="Concurrent quota 0",
                author="Author",
            )
            session.add(probe)
            session.flush()
            one_book_limit = calculate_library_logical_bytes(session, quota_library_id)
            session.rollback()
            entitlement = session.get(AccountStorageEntitlement, quota_user_id)
            assert entitlement is not None
            entitlement.limit_bytes = one_book_limit
            session.commit()

        def grow_quota_library(number: int) -> bool:
            with Session(engine) as concurrent_session:
                repository = BookRepository(concurrent_session)
                repository.add(
                    Book(
                        library_id=quota_library_id,
                        title=f"Concurrent quota {number}",
                        author="Author",
                    )
                )
                try:
                    repository.commit()
                except InsufficientSharedCapacity:
                    return False
                return True

        with ThreadPoolExecutor(max_workers=2) as executor:
            quota_results = list(executor.map(grow_quota_library, (1, 2)))
        assert sorted(quota_results) == [False, True]
        with Session(engine) as session:
            assert session.scalar(
                select(func.count()).select_from(Book).where(
                    Book.library_id == quota_library_id
                )
            ) == 1
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM libraries WHERE id = :id"),
                {"id": quota_library_id},
            )
            connection.execute(
                text("DELETE FROM users WHERE id = :id"),
                {"id": quota_user_id},
            )

        # Phase 6 history must make a destructive 0014 downgrade fail. Once
        # the synthetic row is removed, prove 0014 and 0013 are independently
        # reversible and then restore head.
        with Session(engine) as session:
            session.add(
                Loan(
                    library_id=first_library_id,
                    book_id=first_book_id,
                    state="ACTIVE",
                    loaned_to="Migration test borrower",
                )
            )
            session.commit()
        with pytest.raises(RuntimeError, match="must be preserved"):
            command.downgrade(alembic, "0013_remove_shared_goodreads")
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM loans"))
        command.downgrade(alembic, "0013_remove_shared_goodreads")
        assert "loans" not in set(inspect(engine).get_table_names())
        command.upgrade(alembic, "head")
        assert "loans" in set(inspect(engine).get_table_names())

        # Prove 0013 is independently reversible, restoring only the empty
        # compatibility column before removing it again.
        command.downgrade(alembic, "0012_personal_readings")
        assert "goodreads_url" in {
            column["name"] for column in inspect(engine).get_columns("books")
        }
        command.upgrade(alembic, "head")
        assert "goodreads_url" not in {
            column["name"] for column in inspect(engine).get_columns("books")
        }

        # Prove 0012 is independently reversible without altering Phase 4.
        command.downgrade(alembic, "0011_explicit_shelves")
        phase_eleven_tables = set(inspect(engine).get_table_names())
        assert {"reading_sessions", "personal_book_records"}.isdisjoint(
            phase_eleven_tables
        )
        assert {"books", "visual_shelf_layouts"} <= phase_eleven_tables
        command.upgrade(alembic, "head")
        assert {"reading_sessions", "personal_book_records"} <= set(
            inspect(engine).get_table_names()
        )

        # Prove 0007 is independently reversible and preserves the original
        # Phase 1 catalogue values while removing only Phase 4A structures.
        command.downgrade(alembic, "0006_library_memberships")
        phase_six_tables = set(inspect(engine).get_table_names())
        assert {
            "contributor_roles",
            "book_contributors",
            "bookcases",
            "shelves",
            "containers",
            "visual_bookcase_layouts",
            "visual_shelf_layouts",
            "visual_container_layouts",
            "visual_outside_areas",
        }.isdisjoint(phase_six_tables)
        phase_six_book_columns = {
            column["name"] for column in inspect(engine).get_columns("books")
        }
        assert phase_six_book_columns == {
            "id",
            "library_id",
            "title",
            "author",
            "created_at",
        }
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT title, author FROM books ORDER BY title")
            ).all() == [
                ("One", "Author A"),
                ("PostgreSQL catalogue write", "Multiple authors"),
                ("Two", "Author B"),
            ]

        # Prove 0006 can be removed without removing Phase 2 security data.
        command.downgrade(alembic, "0005_rate_limit_buckets")
        phase_five_tables = set(inspect(engine).get_table_names())
        assert {
            "library_memberships",
            "library_invitations",
            "library_audit_events",
        }.isdisjoint(phase_five_tables)
        assert "rate_limit_buckets" in phase_five_tables

        # Prove 0005 can be removed without removing account-action tokens.
        command.downgrade(alembic, "0004_account_action_tokens")
        phase_four_tables = set(inspect(engine).get_table_names())
        assert "rate_limit_buckets" not in phase_four_tables
        assert "account_action_tokens" in phase_four_tables

        # Prove 0004 can be removed without removing invitations or identities.
        command.downgrade(alembic, "0003_account_invitations")
        phase_three_tables = set(inspect(engine).get_table_names())
        assert "account_action_tokens" not in phase_three_tables
        assert {"account_invitations", "users"} <= phase_three_tables

        # Prove 0003 can be removed without removing Phase 2 identity records.
        command.downgrade(alembic, "0002_identity_foundation")
        phase_two_tables = set(inspect(engine).get_table_names())
        assert "account_invitations" not in phase_two_tables
        assert {"users", "user_sessions", "security_events"} <= phase_two_tables
        # Current ORM models include columns added after 0002; inspect the
        # historical schema with SQL rather than mapping the modern User.
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM users")) == 2
            states = connection.execute(text("SELECT state FROM users")).scalars()
            assert sorted(states) == ["active", "invited"]

        # Then prove 0002 can be removed without removing Phase 1 catalogue.
        command.downgrade(alembic, "0001_server_foundation")
        phase_one_tables = set(inspect(engine).get_table_names())
        assert {"libraries", "books"} <= phase_one_tables
        assert {
            "users",
            "user_sessions",
            "security_events",
        }.isdisjoint(phase_one_tables)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM libraries")) == 2
            assert connection.scalar(text("SELECT count(*) FROM books")) == 3
    finally:
        command.downgrade(alembic, "base")
        remaining_tables = set(inspect(engine).get_table_names())
        assert remaining_tables <= {"alembic_version"}
        engine.dispose()

