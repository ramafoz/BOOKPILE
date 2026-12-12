from datetime import UTC, datetime, timedelta
import json
import sys

import pytest

from bookpile_server import console_health


NOW = datetime(2026, 12, 7, tzinfo=UTC)


@pytest.mark.parametrize(("source", "payload", "details"), [
    ("backup", {"healthy": False, "latest_backup_id": "private", "age_seconds": 90000},
     {"status": "attention", "age_seconds": 90000}),
    ("backup", {"healthy": True, "age_seconds": -120},
     {"status": "ready", "age_seconds": -120}),
    ("email", {"checks": {"email_outbox": "ready"}, "counters": {
        "email_failed": 0, "email_overdue": 0, "account_deletions_overdue": 3,
    }}, {"status": "ready", "failed": 0, "overdue": 0}),
    ("deep", {"checks": {"private_objects": "attention"}, "counters": {
        "private_objects_expected": 4, "private_objects_stored": 3,
        "private_objects_missing": 1, "private_objects_orphaned": 0,
        "private_objects_mismatched": 1,
    }, "object_keys": ["private"]},
     {"status": "attention", "expected": 4, "stored": 3, "missing": 1, "orphaned": 0, "mismatched": 1}),
])
def test_host_report_round_trip_and_exact_expiry(tmp_path, source, payload, details):
    console_health.publish_report(tmp_path, source, json.dumps(payload).encode(), NOW)
    report_file = tmp_path / f"{source}.json"
    assert list(tmp_path.iterdir()) == [report_file]
    assert json.loads(report_file.read_bytes()) == {"checked_at": NOW.isoformat(), **details}
    assert console_health.read_report(tmp_path, source, NOW) == {
        "checked_at": NOW.isoformat(), "state": "current", **details,
    }
    expired = NOW + timedelta(minutes=console_health.REPORT_LIFETIMES[source])
    assert console_health.read_report(tmp_path, source, expired) == {
        "checked_at": NOW.isoformat(), "state": "stale",
    }


def test_d5_keeps_only_fixed_window_counts(tmp_path):
    metrics = {name: {"total": 0, "groups": []} for name in console_health.METRICS}
    metrics["admin_step_up_rejected"]["total"] = 9
    metrics["http_503"] = {"total": 13, "groups": [
        {"scope": "readiness_database", "revision": "a" * 40, "count": 2},
        {"scope": "readiness_database", "revision": "b" * 40, "count": 4},
        {"scope": "/non-readiness-route", "count": 7},
    ]}
    payload = {
        "privacy": "aggregate_only", "generated_at": NOW.isoformat(), "window_minutes": 15, "metrics": metrics,
    }
    console_health.publish_report(tmp_path, "d5", json.dumps(payload).encode(), NOW + timedelta(seconds=2))
    report = console_health.read_report(tmp_path, "d5", NOW)
    assert set(report) == {"checked_at", "state", "window_minutes", "totals", "readiness_503"}
    assert report["checked_at"] == NOW.isoformat()
    assert report["state"] == "current"
    assert report["totals"] == {name: value["total"] for name, value in metrics.items()}
    assert report["readiness_503"] == {
        "readiness_database": 6, "readiness_private_objects": 0,
        "readiness_database_private_objects": 0, "readiness_legacy_unknown": 0,
    }


@pytest.mark.parametrize("content", [
    b"{" * 5000, b"[]", b'{"checked_at":"2026-12-08T00:00:00+00:00"}',
    b'{"checked_at":"2026-12-07T00:00:00+00:00","status":"ready","age_seconds":true}',
])
def test_invalid_reports_are_unavailable(tmp_path, content):
    (tmp_path / "backup.json").write_bytes(content)
    assert console_health.read_report(tmp_path, "backup", NOW) == {"checked_at": None, "state": "missing"}


def test_wrapper_preserves_check_output_and_exit_status(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.setattr(console_health, "REPORT_DIRECTORY", tmp_path)
    payload = '{"healthy": false, "age_seconds": null}'
    monkeypatch.setattr(sys, "argv", [
        "publisher", "backup", sys.executable, "-c", f"print({payload!r}); raise SystemExit(1)",
    ])
    assert console_health.main() == 1
    assert capsysbinary.readouterr().out.strip() == payload.encode()
    assert console_health.read_report(tmp_path, "backup", datetime.now(UTC))["status"] == "attention"
