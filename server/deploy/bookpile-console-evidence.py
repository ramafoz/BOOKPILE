#!/usr/bin/env python3
"""Handle one bounded request from the dedicated systemd Unix socket."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
import runpy
import stat
import sys


ACCESS = Path("/usr/local/sbin/bookpile-raw-evidence-access")
REQUEST_LIMIT = 1024
LIST_FIELDS = {"operation", "operator", "incident", "window_start", "window_end"}
REVEAL_FIELDS = LIST_FIELDS | {"event_id", "reason", "authorized_until"}
REVEAL_REASONS = {
    "confirm_attribution": "Confirm attribution of the selected defensive event.",
    "contain_abuse": "Identify the client of the selected event for active abuse containment.",
    "validate_mitigation": "Verify the client of the selected event after a mitigation.",
}


def respond(request, evidence):
    if not isinstance(request, dict) or not all(isinstance(value, str) for value in request.values()):
        raise ValueError("Invalid evidence operation")
    operation = request.get("operation")
    if operation == "list" and set(request) == LIST_FIELDS:
        reason = "Review the normalized events linked to the incident."
        deadline = None
    elif operation == "reveal" and set(request) == REVEAL_FIELDS:
        reason = REVEAL_REASONS[request["reason"]]
        deadline = evidence["parse_time"](request["authorized_until"])
        now = datetime.now(UTC)
        if not now < deadline <= now + timedelta(minutes=5):
            raise ValueError("Recent authorization required")
        if evidence["EVENT_ID"].fullmatch(request["event_id"]) is None:
            raise ValueError("Invalid event identifier")
    else:
        raise ValueError("Invalid evidence operation")
    result = evidence["execute"](
        mode=operation,
        operator=request["operator"],
        incident=request["incident"],
        reason=reason,
        start=evidence["parse_time"](request["window_start"]),
        end=evidence["parse_time"](request["window_end"]),
        key=evidence["_read_key"](evidence["KEY_PATH"]),
        load_events=lambda: evidence["read_events"](evidence["SOURCE"]),
        requested_event_id=request.get("event_id"),
        write_audit=evidence["audit_record"],
        console=True,
    )
    if deadline is None:
        return result
    if datetime.now(UTC) >= deadline:
        raise ValueError("Authorization expired")
    return {"event_id": result["event"]["event_id"], "client_ip": result["event"]["client_ip"]}


def main() -> int:
    try:
        payload = sys.stdin.buffer.readline(REQUEST_LIMIT + 1)
        if len(payload) > REQUEST_LIMIT or not payload.endswith(b"\n"):
            return 1
        details = ACCESS.lstat()
        if os.geteuid() != 0 or details.st_uid != 0 or not stat.S_ISREG(details.st_mode) or details.st_mode & 0o022:
            return 1
        result = respond(json.loads(payload), runpy.run_path(str(ACCESS)))
        sys.stdout.write(json.dumps(result, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except Exception:
        # Errors stay generic even if the source, audit bridge or peer misbehaves.
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
