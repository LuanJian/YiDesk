"""SLA 规则、智能分派/值班/模板配置与出站消息队列（可靠投递 + 重试）。"""

from __future__ import annotations

import json

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text

from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base

from app.models.ticket import COMPLEXITY_BAND_LABELS, PRIORITY_LABELS

from app.models.user import iso_z, utcnow

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

def _loads_ids(raw: str | None) -> list[int]:

    try:

        return [int(x) for x in json.loads(raw or "[]")]

    except (ValueError, TypeError):

        return []

class SlaRule(Base):

    __tablename__ = "sla_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    priority: Mapped[str] = mapped_column(String(16), unique=True)  # low/medium/high/urgent

    response_minutes: Mapped[int] = mapped_column(Integer)

    resolve_minutes: Mapped[int] = mapped_column(Integer)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "priority": self.priority,

            "priority_label": PRIORITY_LABELS.get(self.priority, self.priority),

            "response_minutes": self.response_minutes,

            "resolve_minutes": self.resolve_minutes,

        }

class SlaTemplate(Base):
    """SLA 模板：复杂度档位 × 优先级 → 时限 + 计时制 + 里程碑。

    取代原「优先级 → 两个数字」的单维规则。匹配顺序见 sla_service.pick_template：
    分类白名单（强制 7×24）→ 标签映射 → 复杂度档位 → 全局默认。
    """

    __tablename__ = "sla_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(64))

    # 复杂度档位：simple/normal/complex/hard；空串 = 不限档位（按优先级匹配）
    complexity_band: Mapped[str] = mapped_column(String(16), default="")

    # 优先级：low/medium/high/urgent/critical；空串 = 不限优先级
    priority: Mapped[str] = mapped_column(String(16), default="")

    response_minutes: Mapped[int] = mapped_column(Integer)

    resolve_minutes: Mapped[int] = mapped_column(Integer)

    # 计时制：business=5×8 工作日 / natural=7×24 连续
    calendar_mode: Mapped[str] = mapped_column(String(16), default="business")

    # 里程碑：多少分钟内必须给出初步结论（0 = 不设里程碑）
    milestone_minutes: Mapped[int] = mapped_column(Integer, default=0)

    # 超时转给谁：expert（专家组，即升级动作）/ admin（管理员）
    escalate_to: Mapped[str] = mapped_column(String(16), default="admin")

    # 标签→模板映射：命中的工单分类（逗号分隔），优先级高于档位/优先级匹配。
    # 例：网络故障类强制走「阻断性故障」模板。空 = 不按分类匹配。
    match_categories: Mapped[str] = mapped_column(String(255), default="")

    sort: Mapped[int] = mapped_column(Integer, default=0)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "complexity_band": self.complexity_band or None,
            "complexity_band_label": COMPLEXITY_BAND_LABELS.get(self.complexity_band, None),
            "priority": self.priority or None,
            "priority_label": PRIORITY_LABELS.get(self.priority, None),
            "response_minutes": self.response_minutes,
            "resolve_minutes": self.resolve_minutes,
            "calendar_mode": self.calendar_mode or "business",
            "milestone_minutes": self.milestone_minutes or 0,
            "escalate_to": self.escalate_to or "admin",
            "match_categories": [c for c in (self.match_categories or "").split(",") if c.strip()],
            "sort": self.sort,
            "enabled": self.enabled,
        }

class DispatchRule(Base):

    """智能分派：分类 → 工程师列表（按工单 ID 取模轮询）。"""

    __tablename__ = "dispatch_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    category: Mapped[str] = mapped_column(String(32), unique=True)

    engineer_ids: Mapped[str] = mapped_column(Text, default="[]")  # JSON [int]

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    @property

    def engineer_ids_list(self) -> list[int]:

        return _loads_ids(self.engineer_ids)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "category": self.category,

            "engineer_ids": _loads_ids(self.engineer_ids),

            "enabled": self.enabled,

        }

