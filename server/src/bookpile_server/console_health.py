"""Fixed, aggregate-only reports shared by the host publisher and the API."""

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile


REPORT_DIRECTORY = Path("/var/lib/bookpile/console-health")
REPORT_LIFETIMES = {"backup": 35, "email": 35, "deep": 27 * 60, "d5": 35}
METRICS = (
    "http_429", "http_503", "lease_conflicts", "admin_step_up_rejected", "scanner_probes",
    "temporary_bans", "repeated_validation_failures", "http_5xx",
)
READINESS_SCOPES = (
    "readiness_database", "readiness_private_objects",
    "readiness_database_private_objects", "readiness_legacy_unknown",
)
DEEP_COUNTS = ("expected", "stored", "missing", "orphaned", "mismatched")


def count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise ValueError("Invalid report count")
    return value


def backup_age(value: object) -> int | None:
    if value is not None and (type(value) is not int or abs(value) > 2**53 - 1):
        raise ValueError("Invalid backup age")
    return value


def checked_status(value: object) -> str:
    if value not in ("ready", "attention"):
        raise ValueError("Invalid check status")
    return value


def report_time(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() != timedelta(0):
        raise ValueError("Expected UTC report time")
    return timestamp


def project_report(source: str, payload: dict, now: datetime) -> dict:
    if source == "backup":
        if type(payload["healthy"]) is not bool:
            raise ValueError("Invalid backup check")
        details = {
            "status": "ready" if payload["healthy"] else "attention",
            "age_seconds": backup_age(payload["age_seconds"]),
        }
    elif source == "email":
        details = {
            "status": checked_status(payload["checks"]["email_outbox"]),
            "failed": count(payload["counters"]["email_failed"]),
            "overdue": count(payload["counters"]["email_overdue"]),
        }
    elif source == "deep":
        details = {
            "status": checked_status(payload["checks"]["private_objects"]),
            **{name: count(payload["counters"][f"private_objects_{name}"]) for name in DEEP_COUNTS},
        }
    else:
        if payload["privacy"] != "aggregate_only" or payload["window_minutes"] != 15:
            raise ValueError("Unexpected D5 collection window")
        now = report_time(payload["generated_at"])
        metrics = payload["metrics"]
        totals = {name: count(metrics[name]["total"]) for name in METRICS}
        readiness = dict.fromkeys(READINESS_SCOPES, 0)
        for group in metrics["http_503"]["groups"]:
            scope = group["scope"]
            if scope in readiness:
                readiness[scope] += count(group["count"])
        if sum(readiness.values()) > totals["http_503"]:
            raise ValueError("Inconsistent readiness totals")
        details = {"window_minutes": 15, "totals": totals, "readiness_503": readiness}
    return {"checked_at": now.isoformat(), **details}


def read_report(directory: Path, source: str, now: datetime) -> dict:
    try:
        with (directory / f"{source}.json").open("rb") as stream:
            data = stream.read(4097)
        if len(data) > 4096:
            raise ValueError("Oversized console report")
        stored = json.loads(data)
        checked_at = report_time(stored["checked_at"])
        if checked_at > now:
            raise ValueError("Report is dated in the future")
        if now - checked_at >= timedelta(minutes=REPORT_LIFETIMES[source]):
            return {"state": "stale", "checked_at": checked_at.isoformat()}

        # Rebuild the response from fixed fields even if a report file has
        # extra fields or was produced by a different version of the publisher.
        if source == "d5":
            if stored["window_minutes"] != 15:
                raise ValueError("Unexpected D5 collection window")
            totals = {name: count(stored["totals"][name]) for name in METRICS}
            readiness = {name: count(stored["readiness_503"][name]) for name in READINESS_SCOPES}
            if sum(readiness.values()) > totals["http_503"]:
                raise ValueError("Inconsistent readiness totals")
            details = {"window_minutes": 15, "totals": totals, "readiness_503": readiness}
        else:
            details = {"status": checked_status(stored["status"])}
            if source == "backup":
                details["age_seconds"] = backup_age(stored["age_seconds"])
            else:
                fields = ("failed", "overdue") if source == "email" else DEEP_COUNTS
                details.update({name: count(stored[name]) for name in fields})
        return {"state": "current", "checked_at": checked_at.isoformat(), **details}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {"state": "missing", "checked_at": None}


def publish_report(directory: Path, source: str, output: bytes, now: datetime) -> None:
    report = project_report(source, json.loads(output), now)
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(report, stream)
        temporary.chmod(0o644)
        temporary.replace(directory / f"{source}.json")
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish selected fields from an existing check")
    parser.add_argument("source", choices=REPORT_LIFETIMES)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    result = subprocess.run(args.command, stdout=subprocess.PIPE, check=False)
    # The original output and exit status stay available to systemd or the D5
    # alert evaluator. Publication errors must not change alert behaviour.
    sys.stdout.buffer.write(result.stdout)
    sys.stdout.buffer.flush()
    if result.returncode == 0 or (args.source != "d5" and result.returncode == 1):
        try:
            publish_report(REPORT_DIRECTORY, args.source, result.stdout, datetime.now(UTC))
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            print("Console health report could not be published", file=sys.stderr)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
