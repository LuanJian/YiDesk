"""工单 API 子模块（由 tickets.py 按职责拆出）：关注 / 取消关注。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.core.deps import get_current_user

from app.models.database import get_db

from app.models.user import User

from app.services import ticket_service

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
