"""操作审计服务：把系统/流转事件分类聚合，形成管理可信的审计报表。

分类按事件内容前缀识别（与各写入点的事件文案约定对应）：

编辑工单 / 指派给·改派给 / SLA 挂起·恢复 / 合并 / 自动派单（智能分派·关键词命中·扫码指定）

"""

from __future__ import annotations

from collections import Counter, defaultdict

from datetime import datetime, timezone

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models.login_log import LoginLog

from app.models.ticket import TicketEvent

from app.models.user import User, iso_z, utcnow

AUDIT_TYPES = {

    "edit": "编辑工单",

    "assign": "指派/改派",

    "sla_suspend": "SLA 挂起",

    "sla_resume": "SLA 恢复",

    "merge": "合并",

    "dispatch": "自动派单",

}

# 登录记录在操作日志中的两种类型；与 AUDIT_TYPES 合起来即操作日志的全部类型

LOGIN_TYPES = {"login_success": "登录成功", "login_fail": "登录失败"}

def classify(content: str) -> str | None:

    """事件内容 → 审计类型；不匹配返回 None（如普通受理/关闭流转）。"""

    c = (content or "").strip()

    if c.startswith("编辑工单"):

        return "edit"

    if c.startswith("指派给") or c.startswith("改派给"):

        return "assign"

    if c.startswith("SLA 挂起"):

        return "sla_suspend"

    if c.startswith("SLA 恢复"):

        return "sla_resume"

    if "合并" in c[:6] or c.startswith("工单") and "并入本单" in c:

        return "merge"

    if c.startswith(("智能分派", "关键词命中", "扫码指定派单")):

        return "dispatch"

    return None

def _fetch(

    db: Session,

    *,

    start: datetime,

    end: datetime,

    actor_id: int | None,

    audit_type: str | None,

):

    rows = list(

        db.scalars(

            select(TicketEvent).where(

                TicketEvent.type.in_((TicketEvent.TYPE_SYSTEM, TicketEvent.TYPE_TRANSITION)),

                TicketEvent.created_at >= start,

                TicketEvent.created_at < end,

            )

        )

    )

    out = []

    for ev in rows:

        at = classify(ev.content)

        if not at:

            continue

        if actor_id and ev.actor_id != actor_id:

            continue

        if audit_type and at != audit_type:

            continue

        out.append((ev, at))

    return out

def events(

    db: Session,

    *,

    start: datetime,

    end: datetime,

    actor_id: int | None = None,

    audit_type: str | None = None,

    q: str | None = None,

    page: int = 1,

    page_size: int = 20,

) -> dict:

    """审计明细（分页）：固定按时间先后（正序）排序，不再支持自定义排序。"""

    rows = _fetch(db, start=start, end=end, actor_id=actor_id, audit_type=audit_type)

    if q and q.strip():

        needle = q.strip()

        rows = [(ev, at) for ev, at in rows if needle in (ev.content or "") or (ev.ticket and needle in (ev.ticket.no or "")) or (ev.ticket and needle in (ev.ticket.title or ""))]

    # 固定按时间先后（早 → 晚）

    rows.sort(key=lambda x: (x[0].created_at or datetime.min, x[0].id))

    total = len(rows)

    start_i = (max(page, 1) - 1) * min(page_size, 100)

    page_rows = rows[start_i : start_i + min(page_size, 100)]

    return {

        "total": total,

        "items": [

            {

                "id": ev.id,

                "created_at": ev.created_at.isoformat() + "Z" if ev.created_at else None,

                "actor": (ev.actor.name or ev.actor.username) if ev.actor else "系统",

                "ticket_id": ev.ticket_id,

                "ticket_no": ev.ticket.no if ev.ticket else None,

                "ticket_title": ev.ticket.title if ev.ticket else None,

                "audit_type": at,

                "audit_label": AUDIT_TYPES.get(at, at),

                "content": ev.content,

            }

            for ev, at in page_rows

        ],

    }


def _ts(dt: datetime | None) -> datetime:

    """统一成 naive UTC 再比较：SQLite 读回即 naive，其他方言可能带时区，混合比较会抛错。"""

    if dt is None:

        return datetime.min

    if dt.tzinfo is not None:

        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)

    return dt


def _keep(

    row_user: str | None,

    row_name: str | None,

    row_ip: str | None,

    username: str | None,

    name: str | None,

    ip: str | None,

) -> bool:

    """点击列的精确筛选（账号 / 姓名 / 来源 IP）：窗口内的记录读出后在内存里逐条比较。"""

    if username and (row_user or "") != username.strip():

        return False

    if name and (row_name or "") != name.strip():

        return False

    if ip and (row_ip or "") != ip.strip():

        return False

    return True


