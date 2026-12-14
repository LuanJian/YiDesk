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


@router.post("/{ticket_id}/comment")

async def comment(

    ticket_id: int,

    body: TicketCommentIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    ev = ticket_service.add_comment(db, ticket=ticket, actor=user, content=body.content)

    # 评论提醒对方

    other_id = ticket.creator_id if user.id == ticket.creator_id else ticket.assignee_id

    if other_id and other_id != user.id:

        other = db.get(User, other_id)

        if other:

            notify_service.enqueue_for_user(

                db, other, ticket_id=ticket.id, kind="status_change",

                title=f"工单 {ticket.no} 有新评论",

                content=f"{user.name or user.username}：{body.content[:200]}",

                url=notify_service.ticket_url(ticket.id),

            )

            await notify_service.flush_async()

    return ev.to_dict()

@router.patch("/{ticket_id}/comments/{event_id}")

async def edit_comment(

    ticket_id: int,

    event_id: int,

    body: TicketCommentIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    """编辑评论：仅评论作者或管理员；编辑后在时间线标注「已修改」。"""

    ev = db.get(TicketEvent, event_id)

    if not ev or ev.ticket_id != ticket_id:

        raise HTTPException(status_code=404, detail="评论不存在")

    if ev.type != TicketEvent.TYPE_COMMENT:

        raise HTTPException(status_code=400, detail="仅评论可以编辑")

    if user.role != "admin" and ev.actor_id != user.id:

        raise HTTPException(status_code=403, detail="只有评论作者或管理员可以编辑")

    content = body.content.strip()

    if not content:

        raise HTTPException(status_code=400, detail="评论内容不能为空")

    ev.content = content[:2000]

    ev.edited = True

    db.commit()

    db.refresh(ev)

    return ev.to_dict()

@router.post("/{ticket_id}/transition")

async def transition(

    ticket_id: int,

    body: TicketTransitionIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    assignee = None

    if body.action == "accept" and ticket.assignee_id and ticket.assignee_id != user.id:

        assignee = db.get(User, ticket.assignee_id)  # 已派单的单子，接单不改处理人

    # 合并源单的流转统一在主工单上操作（随其转出与完结）

    if ticket.merged_into_id:

        root = db.get(Ticket, ticket.merged_into_id)

        raise HTTPException(status_code=400, detail=f"该工单已并入主工单 {root.no if root else ''}，请在主工单上操作（将同步全部关联工单）")

    try:

        ev = ticket_service.apply_transition(db, ticket=ticket, action=body.action, actor=user, note=body.note, solution=body.solution, assignee=assignee)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    notify_service.notify_transition(db, ticket, ev.content)

    # 主工单完结时，全部关联源单一并完结（员工只需处理/评价一次）

    if ev.to_status in (STATUS_RESOLVED, STATUS_CLOSED):

        for m in db.scalars(select(Ticket).where(Ticket.merged_into_id == ticket.id, Ticket.status != STATUS_CLOSED)).all():

            from datetime import datetime as _dt

            m.status = STATUS_CLOSED

            m.closed_at = _dt.now()

            if m.resolved_at is None:

                m.resolved_at = m.closed_at

            db.add(TicketEvent(

                ticket_id=m.id, actor_id=user.id, type=TicketEvent.TYPE_SYSTEM,

                content=f"随主工单 {ticket.no} 完结，同步关闭",

            ))

    # 合并源单不发评价卡——员工只需评价一次（在合并主工单上）

    if ev.to_status == STATUS_RESOLVED and not ticket.merged_into_id:

        notify_service.request_rating(db, ticket)

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

@router.post("/{ticket_id}/assign")

async def assign(

    ticket_id: int,

    body: AssignIn,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = db.get(Ticket, ticket_id)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在")

    # 合并源单不可单独转出——在主工单上转出将同步全部关联工单

    if ticket.merged_into_id:

        root = db.get(Ticket, ticket.merged_into_id)

        raise HTTPException(status_code=400, detail=f"该工单已并入主工单 {root.no if root else ''}，请在主工单上转出（将同步全部关联工单）")

    engineer = db.get(User, body.engineer_id or user.id)

    if not engineer:

        raise HTTPException(status_code=404, detail="工程师不存在")

    try:

        ticket_service.assign_ticket(db, ticket=ticket, actor=user, engineer=engineer, reason=body.reason)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    # 主工单转出时，全部关联源单一并转出给同一工程师

    for m in db.scalars(select(Ticket).where(Ticket.merged_into_id == ticket.id, Ticket.status != STATUS_CLOSED)).all():

        try:

            ticket_service.assign_ticket(db, ticket=m, actor=user, engineer=engineer, reason=f"随主工单 {ticket.no} 一并转出")

        except ticket_service.TransitionError:

            db.rollback()

    notify_service.notify_transition(db, ticket, f"已指派给 {engineer.name or engineer.username}")

    await notify_service.flush_async()

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

@router.get("/{ticket_id}/similar")

def similar_tickets(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    from app.services import v12_service

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    return {"items": v12_service.find_similar_tickets(db, ticket)}

@router.get("/{ticket_id}/knowledge-suggestions")

def knowledge_suggestions(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    from app.services import v12_service

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    return {"items": v12_service.suggest_knowledge(db, ticket)}
