from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys

import pytest
from sqlalchemy.orm import Session

from bookpile_server.defensive_metrics import aggregate_lease_conflicts, aggregate_step_up_rejections
from bookpile_server.models import SecurityEvent


REVISION = "a" * 40
SECOND_REVISION = "b" * 40


@pytest.mark.parametrize("invalid", [{}, {"deployment_revision": "invalid"}, {"deployment_revision": 12345678}])
def test_step_up_window_and_revision_privacy(session: Session, invalid) -> None:
    now = datetime.now(UTC)
    window = timedelta(minutes=15)
    tick = timedelta(microseconds=1)
    for age, revision in [
        (window + tick, REVISION), (window, REVISION), (tick, REVISION),
        (timedelta(seconds=1), SECOND_REVISION), (timedelta(), REVISION), (-tick, REVISION),
    ]:
        session.add(SecurityEvent(
            event_type="admin_step_up_rejected", occurred_at=now - age,
            details={"deployment_revision": revision, "private": "must-not-escape"},
        ))
    session.add(SecurityEvent(event_type="login_failed", occurred_at=now - tick, details={}))
    session.commit()
    assert aggregate_step_up_rejections(session, window=window, now=now) == {
        "groups": [{"revision": REVISION, "count": 2}, {"revision": SECOND_REVISION, "count": 1}],
        "total": 3,
    }
    session.add(SecurityEvent(
        event_type="admin_step_up_rejected", occurred_at=now - tick,
        details=invalid,
    ))
    session.commit()
    with pytest.raises(ValueError, match="Invalid step-up"):
        aggregate_step_up_rejections(session, window=window, now=now)


def test_metric_collector_has_a_bounded_systemd_schedule() -> None:
    systemd = Path(__file__).resolve().parents[1] / "deploy" / "systemd"
    service = (systemd / "bookpile-defensive-metrics.service.example").read_text()
    timer = (systemd / "bookpile-defensive-metrics.timer.example").read_text()

    assert "/usr/local/sbin/bookpile-defensive-metrics" in service
    assert "/usr/local/sbin/bookpile-defensive-alerts" in service
    assert "pipefail" in service
    assert "--window-minutes 15" in service
    assert "TimeoutStartSec=2m" in service
    assert "OnCalendar=*:4/15" in timer
    assert "Persistent=true" in timer


def test_database_aggregate_contains_only_safe_labels_and_counts(
    session: Session,
) -> None:
    now = datetime.now(UTC)
    session.add_all(
        (
            SecurityEvent(
                event_type="operation_lease_blocked",
                occurred_at=now - timedelta(minutes=1),
                ip_address="192.0.2.5",
                details={
                    "scope": "portable_export_library",
                    "deployment_revision": REVISION,
                    "private": "must-not-escape",
                },
            ),
            SecurityEvent(
                event_type="operation_lease_blocked",
                occurred_at=now - timedelta(minutes=1),
                details={"scope": "unsafe scope", "deployment_revision": REVISION},
            ),
            SecurityEvent(
                event_type="operation_lease_observed",
                occurred_at=now - timedelta(hours=2),
                details={
                    "scope": "portable_export_user",
                    "deployment_revision": REVISION,
                },
            ),
        )
    )
    session.commit()

    result = aggregate_lease_conflicts(
        session, window=timedelta(minutes=15), now=now
    )

    assert result["total"] == 1
    assert result["groups"] == [
        {
            "count": 1,
            "event_type": "operation_lease_blocked",
            "policy": "operation_lease",
            "revision": REVISION,
            "scope": "portable_export_library",
        }
    ]
    serialized = json.dumps(result)
    assert "192.0.2.5" not in serialized
    assert "must-not-escape" not in serialized


