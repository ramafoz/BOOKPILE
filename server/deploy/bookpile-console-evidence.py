#!/usr/bin/env python3
"""Handle one bounded request from the dedicated systemd Unix socket."""

import json
import os
from pathlib import Path
import runpy
import stat
import sys


ACCESS = Path("/usr/local/sbin/bookpile-raw-evidence-access")
REQUEST_LIMIT = 1024
LIST_FIELDS = {"operation", "operator", "incident", "window_start", "window_end"}


def respond(request, evidence):
    if not isinstance(request, dict) or set(request) != LIST_FIELDS or request["operation"] != "list":
        raise ValueError("Invalid evidence operation")
    if not all(isinstance(value, str) for value in request.values()):
        raise ValueError("Invalid evidence request")
    return evidence["execute"](
        mode="list",
        operator=request["operator"],
        incident=request["incident"],
        reason="Review the normalized events linked to the incident.",
        start=evidence["parse_time"](request["window_start"]),
        end=evidence["parse_time"](request["window_end"]),
        key=evidence["_read_key"](evidence["KEY_PATH"]),
        load_events=lambda: evidence["read_events"](evidence["SOURCE"]),
        requested_event_id=None,
        write_audit=evidence["audit_record"],
        console=True,
    )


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
