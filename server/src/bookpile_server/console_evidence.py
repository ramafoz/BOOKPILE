"""Client for the fixed, separately installed console evidence socket."""

import json
import socket
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationError


SOCKET_PATH = "/run/bookpile-console-evidence/evidence.sock"
SOCKET_TIMEOUT = 15
RESPONSE_LIMIT = 16384
EventId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]
Revision = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$", min_length=40, max_length=40)]


class EvidenceUnavailable(RuntimeError):
    pass


class NormalizedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_correlation: EventId
    deployment_revision: Revision
    event_class: Literal["health_request", "scanner_probe"]
    event_id: EventId
    health_class: Literal["live", "ready", "other"]
    occurred_at: AwareDatetime
    outcome: Literal["observed"]


class NormalizedList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: Annotated[list[NormalizedEvent], Field(max_length=20)]
    privacy: Literal["normalized_without_client_ip"]
    result_count: Annotated[int, Field(strict=True, ge=0, le=20)]


def exchange(payload: dict[str, str]) -> bytes:
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(SOCKET_TIMEOUT)
            connection.connect(SOCKET_PATH)
            connection.sendall(json.dumps(payload, separators=(",", ":")).encode() + b"\n")
            with connection.makefile("rb") as stream:
                body = stream.readline(RESPONSE_LIMIT + 1)
    except OSError:
        raise EvidenceUnavailable from None
    if not body.endswith(b"\n") or len(body) > RESPONSE_LIMIT:
        raise EvidenceUnavailable
    return body


def list_events(payload: dict[str, str]) -> list[NormalizedEvent]:
    try:
        result = NormalizedList.model_validate_json(exchange({**payload, "operation": "list"}))
    except ValidationError:
        raise EvidenceUnavailable from None
    if len(result.events) != result.result_count or len({event.event_id for event in result.events}) != result.result_count:
        raise EvidenceUnavailable
    return result.events