def test_host_collector_aggregates_without_emitting_identity_or_content(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC).timestamp()
    api_fixture = tmp_path / "api.jsonl"
    edge_fixture = tmp_path / "edge.jsonl"
    database_fixture = tmp_path / "database.json"
    api_events = [
        {
            "event": "http_request",
            "route": "/api/v1/books/{book_id}",
            "status": status,
            "client_key": client,
            "deployment_revision": REVISION,
            "private": "secret-title",
        }
        for status, client in (
            (429, "1" * 16),
            (503, "1" * 16),
            (500, "2" * 16),
        )
    ]
    api_events.append(
        {
            "event": "http_request",
            "schema_version": 2,
            "route": "/health/ready",
            "status": 503,
            "client_key": "5" * 16,
            "deployment_revision": REVISION,
            "failed_check": "private_objects",
            "private": "S3 endpoint and exception must not escape",
        }
    )
    api_events.extend(
        {
            "event": "http_request",
            "route": "/api/v1/books/{book_id}",
            "status": 422,
            "client_key": "3" * 16,
            "deployment_revision": revision,
            "private": "secret-title",
        }
        for revision in (REVISION,) * 3 + (SECOND_REVISION,) * 3
    )
    api_events.extend(
        {
            "event": "http_request",
            "route": "/api/v1/books/{book_id}",
            "status": 422,
            "client_key": "4" * 16,
            "deployment_revision": revision,
        }
        for revision in (REVISION,) * 2 + (SECOND_REVISION,) * 2
    )
    api_fixture.write_text(
        "\n".join(json.dumps(event) for event in api_events), encoding="utf-8"
    )
    edge_fixture.write_text(
        "\n".join(
            (
                json.dumps(
                    {
                        "ts": now,
                        "event_class": "scanner_probe",
                        "policy_scope": "scanner_probe",
                        "deployment_revision": REVISION,
                        "request": {"remote_ip": "192.0.2.9"},
                    }
                ),
                json.dumps(
                    {
                        "ts": now,
                        "event_class": "temporary_ban",
                        "policy_scope": "edge_temporary_ban",
                        "deployment_revision": REVISION,
                    }
                ),
            )
        ),
        encoding="utf-8",
    )
    database_fixture.write_text(
        json.dumps(
            {
                "groups": [
                    {
                        "count": 2,
                        "event_type": "operation_lease_blocked",
                        "policy": "operation_lease",
                        "revision": REVISION,
                        "scope": "portable_export_library",
                    }
                ],
                "metric": "lease_conflicts",
                "total": 2,
                "window_seconds": 900,
                "admin_step_up_rejected": {
                    "groups": [{"count": 5, "revision": REVISION}], "total": 5,
                },
            }
        ),
        encoding="utf-8",
    )
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "collect-defensive-metrics.py"
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            "--api-fixture",
            str(api_fixture),
            "--edge-fixture",
            str(edge_fixture),
            "--database-fixture",
            str(database_fixture),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(completed.stdout)

    assert payload["metrics"]["http_429"]["total"] == 1
    assert payload["metrics"]["http_503"] == {
        "groups": [
            {
                "count": 1,
                "revision": REVISION,
                "scope": "/api/v1/books/{book_id}",
            },
            {
                "count": 1,
                "revision": REVISION,
                "scope": "readiness_private_objects",
            },
        ],
        "policy": "application_http",
        "total": 2,
    }
    assert payload["metrics"]["http_5xx"]["total"] == 3
    validation_metric = payload["metrics"]["repeated_validation_failures"]
    assert validation_metric["total"] == 6
    assert validation_metric["groups"] == [
        {
            "count": 3,
            "repeated_clients": 1,
            "revision": REVISION,
            "scope": "/api/v1/books/{book_id}",
        },
        {
            "count": 3,
            "repeated_clients": 1,
            "revision": SECOND_REVISION,
            "scope": "/api/v1/books/{book_id}",
        },
    ]
    assert payload["metrics"]["scanner_probes"]["total"] == 1
    assert payload["metrics"]["temporary_bans"]["total"] == 1
    assert payload["metrics"]["lease_conflicts"]["total"] == 2
    assert payload["metrics"]["admin_step_up_rejected"] == {
        "groups": [{"count": 5, "revision": REVISION, "scope": "admin_panel"}],
        "total": 5, "policy": "admin_step_up",
    }
    serialized = completed.stdout
    for forbidden in (
        "1" * 16,
        "3" * 16,
        "4" * 16,
        "5" * 16,
        "192.0.2.9",
        "secret-title",
        "S3 endpoint and exception must not escape",
        "remote_ip",
    ):
        assert forbidden not in serialized


