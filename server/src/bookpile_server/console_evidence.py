"""Client for the fixed, separately installed console evidence socket."""

import json
from datetime import datetime
from ipaddress import ip_address
import socket
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationError


SOCKET_PATH = "/run/bookpile-console-evidence/evidence.sock"
SOCKET_TIMEOUT = 15
RESPONSE_LIMIT = 16384
EventId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]
Revision = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$", min_length=40, max_length=40)]
RevealReason = Literal["confirm_attribution", "contain_abuse", "validate_mitigation"]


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


class RevealedAddress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: EventId
    client_ip: Annotated[str, StringConstraints(min_length=2, max_length=45)]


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


def reveal_address(context: dict[str, str], event_id: str, reason: RevealReason, authorized_until: datetime) -> str:
    try:
        result = RevealedAddress.model_validate_json(exchange({
            **context, "operation": "reveal", "event_id": event_id,
            "reason": reason, "authorized_until": authorized_until.isoformat(),
        }))
        if result.event_id != event_id or "%" in result.client_ip:
            raise EvidenceUnavailable
        return str(ip_address(result.client_ip))
    except ValueError:
        raise EvidenceUnavailable from None