class DutyRule(Base):

    """值班表：weekday → 工程师列表（0=周一 … 6=周日）。"""

    __tablename__ = "duty_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    weekday: Mapped[int] = mapped_column(Integer, unique=True)  # 0-6

    engineer_ids: Mapped[str] = mapped_column(Text, default="[]")  # JSON [int]

    @property

    def engineer_ids_list(self) -> list[int]:

        return _loads_ids(self.engineer_ids)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "weekday": self.weekday,

            "weekday_label": WEEKDAY_LABELS[self.weekday],

            "engineer_ids": _loads_ids(self.engineer_ids),

        }

class KeywordRule(Base):

    """关键词派单规则：标题/描述命中关键词 → 直派指定工程师。

    priority 数值越小越先匹配。

    """

    __tablename__ = "keyword_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(64), default="")

    keywords: Mapped[str] = mapped_column(Text, default="")  # 逗号/顿号分隔

    target_engineer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    priority: Mapped[int] = mapped_column(Integer, default=100)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    note: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @property

    def keyword_list(self) -> list[str]:

        return [k.strip() for k in self.keywords.replace("，", ",").split(",") if k.strip()]

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "name": self.name,

            "keywords": self.keyword_list,

            "target_engineer_id": self.target_engineer_id,

            "priority": self.priority,

            "enabled": self.enabled,

            "note": self.note,

            "created_at": iso_z(self.created_at),

        }

class DeptRoute(Base):

    """组织架构路由：提单部门 → 工程师列表（部门内轮询/加权），优先于分类规则。"""

    __tablename__ = "dept_routes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    department: Mapped[str] = mapped_column(String(64), unique=True)

    engineer_ids: Mapped[str] = mapped_column(Text, default="[]")  # JSON [int]

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    @property

    def engineer_ids_list(self) -> list[int]:

        return _loads_ids(self.engineer_ids)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "department": self.department,

            "engineer_ids": _loads_ids(self.engineer_ids),

            "enabled": self.enabled,

        }

class TicketTemplate(Base):

    """工单模板：分类对应的自定义字段定义。fields JSON: [{key,label,type,options,required,visible_if}]"""

    __tablename__ = "ticket_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(64))

    category: Mapped[str] = mapped_column(String(32), index=True)

    priority: Mapped[str] = mapped_column(String(16), default="medium")

    fields: Mapped[str] = mapped_column(Text, default="[]")  # JSON

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # 审批节点：提交后需主管审批，通过才进入待受理

    require_approval: Mapped[bool] = mapped_column(Boolean, default=False)

    # AD 联动：审批通过后触发的脚本名（限授权目录内 .ps1，由域内代理执行）

    # 预估处理时长（分钟）：长耗时隔离/打散依据；0 = 未设置

    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0)

    # 复杂度预置：建单时自动带入工单（员工无需填写），工程师接单后可上调
    complexity_impact: Mapped[str] = mapped_column(String(16), default="single")
    complexity_depth: Mapped[str] = mapped_column(String(16), default="standard")
    complexity_deps: Mapped[str] = mapped_column(String(16), default="none")

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "name": self.name,

            "category": self.category,

            "priority": self.priority,

            "fields": json.loads(self.fields or "[]"),

            "enabled": self.enabled,

            "require_approval": self.require_approval,

            "estimated_minutes": self.estimated_minutes,

            "complexity_impact": self.complexity_impact or "single",

            "complexity_depth": self.complexity_depth or "standard",

            "complexity_deps": self.complexity_deps or "none",

        }

