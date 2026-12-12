from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from ... import console_evidence
from ...config import get_settings
from ...models import AdminSecurityCase, AdminSecurityCaseEvent, SecurityEvent
from ...services.auth import utc_value
from ..dependencies import SessionDependency
from .admin_access import (
    AdminSession, AdminStepUp, limit_attempt, read_admin_json, require_admin_origin,
    session_deadline, step_up_deadline,
)


RETENTION = timedelta(days=14)
PAGE_SIZE = 20


def require_enabled() -> None:
    if not get_settings().admin_security_cases_enabled:
        raise HTTPException(404)


router = APIRouter(
    prefix="/admin/security-cases", tags=["platform security cases"],
    dependencies=[Depends(require_admin_origin), Depends(require_enabled)],
)


class CaseFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "closed"]


class CaseSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: UUID


class CaseWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    window_start: AwareDatetime
    window_end: AwareDatetime


class RevealSelection(CaseSelection):
    event_id: console_evidence.EventId
    reason: console_evidence.RevealReason


async def read_payload[T: BaseModel](request: Request, model: type[T]) -> T:
    try:
        return model.model_validate(await read_admin_json(request, "security case request"))
    except ValidationError:
        raise HTTPException(400, "Invalid security case request") from None


def case_reference(case_id: UUID) -> str:
    return f"INC-{str(case_id).upper()}"


def case_summary(case: AdminSecurityCase) -> dict:
    return {
        "id": case.id, "reference": case_reference(case.id),
        "opened_at": utc_value(case.opened_at),
        "closed_at": utc_value(case.closed_at) if case.closed_at else None,
        "window_start": utc_value(case.window_start), "window_end": utc_value(case.window_end),
    }


def open_case(session: SessionDependency, case_id: UUID) -> AdminSecurityCase:
    # Use the same transaction lock as closure, through the broker response.
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"security-case:{case_id}"},
        )
    case = session.get(AdminSecurityCase, case_id)
    if case is None or case.closed_at is not None or utc_value(case.window_start) <= datetime.now(UTC) - RETENTION:
        raise HTTPException(409, "Open security case required")
    return case


def broker_context(access: AdminSession, case: AdminSecurityCase) -> dict[str, str]:
    return {
        "operator": str(access.user_id), "incident": case_reference(case.id),
        "window_start": utc_value(case.window_start).isoformat(),
        "window_end": utc_value(case.window_end).isoformat(),
    }


def change_case(session: SessionDependency, access: AdminSession, case_id: UUID,
                window: CaseWindow | None = None) -> None:
    try:
        result = session.scalar(
            text("SELECT platform_actions.change_security_case(:operator, :id, :deadline, :start, :end)"),
            {"operator": access.user_id, "id": case_id, "deadline": session_deadline(access),
             "start": window.window_start if window else None, "end": window.window_end if window else None},
        )
        if result == "saved":
            session.commit()
            return
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Security case is unavailable") from None
    if result == "expired":
        raise HTTPException(401, "Platform session required")
    if result == "invalid":
        raise HTTPException(400, "Choose a retained window of up to 15 minutes")
    raise HTTPException(409, "Open security case required")


@router.post("/query")
async def query_cases(request: Request, _access: AdminSession, session: SessionDependency) -> dict:
    selection = await read_payload(request, CaseFilter)
    open_filter = AdminSecurityCase.closed_at.is_(None) if selection.status == "open" else AdminSecurityCase.closed_at.is_not(None)
    records = list(session.scalars(
        select(AdminSecurityCase)
        .where(open_filter, AdminSecurityCase.window_start > datetime.now(UTC) - RETENTION)
        .order_by(AdminSecurityCase.opened_at.desc(), AdminSecurityCase.id)
        .limit(PAGE_SIZE + 1)
    ))
    return {"cases": [case_summary(case) for case in records[:PAGE_SIZE]], "truncated": len(records) > PAGE_SIZE}


