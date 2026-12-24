"""管理接口：SLA 规则、智能分派/值班表、工单模板、系统信息。"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from pydantic import BaseModel

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.channels.registry import registry

from app.core.config import get_config, _persist_section

from app.core.deps import require_admin, require_staff

from app.models.database import get_db

from app.models.system import (
    DispatchRule,
    DutyRule,
    OutboxMessage,
    SlaRule,
    SlaTemplate,
    TicketTemplate,
    WEEKDAY_LABELS,
)

from app.models.ticket import (
    COMPLEXITY_BAND_LABELS,
    COMPLEXITY_BANDS,
    COMPLEXITY_DIMENSIONS,
    PRIORITIES,
    Ticket,
)

from app.models.user import User

from app.schemas.common import RuleIdsIn, SlaRuleIn, SlaTemplateIn, TemplateIn

router = APIRouter()

@router.get("/info")

def system_info(db: Session = Depends(get_db), _: User = Depends(require_admin)):

    cfg = get_config()

    ticket_count = db.scalar(select(Ticket.id).order_by(Ticket.id.desc()).limit(1))

    pending_count = len(list(db.scalars(select(OutboxMessage.id).where(OutboxMessage.status == OutboxMessage.STATUS_PENDING))))

    failed_count = len(list(db.scalars(select(OutboxMessage.id).where(OutboxMessage.status == OutboxMessage.STATUS_FAILED))))

    return {

        "app_name": cfg.app_name,

        "public_base_url": cfg.public_base_url,

        "database_url": cfg.resolved_database_url().split("///")[-1],

        "categories": cfg.categories,

        # 复杂度评估字典：前端渲染下拉、工单详情展示用
        "complexity_dimensions": COMPLEXITY_DIMENSIONS,

        "complexity_bands": [
            {"value": b, "label": COMPLEXITY_BAND_LABELS[b]} for b in COMPLEXITY_BANDS
        ],

        # 强制 7×24 计时的分类白名单（config.yaml: sla.force_natural_categories）
        "force_natural_categories": cfg.sla.force_natural_categories,

        "channels": _channel_cards(),

        "outbox": {"pending": pending_count, "failed": failed_count},

        "ticket_count": ticket_count or 0,

        "dispatch_auto_assign": cfg.dispatch.auto_assign,

        "work_hours": cfg.sla.work_hours,

        "report": {"enabled": cfg.report.enabled, "time": cfg.report.time, "group_webhook": bool(cfg.report.dingtalk_group_webhook)},

    }

# 渠道卡片固定骨架：五个渠道无论启用与否都各显示一张卡（未启用标「未启用」），

# 启用的渠道展示实际连接状态（ready/mode 来自 registry 中的适配器）

_CHANNEL_CARDS = [

    ("dingtalk", "钉钉"),

    ("feishu", "飞书"),

    ("wecom", "企业微信"),

    ("mail", "邮件"),

    ("pushplus", "PushPlus"),

]

def _channel_cards() -> list[dict]:

    metas = {a.name: a.meta() for a in registry.all()}

    return [

        metas.get(name) or {"name": name, "display_name": dn, "ready": False, "mode": "未启用"}

        for name, dn in _CHANNEL_CARDS

    ]

@router.get("/sla")

def get_sla_rules(db: Session = Depends(get_db), _: User = Depends(require_staff)):

    rules = list(db.scalars(select(SlaRule).order_by(SlaRule.id)).all())

    # 按优先级顺序（low → medium → high → urgent）显示，而非按插入顺序

    rules.sort(key=lambda r: PRIORITIES.index(r.priority) if r.priority in PRIORITIES else len(PRIORITIES))

    return {"items": [r.to_dict() for r in rules]}

@router.put("/sla")

def update_sla_rules(rules: list[SlaRuleIn], db: Session = Depends(get_db), _: User = Depends(require_admin)):

    for r in rules:

        if r.priority not in PRIORITIES:

            raise HTTPException(status_code=400, detail=f"无效的优先级: {r.priority}")

    for r in rules:

        rule = db.scalar(select(SlaRule).where(SlaRule.priority == r.priority))

        if rule:

            rule.response_minutes = r.response_minutes

            rule.resolve_minutes = r.resolve_minutes

        else:

            db.add(SlaRule(priority=r.priority, response_minutes=r.response_minutes, resolve_minutes=r.resolve_minutes))

    db.commit()

    return {"ok": True}

# ---- SLA 模板（复杂度矩阵）：复杂度档位 × 优先级 → 时限 + 计时制 + 里程碑 ----

@router.get("/sla-templates")

def list_sla_templates(db: Session = Depends(get_db), _: User = Depends(require_staff)):

    rows = list(db.scalars(select(SlaTemplate).order_by(SlaTemplate.sort, SlaTemplate.id)).all())

    return {"items": [r.to_dict() for r in rows]}


@router.put("/sla-templates")

def update_sla_templates(templates: list[SlaTemplateIn], db: Session = Depends(get_db), _: User = Depends(require_admin)):

    """整表覆盖式保存：按 id 更新已有模板，无 id 的新建，请求中缺失的删除。"""

    from app.models.ticket import COMPLEXITY_BANDS

    for t in templates:

        if t.complexity_band and t.complexity_band not in COMPLEXITY_BANDS:

            raise HTTPException(status_code=400, detail=f"无效的复杂度档位: {t.complexity_band}")

        if t.priority and t.priority not in PRIORITIES:

            raise HTTPException(status_code=400, detail=f"无效的优先级: {t.priority}")

        if (t.calendar_mode or "business") not in ("business", "natural"):

            raise HTTPException(status_code=400, detail=f"无效的计时制: {t.calendar_mode}")

    keep: set[int] = set()

    for idx, t in enumerate(templates):

        sort = t.sort if t.sort is not None else (idx + 1) * 10

        if t.id:

            row = db.get(SlaTemplate, t.id)

            if not row:

                raise HTTPException(status_code=404, detail=f"模板不存在: {t.id}")

        else:

            row = SlaTemplate()

            db.add(row)

        # 先赋值再 flush：新建行此时 name/时限都还是 None，直接 flush 会撞 NOT NULL 约束
        row.name = t.name.strip()

        row.complexity_band = t.complexity_band or ""

        row.priority = t.priority or ""

        row.response_minutes = t.response_minutes

        row.resolve_minutes = t.resolve_minutes

        row.calendar_mode = t.calendar_mode or "business"

        row.milestone_minutes = max(0, t.milestone_minutes or 0)

        row.escalate_to = t.escalate_to or "admin"

        # 标签映射：分类列表存成逗号分隔串（空列表 = 不按分类匹配）
        row.match_categories = ",".join(c.strip() for c in (t.match_categories or []) if c.strip())

        row.sort = sort

        row.enabled = t.enabled

        # 新建行在这里 flush 才能拿到自增 id；已有行 id 本来就有。
        # keep 必须收齐所有存活 id —— 收尾会删掉「不在 keep 里」的行，
        # 新行若因 id=None 漏收，会被当场删掉（此前「新增模板保存后消失」的根因）
        db.flush()

        keep.add(row.id)

    db.flush()

    for row in db.scalars(select(SlaTemplate)).all():

        if row.id not in keep:

            db.delete(row)

    db.commit()

    return {"ok": True}


# ---- 智能分派规则 ----

@router.get("/dispatch-rules")

def list_dispatch_rules(db: Session = Depends(get_db), _: User = Depends(require_staff)):

    rules = list(db.scalars(select(DispatchRule).order_by(DispatchRule.id)).all())

    return {"items": [r.to_dict() for r in rules]}

@router.put("/dispatch-rules")

def upsert_dispatch_rule(body: RuleIdsIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    if not body.category.strip():

        raise HTTPException(status_code=400, detail="分类不能为空")

    _validate_engineers(db, body.engineer_ids)

    rule = db.scalar(select(DispatchRule).where(DispatchRule.category == body.category.strip()))

    if rule:

        rule.engineer_ids = json.dumps(body.engineer_ids)

        rule.enabled = body.enabled

    else:

        db.add(DispatchRule(category=body.category.strip(), engineer_ids=json.dumps(body.engineer_ids), enabled=body.enabled))

    db.commit()

    return {"ok": True}

# ---- 值班表 ----

@router.get("/duty-rules")

def list_duty_rules(db: Session = Depends(get_db), _: User = Depends(require_staff)):

    # 始终返回周一~周日七行：未配置的星期以空值班工程师占位，页面不再自行补默认行

    rules = {r.weekday: r for r in db.scalars(select(DutyRule)).all()}

    items = []

    for wd in range(7):

        r = rules.get(wd)

        items.append(r.to_dict() if r else {"weekday": wd, "weekday_label": WEEKDAY_LABELS[wd], "engineer_ids": []})

    return {"items": items}

@router.put("/duty-rules")

def upsert_duty_rule(body: RuleIdsIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    if body.weekday is None or not 0 <= body.weekday <= 6:

        raise HTTPException(status_code=400, detail="weekday 必须为 0-6（0=周一）")

    _validate_engineers(db, body.engineer_ids)

    rule = db.scalar(select(DutyRule).where(DutyRule.weekday == body.weekday))

    if rule:

        rule.engineer_ids = json.dumps(body.engineer_ids)

    else:

        db.add(DutyRule(weekday=body.weekday, engineer_ids=json.dumps(body.engineer_ids)))

    db.commit()

    return {"ok": True}

# ---- 工单模板 ----

@router.get("/templates")

def list_templates(db: Session = Depends(get_db), _: User = Depends(require_staff)):

    ts = list(db.scalars(select(TicketTemplate).order_by(TicketTemplate.id)).all())

    return {"items": [t.to_dict() for t in ts]}

@router.post("/templates", status_code=201)

def create_template(body: TemplateIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    _validate_template(body)

    t = TicketTemplate(

        name=body.name.strip(),

        category=body.category.strip(),

        priority=body.priority if body.priority in PRIORITIES else "medium",

        fields=json.dumps([f.model_dump() for f in body.fields], ensure_ascii=False),

        enabled=body.enabled,

        require_approval=body.require_approval,

        estimated_minutes=body.estimated_minutes,

        complexity_impact=body.complexity_impact,

        complexity_depth=body.complexity_depth,

        complexity_deps=body.complexity_deps,

    )

    db.add(t)

    db.commit()

    db.refresh(t)

    return t.to_dict()

@router.patch("/templates/{template_id}")

def update_template(template_id: int, body: TemplateIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    t = db.get(TicketTemplate, template_id)

    if not t:

        raise HTTPException(status_code=404, detail="模板不存在")

    _validate_template(body)

    t.name = body.name.strip()

    t.category = body.category.strip()

    t.priority = body.priority if body.priority in PRIORITIES else "medium"

    t.fields = json.dumps([f.model_dump() for f in body.fields], ensure_ascii=False)

    t.enabled = body.enabled

    t.require_approval = body.require_approval

    t.estimated_minutes = body.estimated_minutes

    t.complexity_impact = body.complexity_impact

    t.complexity_depth = body.complexity_depth

    t.complexity_deps = body.complexity_deps

    db.commit()

    db.refresh(t)

    return t.to_dict()

@router.delete("/templates/{template_id}")

def delete_template(template_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    t = db.get(TicketTemplate, template_id)

    if t:

        db.delete(t)

        db.commit()

    return {"ok": True}

def _validate_engineers(db: Session, ids: list[int]) -> None:

    for i in ids:

        u = db.get(User, i)

        if not u or u.role not in ("admin", "engineer") or not u.is_active:

            raise HTTPException(status_code=400, detail=f"用户 {i} 不是有效的在职工程师/管理员")

def _validate_template(body: TemplateIn) -> None:

    seen: set[str] = set()

    for f in body.fields:

        if not f.key.strip() or not f.label.strip():

            raise HTTPException(status_code=400, detail="模板字段 key/label 不能为空")

        if f.type not in ("text", "textarea", "select"):

            raise HTTPException(status_code=400, detail=f"不支持的字段类型: {f.type}")

        if f.type == "select" and not f.options:

            raise HTTPException(status_code=400, detail="select 字段必须提供 options")

        if f.key in seen:

            raise HTTPException(status_code=400, detail=f"字段 key 重复: {f.key}")

        seen.add(f.key)

# ---- 邮件推送配置（仅管理员） ----

import smtplib

from email.header import Header as _MailHeader

from email.mime.text import MIMEText as _MIMEText

@router.get("/mail-config")

def get_mail_config(_: User = Depends(require_admin)):

    cfg = get_config().mail

    return {

        "enabled": cfg.enabled,

        "smtp_host": cfg.smtp_host,

        "smtp_port": cfg.smtp_port,

        "username": cfg.username,

        "has_password": bool(cfg.password),

        "use_tls": cfg.use_tls,

        "from_addr": cfg.from_addr,

    }

class MailConfigIn(BaseModel):

    """邮件推送配置请求体。"""

    enabled: bool = False

    smtp_host: str = ""

    smtp_port: int = 465

    username: str = ""

    password: str = ""  # 留空 = 保留原密码

    use_tls: bool = True

    from_addr: str = ""

@router.put("/mail-config")

def update_mail_config(body: MailConfigIn, _: User = Depends(require_admin)):

    """更新邮件推送配置：热更新内存并写回 config.yaml（重启后以文件为准）。密码留空则保留原值。"""

    cfg = get_config()

    mail = cfg.mail

    mail.enabled = body.enabled

    mail.smtp_host = body.smtp_host

    mail.smtp_port = body.smtp_port

    mail.username = body.username

    if body.password:

        mail.password = body.password

    mail.use_tls = body.use_tls

    mail.from_addr = body.from_addr

    try:

        _persist_section("mail", {

            "enabled": mail.enabled, "smtp_host": mail.smtp_host, "smtp_port": mail.smtp_port,

            "username": mail.username, "password": mail.password,

            "use_tls": mail.use_tls, "from_addr": mail.from_addr,

        })

    except OSError as exc:

        raise HTTPException(status_code=500, detail="配置写入 config.yaml 失败，请检查文件权限后重试") from exc

    return {"ok": True, "enabled": body.enabled}

@router.post("/mail-config/test")

def send_mail_test(_: User = Depends(require_admin)):

    """发送一封测试邮件验证 SMTP 配置。"""

    cfg = get_config().mail

    if not cfg.enabled or not cfg.smtp_host:

        raise HTTPException(status_code=400, detail="邮件推送未启用或未配置 SMTP 服务器")

    try:

        msg = _MIMEText("这是一封来自 YiDesk 的测试邮件。\n\n如果您收到此邮件，说明 SMTP 配置正确。", "plain", "utf-8")

        msg["Subject"] = _MailHeader("YiDesk — 测试邮件", "utf-8")

        msg["From"] = str(_MailHeader("YiDesk", "utf-8")) + f" <{cfg.from_addr}>"

        msg["To"] = cfg.from_addr

        if cfg.use_tls:

            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=10)

        else:

            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10)

            server.starttls()

        try:

            server.login(cfg.username, cfg.password)

            server.sendmail(cfg.from_addr, [cfg.from_addr], msg.as_string())

        finally:

            server.quit()

        return {"ok": True}

    except Exception as exc:  # noqa: BLE001

        raise HTTPException(status_code=400, detail=f"发送失败：{exc}") from exc

# ---- PushPlus 推送配置（管理台可视化，与 mail-config 同模式） ----

@router.get("/pushplus-config")

def get_pushplus_config(_: User = Depends(require_admin)):

    cfg = get_config().pushplus

    # token 掩码展示：完整值不出服务端（与管理台不回显原则一致）

    t = cfg.token

    masked = f"{t[:4]}****{t[-4:]}" if len(t) >= 8 else ("****" if t else "")

    return {

        "enabled": cfg.enabled,

        "has_token": bool(cfg.token),

        "token_masked": masked,

        "template": cfg.template,

        "api_url": cfg.api_url,

        "kinds": list(cfg.kinds or []),

        "channels": list(cfg.channels or ["wechat"]),

        "option": cfg.option,

    }

class PushPlusConfigIn(BaseModel):

    """PushPlus 推送配置请求体。"""

    enabled: bool = False

    token: str = ""  # 留空 = 保留原 token

    template: str = "html"

    api_url: str = "https://www.pushplus.plus/send"

    kinds: list[str] = []  # 推送范围勾选；空列表 = 不推送任何通知类型

    channels: list[str] = ["wechat"]  # 推送渠道多选（官方枚举）

    option: str = ""  # 渠道配置编码（cp/webhook/mail/qq 用，多渠道逗号分隔占位）

@router.put("/pushplus-config")

def update_pushplus_config(body: PushPlusConfigIn, _: User = Depends(require_admin)):

    """更新 PushPlus 配置：热更新内存（注册表里的适配器同步换新配置）。"""

    from app.channels.pushplus import PUSHPLUS_CHANNELS, _assert_safe_endpoint

    from app.services.notify_service import PUSHPLUS_KINDS

    if body.template not in ("html", "txt", "markdown", "json"):

        raise HTTPException(status_code=400, detail="template 仅支持 html/txt/markdown/json")

    bad = [k for k in body.kinds if k not in PUSHPLUS_KINDS]

    if bad:

        raise HTTPException(status_code=400, detail=f"推送范围含未知类型：{bad}（可选：{'/'.join(PUSHPLUS_KINDS)}）")

    channels = list(dict.fromkeys(c for c in body.channels if c))  # 去重保序

    unknown = [c for c in channels if c not in PUSHPLUS_CHANNELS]

    if unknown:

        raise HTTPException(status_code=400, detail=f"推送渠道含未知值：{unknown}（可选：{'/'.join(PUSHPLUS_CHANNELS)}）")

    if not channels:

        channels = ["wechat"]  # 空 = 回退默认微信渠道

    try:

        _assert_safe_endpoint(body.api_url)

    except ValueError as exc:

        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cfg = get_config()

    pp = cfg.pushplus

    pp.enabled = body.enabled

    if body.token:

        pp.token = body.token

    pp.template = body.template

    pp.api_url = body.api_url

    pp.kinds = list(dict.fromkeys(body.kinds))  # 去重保序

    pp.channels = channels

    pp.option = body.option.strip()

    # 热更新：启用则替换注册表中的适配器实例（start 标记 ready，卡片立即显示已连接）；

    # 停用则摘除（卡片显示「未启用」，flush 不再尝试投递）

    from app.channels.registry import registry

    from app.channels.pushplus import PushPlusAdapter

    if body.enabled:

        adapter = PushPlusAdapter(pp)

        adapter.start()  # 标记 ready——否则顶部卡片保存后仍显示「未连接」

        registry.register(adapter)

    else:

        registry.unregister("pushplus")

    try:

        _persist_section("pushplus", {

            "enabled": pp.enabled, "token": pp.token, "template": pp.template,

            "api_url": pp.api_url, "channels": pp.channels, "option": pp.option, "kinds": pp.kinds,

        })

    except OSError as exc:

        raise HTTPException(status_code=500, detail="配置写入 config.yaml 失败，请检查文件权限后重试") from exc

    return {"ok": True, "enabled": body.enabled, "kinds": pp.kinds, "channels": pp.channels}

@router.post("/pushplus-config/test")

def send_pushplus_test(_: User = Depends(require_admin)):

    """发送一条 PushPlus 测试消息，验证 token 与渠道配置。"""

    cfg = get_config().pushplus

    if not cfg.enabled or not cfg.token:

        raise HTTPException(status_code=400, detail="PushPlus 未启用或未配置 token")

    from app.channels.pushplus import PushPlusAdapter

    try:

        PushPlusAdapter(cfg).send_card("", "YiDesk — 测试推送", "这是一条来自 YiDesk 的 PushPlus 测试消息，收到即配置成功。")

    except Exception as exc:  # noqa: BLE001

        raise HTTPException(status_code=400, detail=f"发送失败：{exc}") from exc

    return {"ok": True}

@router.get("/outbox")

def list_outbox(

    status: str = "failed",

    db: Session = Depends(get_db),

    _: User = Depends(require_admin),

):

    """失败或待投递通知，最多 100 条，新的在前。"""

    if status not in (OutboxMessage.STATUS_FAILED, OutboxMessage.STATUS_PENDING):

        raise HTTPException(status_code=400, detail="只支持查看失败或待投递")

    rows = list(

        db.scalars(

            select(OutboxMessage)

            .where(OutboxMessage.status == status)

            .order_by(OutboxMessage.id.desc())

            .limit(100)

        )

    )

    items = []

    for msg in rows:

        item = msg.to_dict()

        item["content"] = (msg.content or "")[:300]

        ticket = db.get(Ticket, msg.ticket_id) if msg.ticket_id else None

        item["ticket_no"] = ticket.no if ticket else ""

        items.append(item)

    return {"items": items}

@router.post("/outbox/{msg_id}/retry")

def retry_outbox(

    msg_id: int,

    db: Session = Depends(get_db),

    _: User = Depends(require_admin),

):

    """把失败通知放回队列并立即再投递一次。"""

    msg = db.get(OutboxMessage, msg_id)

    if msg is None:

        raise HTTPException(status_code=404, detail="通知不存在")

    if msg.status != OutboxMessage.STATUS_FAILED:

        raise HTTPException(status_code=400, detail="只有失败的通知可以重发")

    msg.status = OutboxMessage.STATUS_PENDING

    msg.attempts = 0

    msg.last_error = ""

    db.commit()

    from app.services.notify_service import flush

    flush(db)

    db.refresh(msg)

    return {"ok": True, "status": msg.status, "last_error": msg.last_error}

# 后台访问安全密钥已改为每账号一枚（见 /api/users/{id}/gate-key*），全局配置版接口移除；

# 旧版 config.yaml 全局密钥由 /gate/{key} 首次访问时自动迁移给 admin 账号。
