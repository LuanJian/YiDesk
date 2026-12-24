"""SLA 服务：超时预警扫描与催办。

策略（每次扫描对每张未关闭工单）：

1. 响应预警：未首响应且距响应截止 <10 分钟（或已超）→ 提醒处理人（未指派则提醒全部工程师）一次

2. 响应超时：超过响应截止 → 通知管理员升级一次（sla_escalated 标记，重开后复位）

3. 解决超时：超过解决截止 → 提醒处理人 + 管理员一次（sla_resolve_warned）

"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models.ticket import STATUS_CONFIRM, STATUS_PENDING, STATUS_PROCESSING, Ticket

from app.models.user import User, utcnow

# ---- SLA 模板匹配与挂载（复杂度矩阵 + 按单计时制） ----


def is_blocking(ticket) -> bool:
    """是否为阻断性故障：优先级=阻断 / 影响范围=全公司 / 分类白名单命中。

    阻断性故障无论难易一律 7×24 连续计时。
    """
    from app.core.config import get_config

    if (ticket.priority or "") == "critical":
        return True
    if (ticket.complexity_impact or "") == "all":
        return True
    return (ticket.category or "") in (get_config().sla.force_natural_categories or [])


def pick_template(db: Session, ticket):
    """按优先级 + 复杂度档位选模板，返回 (模板对象或 None, 是否阻断)。

    匹配顺序：
      1. 阻断性（priority=critical / impact=all / 分类白名单）→ 优先取 calendar_mode=natural 的模板
      2. 标签映射：模板的 match_categories 命中工单分类（优先级高于档位，用于「某分类强制走某模板」）
      3. 复杂度档位 + 优先级精确匹配
      4. 仅复杂度档位匹配（优先级不限）
      5. 仅优先级匹配（档位不限）
      6. 全局默认模板（档位与优先级都为空）

    同级内按 sort、id 升序取第一条启用模板。
    """
    from app.models.system import SlaTemplate

    blocking = is_blocking(ticket)
    band = ticket.complexity_band or "simple"
    priority = ticket.priority or "medium"
    category = (ticket.category or "").strip()

    rows = list(
        db.scalars(
            select(SlaTemplate)
            .where(SlaTemplate.enabled.is_(True))
            .order_by(SlaTemplate.sort, SlaTemplate.id)
        )
    )
    if not rows:
        return None, blocking

    def first(pred):
        return next((r for r in rows if pred(r)), None)

    def cats(r) -> set[str]:
        return {c.strip() for c in (r.match_categories or "").split(",") if c.strip()}

    # 阻断性：优先取 natural 计时的模板（不受档位限制）
    if blocking:
        tpl = first(lambda r: (r.calendar_mode or "business") == "natural")
        if tpl:
            return tpl, True
        # 没有专门的阻断模板 → 继续按常规匹配，但计时制仍强制 natural

    return (
        # 标签映射：该分类被显式指派到某模板时直接用它
        (first(lambda r: category and category in cats(r)) if category else None)
        or first(lambda r: r.complexity_band == band and r.priority == priority)
        or first(lambda r: r.complexity_band == band and not r.priority)
        or first(lambda r: not r.complexity_band and r.priority == priority)
        or first(lambda r: not r.complexity_band and not r.priority)
    ), blocking


def apply_sla(db: Session, ticket, now=None) -> None:
    """按模板给工单挂载 SLA：写入截止时间、计时制、模板快照。

    建单、改优先级、审批通过、重开四处统一调用本函数，保证口径一致。
    """
    from app.services.business_time import add_business_minutes
    from app.services.ticket_service import get_sla_minutes

    now = now or utcnow()
    tpl, blocking = pick_template(db, ticket)

    if tpl:
        resp_m, res_m = tpl.response_minutes, tpl.resolve_minutes
        mode = "natural" if blocking else (tpl.calendar_mode or "business")
        ticket.sla_template_id = tpl.id
        ticket.sla_template_name = tpl.name
    else:
        # 无模板（老库未初始化）：回退旧的按优先级取值，计时制沿用阻断判定
        resp_m, res_m = get_sla_minutes(db, ticket.priority)
        mode = "natural" if blocking else (ticket.sla_calendar_mode or "business")
        ticket.sla_template_id = None
        ticket.sla_template_name = ""

    ticket.sla_calendar_mode = mode
    ticket.sla_response_deadline = add_business_minutes(now, resp_m, mode)
    ticket.sla_resolve_deadline = add_business_minutes(now, res_m, mode)

    # 里程碑：模板里配了 milestone_minutes>0 才算（0/空 = 不设）；挂载/重算时重置达标与未达标标记
    milestone_m = (tpl.milestone_minutes if tpl else 0) or 0
    ticket.sla_milestone_deadline = add_business_minutes(now, milestone_m, mode) if milestone_m > 0 else None
    ticket.sla_milestone_met = False
    ticket.sla_milestone_missed = False

from app.services import notify_service

OPEN_STATUSES = (STATUS_PENDING, STATUS_PROCESSING, STATUS_CONFIRM)

def _escalation_targets(db: Session, ticket, admins: list[User], assignee: User | None) -> list[User]:
    """超时升级的接收人：按匹配到的模板 escalate_to 决定，去重保序。

    - admin（默认）：全部在职管理员
    - expert：疑难专家组 = 管理员 + ops_type=other 的在职工程师（岗位「工程师」，
      与 remote/field 并列，代表能攻关架构级问题的人），再带上当前处理人
    """
    from app.models.system import SlaTemplate

    mode = "admin"

    if ticket.sla_template_id:
        tpl = db.get(SlaTemplate, ticket.sla_template_id)
        if tpl and tpl.escalate_to:
            mode = tpl.escalate_to

    targets: list[User] = list(admins)

    if mode == "expert":
        experts = list(db.scalars(select(User).where(
            User.role == "engineer", User.ops_type == "other", User.is_active.is_(True),
        )))
        targets += experts
        if assignee:
            targets.append(assignee)

    seen: set[int] = set()

    unique: list[User] = []

    for u in targets:
        if u and u.is_active and u.id not in seen:
            seen.add(u.id)
            unique.append(u)

    return unique

def _warn_point(created_at, deadline, percent: int):

    """预警时间点：距截止的剩余时长降到总时限的 percent%（原固定 10 分钟模式废弃）。

    created_at 缺失或窗口异常时退化为「截止前 10 分钟」，保证预警不失效。

    """

    try:

        window = deadline - created_at

        if window > timedelta(0):

            return deadline - window * (percent / 100.0)

    except (TypeError, ValueError):

        pass

    return deadline - timedelta(minutes=10)

def scan(db: Session) -> list[str]:

    """执行一次扫描，返回动作日志（便于测试断言）。挂起中的工单跳过（SLA 计时已暂停）。"""

    from app.core.config import get_config

    warn_percent = max(1, min(100, get_config().sla.warning_percent))

    now = utcnow()

    logs: list[str] = []

    tickets = list(

        db.scalars(

            select(Ticket).where(

                Ticket.status.in_(OPEN_STATUSES),

                Ticket.sla_suspended_at.is_(None),

                # 合并源单的 SLA 随主工单承载（避免源单超时预警/升级噪音）

                Ticket.merged_into_id.is_(None),

            )

        )

    )

    admins = list(db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True))))

    staff = notify_service.staff_users(db)

    for t in tickets:

        assignee = db.get(User, t.assignee_id) if t.assignee_id else None

        # 1. 响应预警：剩余时限降到总时限的 warn_percent% 时提醒一次

        if (

            t.sla_response_deadline

            and not t.first_responded_at

            and not t.sla_response_warned

            and now >= _warn_point(t.created_at, t.sla_response_deadline, warn_percent)

        ):

            t.sla_response_warned = True

            targets = [assignee] if assignee else staff

            notify_service.enqueue_for_users(

                db, targets, ticket_id=t.id, kind="sla",

                title=f"响应预警 {t.no}",

                content=f"工单「{t.title}」即将/已经超过响应时限，请尽快受理。",

                url=notify_service.ticket_url(t.id),

            )

            logs.append(f"{t.no}: response warn")

        # 2. 响应超时升级

        if t.sla_response_deadline and not t.first_responded_at and not t.sla_escalated and now >= t.sla_response_deadline:

            t.sla_escalated = True

            notify_service.enqueue_for_users(

                db, _escalation_targets(db, t, admins, assignee), ticket_id=t.id, kind="sla",

                title=f"响应超时升级 {t.no}",

                content=f"工单「{t.title}」已超过响应时限仍未受理，请关注。",

                url=notify_service.ticket_url(t.id),

            )

            logs.append(f"{t.no}: response escalate")

        # 3. 解决超时

        if t.sla_resolve_deadline and now >= t.sla_resolve_deadline and not t.sla_resolve_warned:

            t.sla_resolve_warned = True

            targets = ([assignee] if assignee else []) + admins

            seen: set[int] = set()

            unique: list[User] = []

            for u in targets:

                if u and u.id not in seen:

                    seen.add(u.id)

                    unique.append(u)

            notify_service.enqueue_for_users(

                db, unique, ticket_id=t.id, kind="sla",

                title=f"解决超时 {t.no}",

                content=f"工单「{t.title}」已超过解决时限，请加快处理或与发起人沟通。",

                url=notify_service.ticket_url(t.id),

            )

            logs.append(f"{t.no}: resolve warn")

        # 4. 里程碑：模板配了 milestone_minutes 的工单，须在截止前给出初步结论（= 首次响应）
        #    已响应：早于截止 → 达标，晚于截止 → 未达标（响应本身即迟到，不再额外提醒升级）
        #    未响应：过了截止 → 未达标，提醒处理人 + 按模板自动升级（各一次）
        if t.sla_milestone_deadline and not t.sla_milestone_met and not t.sla_milestone_missed:

            if t.first_responded_at:

                # 首次响应已发生：直接按是否赶在截止前判定，迟到也只是记录，不再升级打扰
                if t.first_responded_at <= t.sla_milestone_deadline:

                    t.sla_milestone_met = True

                    logs.append(f"{t.no}: milestone met")

                else:

                    t.sla_milestone_missed = True

                    logs.append(f"{t.no}: milestone miss (late response)")

            elif now >= t.sla_milestone_deadline:

                t.sla_milestone_missed = True

                # 提醒处理人（未指派则通知全部工程师）
                notify_service.enqueue_for_users(

                    db, [assignee] if assignee else staff, ticket_id=t.id, kind="sla",

                    title=f"里程碑未达标 {t.no}",

                    content=f"工单「{t.title}」已过里程碑时限仍未给出初步结论，请立即响应。",

                    url=notify_service.ticket_url(t.id),

                )

                # 自动升级：按模板 escalate_to 通知升级对象
                notify_service.enqueue_for_users(

                    db, _escalation_targets(db, t, admins, assignee), ticket_id=t.id, kind="sla",

                    title=f"里程碑未达标升级 {t.no}",

                    content=f"工单「{t.title}」里程碑（{t.sla_template_name or '默认'}）未达标，已自动升级。",

                    url=notify_service.ticket_url(t.id),

                )

                logs.append(f"{t.no}: milestone miss")

    db.commit()

    return logs
