"""Interactive host-only recovery-code issuance and passkey recovery."""

import argparse
from datetime import UTC, datetime, timedelta
from getpass import GetPassWarning, getpass
import os
from pathlib import Path
from secrets import compare_digest, token_urlsafe
import sys
from threading import Event, Timer
from time import monotonic
from uuid import UUID, uuid4
import warnings

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from ..config import Settings
from ..email_delivery import OutgoingEmail, SmtpEmailSender
from ..platform_enrolment import ENROLMENT_REASONS
from ..platform_recovery import (
    RecoveryRequest, _activate_confirmed_material, _emergency_with_confirmed_email,
    _read_issuance_status, _record_recovery_attempt, _record_recovery_failure,
    _recover_with_confirmed_email, _reissue_confirmed_email,
)
from ..recovery_material import create_recovery_material, write_encrypted_recovery_file
from ..security.identities import normalize_email
from .platform_admin import OPERATOR_ID


TRANSFER_DIRECTORY = Path("/run/bookpile-recovery")
TRANSFER_LIFETIME_SECONDS = 1800


def _is_tmpfs_mount(mountinfo: str, directory: Path) -> bool:
    """Require the transfer directory itself to be an ephemeral Linux mount."""
    mount_type = None
    for line in mountinfo.splitlines():
        before, separator, after = line.partition(" - ")
        fields = before.split()
        if separator and len(fields) >= 5 and fields[4] == str(directory):
            mount_type = after.split()[0] if after.split() else None
    return mount_type == "tmpfs"


def _require_transfer_mount() -> None:
    if not _is_tmpfs_mount(Path("/proc/self/mountinfo").read_text(), TRANSFER_DIRECTORY):
        raise ValueError("An ephemeral private transfer mount is required")


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("issue", "recover", "reissue", "emergency", "status"))
    parser.add_argument("user_id", type=UUID)
    parser.add_argument("--operator", required=True)
    parser.add_argument("--reason", choices=ENROLMENT_REASONS, required=True)
    parser.add_argument("--reference", type=UUID, help="Reference of an incomplete recovery")
    return parser.parse_args()


