"""Host interaction contracts with synthetic confirmation values."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

from bookpile_server.cli import platform_recovery as cli
from bookpile_server.platform_recovery import RecoveryRequest
from bookpile_server.recovery_material import EncryptedRecoveryMaterial


class Sender:
    def __init__(self):
        self.messages = []

    def send(self, message):
        self.messages.append(message)


def test_email_is_both_warning_and_confirmation_and_returns_same_code(monkeypatch):
    request = RecoveryRequest(uuid4(), "operator", "incident-response", uuid4())
    sender = Sender()
    monkeypatch.setattr(cli, "token_urlsafe", lambda _: "synthetic-email-code")
    monkeypatch.setattr(cli, "_secret", lambda _: "synthetic-email-code")
    code, deadline = cli._confirm_recovery_email(request, "test", "operator@example.test", sender)
    assert code == "synthetic-email-code"
    assert datetime.now(UTC) < deadline <= datetime.now(UTC) + timedelta(minutes=10)
    assert len(sender.messages) == 1
    assert code in sender.messages[0].text
    assert "requested" in sender.messages[0].text
    assert "again when registering" in sender.messages[0].text


def test_wrong_email_confirmation_never_returns_a_code(monkeypatch):
    request = RecoveryRequest(uuid4(), "operator", "incident-response", uuid4())
    monkeypatch.setattr(cli, "token_urlsafe", lambda _: "synthetic-email-code")
    monkeypatch.setattr(cli, "_secret", lambda _: "wrong")
    assert cli._confirm_recovery_email(request, "test", "operator@example.test", Sender()) is None


def test_issue_never_activates_until_both_copies_confirmed(monkeypatch, tmp_path):
    reference = uuid4()
    material = EncryptedRecoveryMaterial(reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))
    args = SimpleNamespace(user_id=uuid4(), operator="operator", reason="bootstrap")
    calls = []
    monkeypatch.setattr(cli, "_require_transfer_mount", lambda: None)
    monkeypatch.setattr(cli, "TRANSFER_DIRECTORY", tmp_path)
    monkeypatch.setattr(cli, "_secret", lambda _: "synthetic passphrase")
    monkeypatch.setattr(cli, "create_recovery_material", lambda _: material)
    monkeypatch.setattr(cli, "_record_recovery_attempt", lambda *a, **k: True)
    monkeypatch.setattr(cli, "_record_recovery_failure", lambda *a, **k: calls.append("failure"))
    monkeypatch.setattr(cli, "_confirm_recovery_email", lambda *a, **k: calls.append("email"))
    monkeypatch.setattr(cli, "_activate_confirmed_material", lambda *a, **k: calls.append("activation"))

    def write_file(_material, directory):
        (directory / "synthetic.age").write_bytes(material.ciphertext)
        return "synthetic.age"

    monkeypatch.setattr(cli, "write_encrypted_recovery_file", write_file)
    monkeypatch.setattr("builtins.input", lambda _: "not saved")
    assert not cli._issue(args, "test", "operator@example.test", object(), Sender())
    assert calls == ["failure"]
    assert list(tmp_path.iterdir()) == []


def test_issue_activates_only_after_copies_and_email(monkeypatch, tmp_path):
    reference = uuid4()
    material = EncryptedRecoveryMaterial(reference, b"synthetic ciphertext",
                                         tuple(sha256(bytes([i]) * 16).digest() for i in range(10)))
    args = SimpleNamespace(user_id=uuid4(), operator="operator", reason="bootstrap")
    calls = []
    monkeypatch.setattr(cli, "_require_transfer_mount", lambda: None)
    monkeypatch.setattr(cli, "TRANSFER_DIRECTORY", tmp_path)
    monkeypatch.setattr(cli, "_secret", lambda _: "synthetic passphrase")
    monkeypatch.setattr(cli, "create_recovery_material", lambda _: material)
    monkeypatch.setattr(cli, "_record_recovery_attempt", lambda *a, **k: True)
    monkeypatch.setattr(cli, "_confirm_recovery_email",
                        lambda *a, **k: ("synthetic-confirmation", datetime.now(UTC) + timedelta(minutes=10)))
    monkeypatch.setattr(cli, "_activate_confirmed_material", lambda *a, **k: calls.append("activation") or True)

    def write_file(_material, directory):
        (directory / "synthetic.age").write_bytes(material.ciphertext)
        return "synthetic.age"

    monkeypatch.setattr(cli, "write_encrypted_recovery_file", write_file)
    monkeypatch.setattr("builtins.input", lambda _: f"SAVED {reference}")
    assert cli._issue(args, "test", "operator@example.test", object(), Sender())
    assert calls == ["activation"]
    assert list(tmp_path.iterdir()) == []


def test_recovery_refuses_to_ask_for_code_if_email_confirmation_fails(monkeypatch):
    args = SimpleNamespace(action="recover", user_id=uuid4(), operator="operator",
                           reason="incident-response", reference=None)
    engine = SimpleNamespace(dispose=lambda: None)
    calls = []
    monkeypatch.setattr(cli, "_arguments", lambda: args)
    monkeypatch.setattr(cli, "_configure", lambda: ("test", "operator@example.test", engine, Sender()))
    monkeypatch.setattr("builtins.input", lambda _: f"RECOVER {args.user_id}")
    monkeypatch.setattr(cli, "_record_recovery_attempt", lambda *a, **k: True)
    monkeypatch.setattr(cli, "_confirm_recovery_email", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_record_recovery_failure", lambda *a, **k: calls.append("failure"))
    monkeypatch.setattr(cli, "_secret", lambda _: calls.append("asked for recovery code"))
    assert cli.main() == 1
    assert calls == ["failure"]


def test_transfer_mount_must_be_the_exact_tmpfs_path():
    info = f"31 1 0:27 / {cli.TRANSFER_DIRECTORY} rw,nosuid - tmpfs tmpfs rw\n"
    assert cli._is_tmpfs_mount(info, cli.TRANSFER_DIRECTORY)
    assert not cli._is_tmpfs_mount(info.replace(" - tmpfs ", " - ext4 "), cli.TRANSFER_DIRECTORY)
    assert not cli._is_tmpfs_mount(info.replace(f"{cli.TRANSFER_DIRECTORY} ", "/run "), cli.TRANSFER_DIRECTORY)
