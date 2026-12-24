"""工单、流转事件、满意度评价。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base

from app.models.attachment import Attachment  # noqa: F401 供 mapper 解析关系

from app.models.user import User, iso_z, utcnow

# ---- 状态机 ----

STATUS_PENDING = "pending"          # 待受理

STATUS_PROCESSING = "processing"    # 处理中

STATUS_CONFIRM = "pending_confirm"  # 待确认（已提交解决方案，等待发起人确认）

STATUS_RESOLVED = "resolved"        # 已解决

STATUS_CLOSED = "closed"            # 已关闭

STATUS_APPROVAL = "pending_approval"  # 待审批（模板开启审批节点，主管通过后才受理）

STATUS_LABELS = {

    STATUS_PENDING: "待受理",

    STATUS_PROCESSING: "处理中",

    STATUS_CONFIRM: "待确认",

    STATUS_RESOLVED: "已解决",

    STATUS_CLOSED: "已关闭",

    STATUS_APPROVAL: "待审批",

}

# 五档优先级（由低到高）：对应 P4 低 / P3 中 / P2 高 / P1 紧急 / P0 阻断
PRIORITIES = ["low", "medium", "high", "urgent", "critical"]

PRIORITY_LABELS = {
    "low": "低",
    "medium": "中",
    "high": "高",
    "urgent": "紧急",
    "critical": "阻断",
}

# 展示用的 P 级编号（P0 最高），用于界面与报表统一口径
PRIORITY_CODES = {"critical": "P0", "urgent": "P1", "high": "P2", "medium": "P3", "low": "P4"}

# ---- 复杂度评估：三个维度各 1~4 分，合计 3~12 分映射到四档 ----
# 建单时由模板预置（不增加员工负担），工程师接单后可上调。

COMPLEXITY_DIMENSIONS = {
    "impact": {  # 影响范围
        "label": "影响范围",
        "options": {"single": "单人", "dept": "单部门", "cross": "跨部门", "all": "全公司"},
    },
    "depth": {  # 技术深度
        "label": "技术深度",
        "options": {"standard": "标准化操作", "diagnose": "需排查", "rebuild": "需改造", "architecture": "架构级"},
    },
    "deps": {  # 协作环节
        "label": "协作环节",
        "options": {"none": "无需协作", "internal": "内部协作", "vendor": "需外部厂商", "multi": "多厂商/多审批"},
    },
}

# 各维度的取值 → 分值
COMPLEXITY_SCORES = {
    "impact": {"single": 1, "dept": 2, "cross": 3, "all": 4},
    "depth": {"standard": 1, "diagnose": 2, "rebuild": 3, "architecture": 4},
    "deps": {"none": 1, "internal": 2, "vendor": 3, "multi": 4},
}

# 复杂度档位（由低到高）
COMPLEXITY_BANDS = ["simple", "normal", "complex", "hard"]

COMPLEXITY_BAND_LABELS = {"simple": "简单", "normal": "常规", "complex": "复杂", "hard": "疑难"}


def complexity_score(impact: str | None, depth: str | None, deps: str | None) -> int:
    """三维度合计分（3~12）。任一维度缺失按最低分 1 计。"""
    return sum(
        COMPLEXITY_SCORES[dim].get(value or "", 1)
        for dim, value in (("impact", impact), ("depth", depth), ("deps", deps))
    )


def complexity_band(impact: str | None, depth: str | None, deps: str | None) -> str:
    """合计分映射到档位：3~4 简单 / 5~7 常规 / 8~10 复杂 / 11~12 疑难。"""
    score = complexity_score(impact, depth, deps)
    if score <= 4:
        return "simple"
    if score <= 7:
        return "normal"
    if score <= 10:
        return "complex"
    return "hard"
# 动作 -> (from 状态集合, to 状态)

ACTIONS = {

    "accept": {STATUS_PENDING: STATUS_PROCESSING},                 # 工程师接单

    "cancel": {STATUS_PENDING: STATUS_CLOSED, STATUS_APPROVAL: STATUS_CLOSED},  # 发起人撤销（待审批单也可撤回）

    "reject_solution": {STATUS_CONFIRM: STATUS_PROCESSING},        # 发起人退回

    "confirm_resolved": {STATUS_CONFIRM: STATUS_RESOLVED},         # 发起人确认解决

    # 工程师直接完结：处理完问题一次性填解决方案（内部归档）与反馈处理结果

    "finish": {STATUS_PROCESSING: STATUS_RESOLVED, STATUS_CONFIRM: STATUS_RESOLVED},

    "close": {STATUS_RESOLVED: STATUS_CLOSED, STATUS_PENDING: STATUS_CLOSED},  # 关单

    "reopen": {STATUS_CLOSED: STATUS_PROCESSING, STATUS_RESOLVED: STATUS_PROCESSING},  # 重开

    # 审批节点

    "approve": {STATUS_APPROVAL: STATUS_PENDING},   # 主管审批通过 → 进入待受理（SLA 从此刻起算）

    "reject": {STATUS_APPROVAL: STATUS_CLOSED},     # 主管驳回 → 关闭

}

class Ticket(Base):

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    no: Mapped[str] = mapped_column(String(32), unique=True, index=True, default="")

    title: Mapped[str] = mapped_column(String(200))

    description: Mapped[str] = mapped_column(Text, default="")

    category: Mapped[str] = mapped_column(String(32), default="其他")

    priority: Mapped[str] = mapped_column(String(16), default="medium")

    status: Mapped[str] = mapped_column(String(20), default=STATUS_PENDING, index=True)

    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # 提出者（代报修）：creator 是提交人，requester 是实际报修人

    requester_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True)

    # 模板自定义字段（JSON 对象）与合并目标

    custom_fields: Mapped[str] = mapped_column(Text, default="{}")

    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)

    channel: Mapped[str] = mapped_column(String(16), default="web")  # web/dingtalk/feishu/wecom/alert

    channel_chat_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    solution: Mapped[str] = mapped_column(Text, default="")

    # SLA

    sla_response_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sla_resolve_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    first_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sla_response_warned: Mapped[bool] = mapped_column(Boolean, default=False)

    sla_resolve_warned: Mapped[bool] = mapped_column(Boolean, default=False)

    sla_escalated: Mapped[bool] = mapped_column(Boolean, default=False)

    # SLA 挂起：挂起时快照剩余分钟，解挂时按工作日历顺延重算

    sla_suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sla_response_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)

    sla_resolve_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)

    sla_suspended_total: Mapped[int] = mapped_column(Integer, default=0)  # 累计挂起分钟（统计用）

    # ---- SLA 多维矩阵：复杂度评估 + 按单计时制 + 匹配到的模板快照 ----
    # 复杂度三维度（建单时由模板预置，接单后可调）
    complexity_impact: Mapped[str] = mapped_column(String(16), default="single")
    complexity_depth: Mapped[str] = mapped_column(String(16), default="standard")
    complexity_deps: Mapped[str] = mapped_column(String(16), default="none")
    complexity_band: Mapped[str] = mapped_column(String(16), default="simple")  # simple/normal/complex/hard
    # 计时制：business=5x8 工作日 / natural=7x24 连续（阻断性故障强制 natural）
    sla_calendar_mode: Mapped[str] = mapped_column(String(16), default="business")
    # 匹配到的模板（快照 id + 名称，便于统计与追溯）
    sla_template_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sla_template_name: Mapped[str] = mapped_column(String(64), default="")
    # 里程碑：模板 milestone_minutes>0 时写入截止时间；未在此前给出初步结论（首次响应）即算未达标
    sla_milestone_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_milestone_met: Mapped[bool] = mapped_column(Boolean, default=False)   # 已达标（首次响应早于截止）
    sla_milestone_missed: Mapped[bool] = mapped_column(Boolean, default=False)  # 已判定未达标（提醒+升级只做一次）
    # 等待外部输入：标记后自动挂起 SLA（快照剩余分钟），恢复时按剩余时间顺延
    waiting_external: Mapped[bool] = mapped_column(Boolean, default=False)
    waiting_reason: Mapped[str] = mapped_column(String(32), default="")  # vendor/customer/approval/other

    # 加急：员工扫码页一键加急；处理人队列 >2 单时对其他工程师可见可转办

    urgent: Mapped[bool] = mapped_column(Boolean, default=False)

    urgent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 预估处理时长（建单时从模板快照）：长耗时隔离/打散依据

    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0)

    # 转交标记：工单曾被改派/认领到当前处理人名下（「转交工单」筛选依据）

    transferred: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    creator: Mapped[User] = relationship(foreign_keys=[creator_id], lazy="joined")

    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id], lazy="joined")

    requester: Mapped[User | None] = relationship(foreign_keys=[requester_id], lazy="joined")

    followers: Mapped[list["TicketFollower"]] = relationship(

        cascade="all, delete-orphan", lazy="selectin", order_by="TicketFollower.id"

    )

    events: Mapped[list["TicketEvent"]] = relationship(

        back_populates="ticket", cascade="all, delete-orphan", lazy="selectin",

        order_by="TicketEvent.id",

    )

    rating: Mapped["Rating | None"] = relationship(back_populates="ticket", lazy="selectin", uselist=False)

    attachments: Mapped[list["Attachment"]] = relationship(

        cascade="all, delete-orphan", lazy="selectin", order_by="Attachment.id"

    )

    @property

    def is_open(self) -> bool:

        return self.status in (STATUS_PENDING, STATUS_PROCESSING, STATUS_CONFIRM, STATUS_APPROVAL)

    def to_dict(self) -> dict:

        import json

        suspended = self.sla_suspended_at is not None

        return {

            "id": self.id,

            "no": self.no,

            "title": self.title,

            "description": self.description,

            "category": self.category,

            "priority": self.priority,

            "status": self.status,

            "status_label": STATUS_LABELS.get(self.status, self.status),

            "priority_label": PRIORITY_LABELS.get(self.priority, self.priority),

            "priority_code": PRIORITY_CODES.get(self.priority, ""),

            "complexity": {
                "impact": self.complexity_impact,
                "depth": self.complexity_depth,
                "deps": self.complexity_deps,
                "score": complexity_score(self.complexity_impact, self.complexity_depth, self.complexity_deps),
                "band": self.complexity_band,
                "band_label": COMPLEXITY_BAND_LABELS.get(self.complexity_band, self.complexity_band),
            },

            "sla_calendar_mode": self.sla_calendar_mode or "business",

            "sla_template": (
                {"id": self.sla_template_id, "name": self.sla_template_name} if self.sla_template_id else None
            ),

            "creator": {"id": self.creator.id, "name": self.creator.name or self.creator.username} if self.creator else None,

            "assignee": ({"id": self.assignee.id, "name": self.assignee.name or self.assignee.username} if self.assignee else None),

            "requester": ({"id": self.requester.id, "name": self.requester.name or self.requester.username} if self.requester else None),

            "followers": [{"id": f.user_id, "name": (f.user.name or f.user.username) if f.user else "?"} for f in self.followers],

            "asset_id": self.asset_id,

            "channel": self.channel,

            "solution": self.solution,

            "custom_fields": json.loads(self.custom_fields or "{}"),

            "merged_into_id": self.merged_into_id,

            "urgent": bool(self.urgent),

            "transferred": bool(self.transferred),

            "estimated_minutes": self.estimated_minutes or 0,

            "attachments": [a.to_dict() for a in self.attachments],

            "sla_response_deadline": iso_z(self.sla_response_deadline),

            "sla_resolve_deadline": iso_z(self.sla_resolve_deadline),

            "sla_suspended": suspended,

            "sla_remaining_minutes": self.sla_resolve_remaining if suspended else None,

            # 里程碑（模板 milestone_minutes>0 才有值）：截止时间 + 达标/未达标状态
            "sla_milestone_deadline": iso_z(self.sla_milestone_deadline),

            "sla_milestone_met": bool(self.sla_milestone_met),

            "sla_milestone_missed": bool(self.sla_milestone_missed),

            # 等待外部输入（标记后自动挂起 SLA）
            "waiting_external": bool(self.waiting_external),

            "waiting_reason": self.waiting_reason or "",

            "first_responded_at": iso_z(self.first_responded_at),

            "resolved_at": iso_z(self.resolved_at),

            "closed_at": iso_z(self.closed_at),

            # 挂起期间 SLA 计时暂停，不产生超时状态

            "response_breached": bool(

                not suspended

                and self.sla_response_deadline

                and not self.first_responded_at

                and self.sla_response_deadline < utcnow()

            ),

            "resolve_breached": bool(

                not suspended

                and self.sla_resolve_deadline and self.sla_resolve_deadline < utcnow() and not self.resolved_at

            ),

            "created_at": iso_z(self.created_at),

            "updated_at": iso_z(self.updated_at),

        }

class TicketEvent(Base):

    """流转/评论/系统事件，全链路追溯。"""

    TYPE_CREATE = "create"

    TYPE_COMMENT = "comment"

    TYPE_TRANSITION = "transition"

    TYPE_SYSTEM = "system"

    TYPE_URGE = "urge"

    __tablename__ = "ticket_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)

    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    type: Mapped[str] = mapped_column(String(20))

    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)

    to_status: Mapped[str | None] = mapped_column(String(20), nullable=True)

    content: Mapped[str] = mapped_column(Text, default="")

    edited: Mapped[bool] = mapped_column(Boolean, default=False)  # 评论编辑标记

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="events")

    actor: Mapped[User | None] = relationship(lazy="joined")

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "type": self.type,

            "actor": ({"id": self.actor.id, "name": self.actor.name or self.actor.username} if self.actor else None),

            "from_status": self.from_status,

            "to_status": self.to_status,

            "content": self.content,

            "edited": self.edited,

            "created_at": iso_z(self.created_at),

        }

class TicketFollower(Base):

    """工单关注：工程师/主管跟单，状态变更与评论时收到通知。"""

    __tablename__ = "ticket_followers"

    __table_args__ = (UniqueConstraint("ticket_id", "user_id", name="uq_ticket_follower"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="followers")

    user: Mapped[User | None] = relationship(lazy="joined")

class Rating(Base):

    __tablename__ = "ratings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), unique=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    stars: Mapped[int] = mapped_column(Integer)  # 1-5

    comment: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="rating")