def _secret(prompt: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(prompt)


def _confirm_recovery_email(request: RecoveryRequest, environment: str, recipient: str, sender, *, issue=False):
    """Return the confirmed code and original deadline; otherwise return None."""
    secret = token_urlsafe(16)
    deadline = datetime.now(UTC) + timedelta(minutes=10)
    monotonic_deadline = monotonic() + 600
    operation = "recovery-code issuance" if issue else "passkey recovery"
    instruction = ("Enter it in the host terminal." if issue else
                   "Enter it in the host terminal and again when registering the replacement passkey.")
    sender.send(OutgoingEmail(
        recipient=recipient, subject=f"BOOKPILE Server {operation} request",
        text=(f"A {operation} was requested for {environment}.\n"
              f"Reference: {request.reference}\n"
              f"Confirmation code (expires in 10 minutes): {secret}\n"
              f"{instruction}\n"
              "Ignore this message if you did not initiate this request."),
        message_key=f"platform-recovery-{uuid4()}", purpose="platform_admin_confirmation",
    ))
    supplied = _secret(f"Email confirmation code ({request.reference}): ")
    if monotonic() >= monotonic_deadline or datetime.now(UTC) >= deadline:
        return None
    if not compare_digest(secret.encode(), supplied.encode()):
        return None
    return secret, deadline


def _configure():
    if not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):
        raise ValueError("An interactive terminal is required")
    environment = os.environ.get("BOOKPILE_PLATFORM_ADMIN_ENVIRONMENT", "")
    if environment not in {"staging", "production", "test"}:
        raise ValueError("Select a platform administration environment")
    url = make_url(os.environ.get("BOOKPILE_PLATFORM_ADMIN_DATABASE_URL", ""))
    if not (url.drivername in {"postgresql", "postgresql+psycopg"} and url.host and url.database
            and (environment != "test" or url.database.endswith("_test"))):
        raise ValueError("Configure the isolated PostgreSQL administration credential")
    operator_email = normalize_email(os.environ.get("BOOKPILE_PLATFORM_ADMIN_OPERATOR_EMAIL", ""))
    settings = Settings(_env_file=None)
    if not ((settings.smtp_starttls or settings.smtp_implicit_tls)
            and settings.smtp_username and settings.smtp_password):
        raise ValueError("Configure authenticated SMTP with TLS")
    engine = create_engine(url.set(drivername="postgresql+psycopg"), hide_parameters=True,
                           connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as connection:
            if not connection.scalar(text("SELECT rolsuper FROM pg_catalog.pg_roles WHERE rolname = current_user")):
                raise ValueError("Use the isolated host migrator credential")
    except BaseException:
        engine.dispose()
        raise
    return environment, operator_email, engine, SmtpEmailSender(settings)


def _issue(args, environment, operator_email, engine, sender) -> bool:
    _require_transfer_mount()
    password = _secret("Passphrase for the encrypted recovery file: ")
    repeated = _secret("Repeat the file passphrase: ")
    if not password.strip() or not compare_digest(password.encode(), repeated.encode()):
        return False
    material = create_recovery_material(password)
    request = RecoveryRequest(args.user_id, args.operator, args.reason, material.reference)
    if not _record_recovery_attempt(engine, request, operator_email=operator_email):
        return False
    filename = None
    timer = None
    expired = Event()
    try:
        filename = write_encrypted_recovery_file(material, TRANSFER_DIRECTORY)
        path = TRANSFER_DIRECTORY / filename

        def expire_file():
            expired.set()
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass  # The private tmpfs is removed with the container.

        timer = Timer(TRANSFER_LIFETIME_SECONDS, expire_file)
        timer.daemon = True
        timer.start()
        print(f"Encrypted file: {TRANSFER_DIRECTORY / filename}\nReference: {material.reference}")
        print("Transfer and open the encrypted file on your computer, then save an identical paper copy.")
        print("Verify your passkey for recovery codes in the admin panel before confirming.")
        expected = f"SAVED {material.reference}"
        if input(f"After checking both copies, type {expected}: ") != expected:
            _record_recovery_failure(engine, request)
            return False
        if expired.is_set():
            _record_recovery_failure(engine, request)
            return False
        confirmed = _confirm_recovery_email(request, environment, operator_email, sender, issue=True)
        if confirmed is None:
            _record_recovery_failure(engine, request, wrong_email=True)
            return False
        if expired.is_set():
            _record_recovery_failure(engine, request)
            return False
        _, deadline = confirmed
        return _activate_confirmed_material(engine, request, operator_email=operator_email,
                                            material=material, confirmation_expires_at=deadline)
    except BaseException:
        _record_recovery_failure(engine, request)
        raise
    finally:
        if timer is not None:
            timer.cancel()
        if filename is not None:
            (TRANSFER_DIRECTORY / filename).unlink(missing_ok=True)


def main() -> int:
    args = _arguments()
    engine = None
    try:
        if not OPERATOR_ID.fullmatch(args.operator):
            raise ValueError("Use an opaque operator identifier")
        if (args.action == "reissue") != (args.reference is not None):
            raise ValueError("Only reissue requires a recovery reference")
        environment, operator_email, engine, sender = _configure()
        typed = f"{args.action.upper()} {args.user_id}"
        if input(f"To {args.action} in {environment}, type {typed}: ") != typed:
            raise ValueError("Typed confirmation did not match")
        if args.action == "issue":
            changed = _issue(args, environment, operator_email, engine, sender)
        else:
            request = RecoveryRequest(args.user_id, args.operator, args.reason, args.reference or uuid4())
            if args.action == "status":
                reference = _read_issuance_status(engine, request)
                print(f"Active issuance reference: {reference or 'none'}")
                return 0
            if not _record_recovery_attempt(engine, request, operator_email=operator_email):
                return 1
            try:
                confirmed = _confirm_recovery_email(request, environment, operator_email, sender)
            except BaseException:
                _record_recovery_failure(engine, request)
                raise
            if confirmed is None:
                _record_recovery_failure(engine, request, wrong_email=True)
                return 1
            code, deadline = confirmed
            if args.action == "recover":
                try:
                    recovery_code = _secret("One recovery code: ")
                except BaseException:
                    _record_recovery_failure(engine, request)
                    raise
                changed = _recover_with_confirmed_email(
                    engine, request, operator_email=operator_email, confirmation=code,
                    expires_at=deadline, recovery_code=recovery_code,
                )
            elif args.action == "emergency":
                changed = _emergency_with_confirmed_email(
                    engine, request, operator_email=operator_email, confirmation=code, expires_at=deadline,
                )
            else:
                changed = _reissue_confirmed_email(
                    engine, request, operator_email=operator_email, confirmation=code, expires_at=deadline,
                )
        if not changed:
            print("Recovery operation did not complete; no success was recorded.", file=sys.stderr)
            return 1
        print("Recovery operation completed; check the audit record for its reference.")
        return 0
    except (Exception, KeyboardInterrupt):
        print("Recovery operation did not complete; inspect the host audit and configuration.", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