def test_host_collector_fails_closed_on_invalid_source(tmp_path: Path) -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "collect-defensive-metrics.py"
    )
    api_fixture = tmp_path / "api.jsonl"
    edge_fixture = tmp_path / "edge.jsonl"
    database_fixture = tmp_path / "database.json"
    api_fixture.write_text("ordinary startup message\n", encoding="utf-8")
    edge_fixture.write_text("", encoding="utf-8")
    database_fixture.write_text(
        json.dumps(
            {
                "groups": [],
                "metric": "lease_conflicts",
                "total": 0,
                "window_seconds": 900,
                "admin_step_up_rejected": {"groups": [], "total": 0},
            }
        ),
        encoding="utf-8",
    )
    command = [
        sys.executable,
        str(script),
        "--api-fixture",
        str(api_fixture),
        "--edge-fixture",
        str(edge_fixture),
        "--database-fixture",
        str(database_fixture),
    ]

    missing_api = subprocess.run(command, capture_output=True, text=True)
    assert missing_api.returncode == 1
    assert missing_api.stdout == ""
    assert "SourceValidationError" in missing_api.stderr

    api_fixture.write_text(
        json.dumps(
            {
                "event": "http_request",
                "route": "/health/live",
                "status": 200,
                "client_key": "a" * 16,
                "deployment_revision": REVISION,
            }
        ),
        encoding="utf-8",
    )
    database_fixture.write_text("{}", encoding="utf-8")

    invalid_database = subprocess.run(command, capture_output=True, text=True)
    assert invalid_database.returncode == 1
    assert invalid_database.stdout == ""
    assert "SourceValidationError" in invalid_database.stderr

    database_fixture.write_text(
        json.dumps(
            {
                "groups": [],
                "metric": "lease_conflicts",
                "total": 0,
                "window_seconds": 900,
                "admin_step_up_rejected": {"groups": [], "total": 0},
            }
        ),
        encoding="utf-8",
    )
    edge_fixture.write_text("not-json", encoding="utf-8")

    malformed_edge = subprocess.run(command, capture_output=True, text=True)
    assert malformed_edge.returncode == 1
    assert malformed_edge.stdout == ""
    assert "SourceValidationError" in malformed_edge.stderr

    edge_fixture.write_text("", encoding="utf-8")
    api_fixture.write_text(
        json.dumps(
            {
                "event": "http_request",
                "schema_version": 2,
                "route": "/health/ready",
                "status": 503,
                "client_key": "a" * 16,
                "deployment_revision": REVISION,
            }
        ),
        encoding="utf-8",
    )
    missing_readiness_label = subprocess.run(
        command, capture_output=True, text=True
    )
    assert missing_readiness_label.returncode == 1
    assert missing_readiness_label.stdout == ""
    assert "SourceValidationError" in missing_readiness_label.stderr

    invalid_label_events = (
        {
            "event": "http_request",
            "schema_version": 2,
            "route": "/health/ready",
            "status": 503,
            "client_key": "a" * 16,
            "deployment_revision": REVISION,
            "failed_check": "storage_endpoint_secret",
        },
        {
            "event": "http_request",
            "schema_version": 2,
            "route": "/api/v1/books",
            "status": 503,
            "client_key": "a" * 16,
            "deployment_revision": REVISION,
            "failed_check": "database",
        },
        {
            "event": "http_request",
            "schema_version": 3,
            "route": "/health/live",
            "status": 200,
            "client_key": "a" * 16,
            "deployment_revision": REVISION,
        },
        {
            "event": "http_request",
            "schema_version": 2,
            "route": "/health/ready",
            "status": 200,
            "client_key": "a" * 16,
            "deployment_revision": REVISION,
            "failed_check": "database",
        },
    )
    for invalid_event in invalid_label_events:
        api_fixture.write_text(json.dumps(invalid_event), encoding="utf-8")
        invalid_label = subprocess.run(command, capture_output=True, text=True)
        assert invalid_label.returncode == 1
        assert invalid_label.stdout == ""
        assert "SourceValidationError" in invalid_label.stderr

    legacy_event = {
        "event": "http_request",
        "route": "/health/ready",
        "status": 503,
        "client_key": "a" * 16,
        "deployment_revision": REVISION,
    }
    api_fixture.write_text(json.dumps(legacy_event), encoding="utf-8")
    legacy = subprocess.run(command, check=True, capture_output=True, text=True)
    legacy_metric = json.loads(legacy.stdout)["metrics"]["http_503"]
    assert legacy_metric["groups"] == [
        {
            "count": 1,
            "revision": REVISION,
            "scope": "readiness_legacy_unknown",
        }
    ]


def test_host_collector_rejects_missing_but_allows_quiet_caddy_log(
    tmp_path: Path,
) -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "collect-defensive-metrics.py"
    )
    api_fixture = tmp_path / "api.jsonl"
    database_fixture = tmp_path / "database.json"
    edge_root = tmp_path / "caddy-data"
    edge_root.mkdir()
    api_fixture.write_text(
        json.dumps(
            {
                "event": "http_request",
                "route": "/health/live",
                "status": 200,
                "client_key": "1" * 16,
                "deployment_revision": REVISION,
            }
        ),
        encoding="utf-8",
    )
    database_fixture.write_text(
        json.dumps(
            {
                "groups": [],
                "metric": "lease_conflicts",
                "total": 0,
                "window_seconds": 900,
                "admin_step_up_rejected": {"groups": [], "total": 0},
            }
        ),
        encoding="utf-8",
    )
    command = [
        sys.executable,
        str(script),
        "--api-fixture",
        str(api_fixture),
        "--edge-root",
        str(edge_root),
        "--database-fixture",
        str(database_fixture),
    ]

    missing = subprocess.run(command, capture_output=True, text=True)
    assert missing.returncode == 1
    assert missing.stdout == ""
    assert "SourceValidationError" in missing.stderr

    (edge_root / "access.log").write_text("", encoding="utf-8")
    quiet = subprocess.run(command, check=True, capture_output=True, text=True)
    metrics = json.loads(quiet.stdout)["metrics"]

    assert metrics["scanner_probes"]["total"] == 0
    assert metrics["temporary_bans"]["total"] == 0
    assert metrics["admin_step_up_rejected"]["total"] == 0

    source = json.loads(database_fixture.read_text())
    del source["admin_step_up_rejected"]
    for bad in [
        None, {"groups": [], "total": False}, {"groups": [], "total": 1},
        {"groups": [{"count": True, "revision": REVISION}], "total": 1},
        {"groups": [{"count": 1, "revision": "unknown"}], "total": 1},
        {"groups": [{"count": 1, "revision": REVISION, "user_id": "private"}], "total": 1},
    ]:
        if bad is not None:
            source["admin_step_up_rejected"] = bad
        database_fixture.write_text(json.dumps(source), encoding="utf-8")
        failed = subprocess.run(command, capture_output=True, text=True)
        assert failed.returncode == 1
        assert not failed.stdout
        assert "private" not in failed.stderr
