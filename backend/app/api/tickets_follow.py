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


@router.post("/{ticket_id}/follow")

def follow(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        ticket_service.follow_ticket(db, ticket=ticket, actor=user)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=403, detail=exc.message) from exc

    return {"ok": True}

@router.post("/{ticket_id}/unfollow")

def unfollow(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    ticket_service.unfollow_ticket(db, ticket=ticket, actor=user)

    return {"ok": True}