@router.post("/open", status_code=201, dependencies=[Depends(limit_attempt)], name="admin_open_security_case")
async def create_case(request: Request, access: AdminSession, session: SessionDependency) -> dict:
    window = await read_payload(request, CaseWindow)
    case_id = uuid4()
    await run_in_threadpool(change_case, session, access, case_id, window)
    return {"case_id": case_id}


@router.post("/close", status_code=204, dependencies=[Depends(limit_attempt)], name="admin_close_security_case")
async def close_case(request: Request, access: AdminSession, session: SessionDependency) -> None:
    selection = await read_payload(request, CaseSelection)
    await run_in_threadpool(change_case, session, access, selection.case_id)


def load_case_events(selection: CaseSelection, access: AdminSession, session: SessionDependency) -> dict:
    case = open_case(session, selection.case_id)
    try:
        events = console_evidence.list_events(broker_context(access, case))
        deadline = session_deadline(access)
        if deadline is None or datetime.now(UTC) >= deadline:
            raise HTTPException(401, "Platform session required")
        if any(not utc_value(case.window_start) <= event.occurred_at < utc_value(case.window_end) for event in events):
            raise console_evidence.EvidenceUnavailable
        # Count the full stored interval independently of the broker's page limit.
        rejected = session.execute(
            select(func.count()).select_from(SecurityEvent).where(
                SecurityEvent.event_type == "admin_step_up_rejected",
                SecurityEvent.occurred_at >= case.window_start,
                SecurityEvent.occurred_at < case.window_end,
            )
        ).scalar_one()
        linked = set(session.scalars(select(AdminSecurityCaseEvent.event_id).where(
            AdminSecurityCaseEvent.case_id == case.id
        )))
        session.add_all(AdminSecurityCaseEvent(case_id=case.id, event_id=event.event_id)
                        for event in events if event.event_id not in linked)
        session.commit()
    except (console_evidence.EvidenceUnavailable, SQLAlchemyError):
        session.rollback()
        raise HTTPException(503, "Normalized evidence is unavailable") from None
    return {"events": events, "admin_step_up_rejected": rejected}


@router.post("/events", dependencies=[Depends(limit_attempt)], name="admin_list_security_case_events")
async def query_events(request: Request, access: AdminSession, session: SessionDependency) -> dict:
    selection = await read_payload(request, CaseSelection)
    return await run_in_threadpool(load_case_events, selection, access, session)


def require_reveal_enabled() -> None:
    if not get_settings().admin_security_ip_reveal_enabled:
        raise HTTPException(404)


def reveal_case_address(selection: RevealSelection, access: AdminStepUp, session: SessionDependency) -> dict:
    case = open_case(session, selection.case_id)
    if session.get(AdminSecurityCaseEvent, (case.id, selection.event_id)) is None:
        raise HTTPException(409, "Event is unavailable for this security case")
    deadline = step_up_deadline(access)
    if deadline is None or datetime.now(UTC) >= deadline:
        raise HTTPException(403, "Recent WebAuthn reverification required")

    # A successful assertion authorizes one broker call. Persist its
    # consumption even when the host refuses the attempt.
    access.step_up_verified_at = None
    try:
        session.flush()
        try:
            address = console_evidence.reveal_address(
                broker_context(access, case), selection.event_id, selection.reason, deadline,
            )
        except console_evidence.EvidenceUnavailable:
            raise HTTPException(503, "Client address is unavailable") from None
        finally:
            session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Client address is unavailable") from None
    if datetime.now(UTC) >= deadline:
        raise HTTPException(403, "Recent WebAuthn reverification required")
    return {"client_ip": address}


@router.post("/reveal", dependencies=[Depends(require_reveal_enabled), Depends(limit_attempt)],
             name="admin_reveal_security_case_client_ip")
async def reveal_event(request: Request, access: AdminStepUp, session: SessionDependency) -> dict:
    selection = await read_payload(request, RevealSelection)
    return await run_in_threadpool(reveal_case_address, selection, access, session)