class OutboxMessage(Base):

    """出站通知：先落库再投递，失败自动重试（后台任务每分钟扫一次）。"""

    STATUS_PENDING = "pending"

    STATUS_SENT = "sent"

    STATUS_FAILED = "failed"

    __tablename__ = "outbox_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    channel: Mapped[str] = mapped_column(String(16))  # dingtalk/feishu/wecom

    receiver_id: Mapped[str] = mapped_column(String(128))  # 平台侧 userid/open_id

    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)

    title: Mapped[str] = mapped_column(String(200), default="")

    content: Mapped[str] = mapped_column(Text, default="")

    url: Mapped[str] = mapped_column(String(500), default="")  # 卡片跳转链接

    status: Mapped[str] = mapped_column(String(16), default=STATUS_PENDING, index=True)

    attempts: Mapped[int] = mapped_column(Integer, default=0)

    last_error: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "channel": self.channel,

            "receiver_id": self.receiver_id,

            "ticket_id": self.ticket_id,

            "title": self.title,

            "content": self.content,

            "status": self.status,

            "attempts": self.attempts,

            "last_error": self.last_error,

            "created_at": iso_z(self.created_at),

        }

class BackupPlan(Base):

    """备份定时计划：多条并存，按频率/时间自动产出备份文件并按 keep_last 轮换。"""

    __tablename__ = "backup_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(64))

    format: Mapped[str] = mapped_column(String(16), default="sqlite")  # sqlite/json/csv

    frequency: Mapped[str] = mapped_column(String(16), default="daily")  # daily/weekly/monthly

    time: Mapped[str] = mapped_column(String(5), default="02:00")  # HH:MM（公司时区）

    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)  # weekly：0=周一…6=周日

    month_day: Mapped[int | None] = mapped_column(Integer, nullable=True)  # monthly：1-28

    keep_last: Mapped[int] = mapped_column(Integer, default=10)

    # 远程推送目标（空 = 仅本地备份）；备份产出后按此目标推送
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    last_run_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # 当地日期，防同日重跑

    last_error: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "name": self.name,

            "format": self.format,

            "frequency": self.frequency,

            "time": self.time,

            "weekday": self.weekday,

            "month_day": self.month_day,

            "keep_last": self.keep_last,

            "target_id": self.target_id,

            "enabled": self.enabled,

            "last_run_at": iso_z(self.last_run_at),

            "last_run_date": self.last_run_date,

            "last_error": self.last_error,

            "created_at": iso_z(self.created_at),

        }

class BackupTarget(Base):

    """远程备份目标：FTPS / SMB / SFTP / WebDAV 远端地址（均为加密传输），立即备份与定时计划均可推送。

    凭据仅存服务端：连接需明文口令，故存明文（与 SMTP/PushPlus 口径一致），
    接口回显一律只给「已配置」布尔，绝不返回口令材料。数据库文件含敏感信息，需妥善保管。

    """

    __tablename__ = "backup_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(64))

    protocol: Mapped[str] = mapped_column(String(16))  # ftp（FTPS）/ smb（SMB3）/ sftp（SSH）/ webdav（HTTPS），不提供明文 FTP

    host: Mapped[str] = mapped_column(String(255))

    port: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 留空按协议默认（FTPS 21 / SMB 445 / SFTP 22 / WebDAV 443）

    encrypted: Mapped[bool] = mapped_column(Boolean, default=True)  # 恒为 True：仅支持加密传输；列保留以兼容旧库，投递时不读取

    username: Mapped[str] = mapped_column(String(128))

    password: Mapped[str] = mapped_column(String(256), default="")  # 仅存服务端，绝不回显

    remote_path: Mapped[str] = mapped_column(String(255), default="/")  # 远端存放目录

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    last_error: Mapped[str] = mapped_column(Text, default="")

    last_push_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "name": self.name,

            "protocol": self.protocol,

            "host": self.host,

            "port": self.port,

            "username": self.username,

            "password_set": bool(self.password),

            "remote_path": self.remote_path,

            "enabled": self.enabled,

            "last_error": self.last_error,

            "last_push_at": iso_z(self.last_push_at),

            "created_at": iso_z(self.created_at),

        }