def _login_item(x: LoginLog) -> dict:

    ok = bool(x.success)

    key = "login_success" if ok else "login_fail"

    return {

        "kind": "login",

        "id": x.id,

        "type": key,

        "type_label": LOGIN_TYPES[key],

        "created_at": iso_z(x.created_at),

        "username": x.username,

        "name": x.name or "",

        "ip": x.ip or "",

        "detail": x.reason or "",

        "ticket_id": None,

        "ticket_no": None,

        "ticket_title": None,

    }


def _audit_item(ev: TicketEvent, at: str) -> dict:

    actor = ev.actor

    ticket = ev.ticket

    return {

        "kind": "audit",

        "id": ev.id,

        "type": at,

        "type_label": AUDIT_TYPES.get(at, at),

        "created_at": iso_z(ev.created_at),

        "username": actor.username if actor else "",

        # 与审计明细口径一致：无操作人的系统事件显示「系统」

        "name": (actor.name or actor.username) if actor else "系统",

        "ip": "",

        "detail": ev.content or "",

        "ticket_id": ev.ticket_id,

        "ticket_no": ticket.no if ticket else None,

        "ticket_title": ticket.title if ticket else None,

    }


def operation_logs(

    db: Session,

    *,

    start: datetime,

    end: datetime,

    log_type: str | None = None,

    username: str | None = None,

    name: str | None = None,

    ip: str | None = None,

    page: int = 1,

    page_size: int = 20,

) -> dict:

    """操作日志：登录记录与操作审计合并为一张明细，按时间倒序分页。

    时间窗口交给 SQL，账号 / 姓名 / IP 的精确筛选与审计侧一致——窗口内读出后在内存里比较，

    合并与统计共用同一份过滤结果。计数不受类型筛选影响（统计条始终展示当前筛选条件下的构成）。

    """

    login_stmt = select(LoginLog).where(LoginLog.created_at >= start)

    if end is not None:

        login_stmt = login_stmt.where(LoginLog.created_at < end)

    login_all = [

        x for x in db.scalars(login_stmt).all() if _keep(x.username, x.name, x.ip, username, name, ip)

    ]

    # 审计事件没有来源 IP（row_ip 传 None）：按 IP 筛选时整体不参与；系统事件无操作人，按账号/姓名筛选时自然排除

    audit_all = [

        (ev, at)

        for ev, at in _fetch(db, start=start, end=end, actor_id=None, audit_type=None)

        if _keep(ev.actor.username if ev.actor else None, ev.actor.name if ev.actor else None, None, username, name, ip)

    ]

    login_listed = [

        x

        for x in login_all

        if log_type is None

        or (log_type not in AUDIT_TYPES and bool(x.success) == (log_type == "login_success"))

    ]

    audit_listed = [pair for pair in audit_all if log_type is None or pair[1] == log_type]

    # 排序键：时间 → 来源（登录记录在前）→ 原始 id，保证同一时刻的记录顺序稳定

    merged = [(_ts(x.created_at), 1, x.id, x, None) for x in login_listed]

    merged += [(_ts(ev.created_at), 0, ev.id, ev, at) for ev, at in audit_listed]

    merged.sort(key=lambda m: m[:3], reverse=True)

    per = min(max(page_size, 1), 100)

    offset = (max(page, 1) - 1) * per

    rows = merged[offset : offset + per]

    succ_cnt = Counter(bool(x.success) for x in login_all)

    reason_cnt = Counter((x.reason or "", bool(x.success)) for x in login_all)

    audit_cnt = Counter(at for _ev, at in audit_all)

    counts = {

        "login_success": succ_cnt.get(True, 0),

        "login_fail": succ_cnt.get(False, 0),

        **audit_cnt,

    }

    return {

        "items": [_login_item(m[3]) if m[1] else _audit_item(m[3], m[4]) for m in rows],

        "total": len(login_listed) + len(audit_listed),

        "type_stats": [

            {"type": key, "label": label, "count": counts[key]}

            for key, label in {**LOGIN_TYPES, **AUDIT_TYPES}.items()

            if counts.get(key)

        ],

        "reason_stats": [

            {"reason": reason, "success": success, "count": count}

            for (reason, success), count in reason_cnt.items()

        ],

    }
