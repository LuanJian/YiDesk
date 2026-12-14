"""工单 API 子模块（由 tickets.py 按职责拆出）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy import or_, select

from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_admin

from app.core.config import get_config

from app.models.database import get_db

from app.models.ticket import (
    STATUS_APPROVAL,
    STATUS_CLOSED,
    STATUS_CONFIRM,
    STATUS_LABELS,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_RESOLVED,
    Ticket,
    TicketEvent,
)

from app.models.user import User

from app.schemas.common import (
    AssignIn,
    MergeIn,
    RatingIn,
    SlaSuspendIn,
    TicketCommentIn,
    TicketTransitionIn,
)

from app.services import classify_service, notify_service, ticket_service

from app.api.tickets import _available_actions

router = APIRouter()


@router.post("/{ticket_id}/sla-suspend")

async def sla_suspend(

    ticket_id: int,

    body: SlaSuspendIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        ev = ticket_service.suspend_sla(db, ticket=ticket, actor=user, note=body.note)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    notify_service.notify_transition(db, ticket, ev.content)

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

@router.post("/{ticket_id}/sla-resume")

async def sla_resume(

    ticket_id: int,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        ev = ticket_service.resume_sla(db, ticket=ticket, actor=user)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    notify_service.notify_transition(db, ticket, ev.content)

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

# ---- 工单关注（仅工程师/管理员） ----
