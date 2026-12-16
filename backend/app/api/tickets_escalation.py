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


@router.post("/{ticket_id}/escalate")

async def escalate(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    """员工加急：推送处理人；处理人排队 >2 单时广播其他工程师（可一键转办）。"""

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        result = ticket_service.escalate_ticket(db, ticket=ticket, actor=user)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    d = ticket.to_dict()

    d["queue_ahead"] = result["queue_ahead"]

    d["broadcast"] = result["broadcast"]

    # ① 推送当前处理人

    if ticket.assignee_id:

        assignee = db.get(User, ticket.assignee_id)

        if assignee:

            notify_service.enqueue_for_user(

                db, assignee, ticket_id=ticket.id, kind="urgent",

                title=f"加急提醒 {ticket.no}",

                content=f"员工对工单「{ticket.title}」发起加急，请尽快处理。",

                url=notify_service.ticket_url(ticket.id),

            )

    # ② 排队 >2 单（或未指派）→ 广播其他工程师（可转办认领）

    if result["broadcast"]:

        targets = ticket_service.broadcast_targets(db, ticket, exclude_actor=user)

        notify_service.enqueue_for_users(

            db, targets, ticket_id=ticket.id, kind="urgent",

            title=f"加急工单可转办 {ticket.no}",

            content=f"工单「{ticket.title}」被员工加急，处理人当前排队较多，可在工单台一键转办认领。",

            url=notify_service.ticket_url(ticket.id),

        )

    await notify_service.flush_async()

    return d

@router.post("/{ticket_id}/claim")

def claim_urgent(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    """一键认领：加急工单转办 或 接单广场（未指派）工单认领到自己名下。"""

    if user.role not in ("admin", "engineer"):

        raise HTTPException(status_code=403, detail="仅工程师/管理员可以认领")

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    if not ticket.is_open:

        raise HTTPException(status_code=400, detail="工单已结束")

    if ticket.assignee_id == user.id:

        raise HTTPException(status_code=400, detail="该工单已在您名下")

    is_pool = ticket.assignee_id is None  # 接单广场认领（未指派）

    if not is_pool and not ticket.urgent:

        raise HTTPException(status_code=400, detail="仅加急工单或接单广场工单支持一键认领")

    # 合并源单不可单独认领——认领主工单将同步全部关联工单

    if ticket.merged_into_id:

        root = db.get(Ticket, ticket.merged_into_id)

        raise HTTPException(status_code=400, detail=f"该工单已并入主工单 {root.no if root else ''}，请认领主工单（将同步全部关联工单）")

    prev_name = ticket.assignee.name or ticket.assignee.username if ticket.assignee else None

    try:

        if is_pool:

            ticket_service.assign_ticket(db, ticket=ticket, actor=user, engineer=user, reason="认领接单广场工单")

            # 接单广场认领 = 转给自己处理，与改派同样计入「转交工单」

            ticket.transferred = True

            db.commit()

            db.refresh(ticket)

            from app.services.ws_service import notify_ticket_changed

            notify_ticket_changed("ticket.escalated", db, ticket.id)

            # 主工单认领时，全部关联源单一并转给同一工程师

            for m in db.scalars(select(Ticket).where(Ticket.merged_into_id == ticket.id, Ticket.status != STATUS_CLOSED)).all():

                try:

                    ticket_service.assign_ticket(db, ticket=m, actor=user, engineer=user, reason=f"随主工单 {ticket.no} 一并转出")

                except ticket_service.TransitionError:

                    db.rollback()

        else:

            ticket_service.assign_ticket(

                db, ticket=ticket, actor=user, engineer=user,

                reason=(f"认领加急工单（原处理人 {prev_name}）" if prev_name else "认领加急工单"),

            )

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    # 通知发起人：工单已被接手

    if ticket.creator_id and ticket.creator_id != user.id:

        creator = db.get(User, ticket.creator_id)

        if creator:

            notify_service.enqueue_for_user(

                db, creator, ticket_id=ticket.id, kind="status_change",

                title=f"工单已接手 {ticket.no}",

                content=f"您的工单「{ticket.title}」已由 {user.name or user.username} 认领处理。",

                url=notify_service.ticket_url(ticket.id),

            )

    notify_service.flush(db)

    d = ticket.to_dict()

    d["available_actions"] = _available_actions(ticket, user)

    return d

@router.post("/{ticket_id}/urge")

async def urge(

    ticket_id: int,

    db: Session = Depends(get_db),

    user: User = Depends(get_current_user),

):

    ticket = ticket_service.my_accessible_ticket(db, ticket_id, user)

    if not ticket:

        raise HTTPException(status_code=404, detail="工单不存在或无权查看")

    try:

        ev = ticket_service.urge_ticket(db, ticket=ticket, actor=user)

    except ticket_service.TransitionError as exc:

        raise HTTPException(status_code=400, detail=exc.message) from exc

    # 催办通知：处理人（未指派则通知全部工程师）

    targets = []

    if ticket.assignee_id:

        assignee = db.get(User, ticket.assignee_id)

        if assignee:

            targets.append(assignee)

    else:

        targets = notify_service.staff_users(db)

    notify_service.enqueue_for_users(

        db, targets, ticket_id=ticket.id, kind="urge",

        title=f"催办 {ticket.no}",

        content=f"工单「{ticket.title}」被催办，请尽快处理。",

        url=notify_service.ticket_url(ticket.id),

    )

    await notify_service.flush_async()

    return {"ok": True}
