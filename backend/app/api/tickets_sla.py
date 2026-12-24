"""工单 API 子模块（由 tickets.py 按职责拆出）：SLA 挂起 / 恢复。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.orm import Session

from app.core.deps import get_current_user

from app.models.database import get_db

from app.models.user import User

from app.schemas.common import SlaSuspendIn, WaitingIn

from app.services import notify_service, ticket_service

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

@router.post("/{ticket_id}/waiting")

async def mark_waiting(

    ticket_id: int,

    body: WaitingIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    """标记「等待外部输入」（等厂商/等客户/等审批）：自动挂起 SLA，恢复时按剩余时间顺延。"""

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    if body.reason not in ticket_service.WAITING_REASONS:

        raise HTTPException(status_code=400, detail="reason 必须是 vendor/customer/approval/other")

    try:

        ev = ticket_service.mark_waiting(db, ticket=ticket, actor=user, reason=body.reason, note=body.note)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    notify_service.notify_transition(db, ticket, ev.content)

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

@router.post("/{ticket_id}/waiting-clear")

async def clear_waiting(

    ticket_id: int,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    """外部输入到位：结束等待状态并恢复 SLA 计时。"""

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        ev = ticket_service.clear_waiting(db, ticket=ticket, actor=user)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    notify_service.notify_transition(db, ticket, ev.content)

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

# ---- 工单关注（仅工程师/管理员） ----
