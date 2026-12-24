"""请求/响应 Pydantic 模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.models.ticket import PRIORITIES

# ---- Auth ----

class LoginIn(BaseModel):

    username: str

    password: str

    # 后台访问安全密钥（管理员/工程师登录时随 URL 准入携带；员工登录无需）

    gate_key: str | None = None

class PasswordChangeIn(BaseModel):

    old_password: str = ""

    # 强度校验在端点层统一处理（security.validate_password，长度需大于 8 字符）

    new_password: str = Field(max_length=64)

# ---- Users ----

class UserCreate(BaseModel):

    username: str = Field(min_length=2, max_length=64)

    name: str

    role: str = "employee"

    department: str = ""

    email: str = ""

    phone: str = ""

    password: str = Field(default="", max_length=64)

    # 岗位（仅 engineer 生效）

    ops_type: str = "remote"

    # 类目权限（仅 engineer 生效；空 = 全部分类）

    category_scope: list[str] | None = None

class UserUpdate(BaseModel):

    name: str | None = None

    role: str | None = None

    department: str | None = None

    email: str | None = None

    phone: str | None = None

    is_active: bool | None = None

    password: str | None = None  # 管理员重置

    category_scope: list[str] | None = None  # 类目数据权限（空数组=全部）

    ops_type: str | None = None  # 岗位：remote/field/other

    status: str | None = None  # 在岗状态：on_duty/leave

    dept_admin: bool | None = None  # 部门管理员（员工）：可看本部门工单

# ---- Tickets ----

class TicketCreate(BaseModel):

    title: str = Field(min_length=2, max_length=200)

    description: str = ""

    category: str = "其他"

    priority: str = "medium"

    asset_id: int | None = None

    custom_fields: dict = Field(default_factory=dict)

    # 扫码建单：二维码标签 code（服务端解析标签，防客户端伪造位置/设备）

    qr_code: str | None = None

    # 提出者（代报修）：creator 是提交人，requester 是实际报修人

    requester_id: int | None = None

    # 优先级矩阵：影响范围 × 紧急程度（两者都填时自动计算 priority，覆盖手选值）

    impact: str | None = None   # individual / department / company

    urgency: str | None = None  # low / normal / high / critical

    # 复杂度评估：全部选填。不填时由分类模板预置带入（员工无需填写，不增加负担）
    complexity_impact: str | None = None  # single / dept / cross / all
    complexity_depth: str | None = None   # standard / diagnose / rebuild / architecture
    complexity_deps: str | None = None    # none / internal / vendor / multi

    # 软件安装申请：从软件目录选择，快照进 custom_fields（服务端校验，防伪造）

    software_id: int | None = None

    @field_validator("priority")

    @classmethod

    def _priority(cls, v: str) -> str:

        if v not in PRIORITIES:

            raise ValueError(f"优先级必须是 {PRIORITIES} 之一")

        return v

class TicketEditIn(BaseModel):

    """工单编辑：标题/描述/优先级/复杂度（留空 = 不修改）。"""

    title: str | None = Field(default=None, min_length=2, max_length=200)

    description: str | None = Field(default=None, max_length=8000)

    priority: str | None = None

    # 复杂度评估：工程师接单后可上调，改动会重算 SLA
    complexity_impact: str | None = None
    complexity_depth: str | None = None
    complexity_deps: str | None = None

    @field_validator("priority")

    @classmethod

    def _priority(cls, v: str | None) -> str | None:

        if v is not None and v not in PRIORITIES:

            raise ValueError(f"优先级必须是 {PRIORITIES} 之一")

        return v

class MergeIn(BaseModel):

    target_id: int

class TicketCommentIn(BaseModel):

    content: str = Field(min_length=1, max_length=4000)

class TicketTransitionIn(BaseModel):

    action: str

    note: str = ""

    solution: str = ""  # 完结（确认已解决）时的解决方案（内部归档）

class SlaSuspendIn(BaseModel):

    """SLA 挂起备注（体可整体省略为 {}）。"""

    note: str = ""

class WaitingIn(BaseModel):

    """等待外部输入：reason 决定时间线文案，note 为补充说明。

    reason 取值 vendor（等厂商）/ customer（等客户补充）/ approval（等审批）/ other。
    """

    reason: str = "other"

    note: str = ""

class AssignIn(BaseModel):

    engineer_id: int | None = None  # 缺省 = 当前用户（接单）

    reason: str = ""  # 改派必填原因（首派/自动派无需）

class BatchIdsIn(BaseModel):

    """批量操作工单 id 列表。"""

    ticket_ids: list[int]

class BatchAssignIn(BatchIdsIn):

    engineer_id: int

    reason: str = ""  # 改派原因（对已有处理人的单必填由 assign_ticket 校验）

class RatingIn(BaseModel):

    stars: int = Field(ge=1, le=5)

    comment: str = ""

# ---- Knowledge / Asset ----

class KnowledgeIn(BaseModel):

    title: str = Field(min_length=1, max_length=200)

    content: str = ""  # 解决方法

    problem: str = ""  # 问题描述

    category: str = "常见问题"

    tags: list[str] = []

    source: str = ""  # 信息来源（自述/官方文档/链接等）

    public_visible: bool = False

class AssetIn(BaseModel):

    asset_tag: str = Field(min_length=1, max_length=64)

    # 名称不再由用户填写：设备标识统一为「资产编号 + 品牌 + 型号」。
    # 列保留（老数据仍可读出、审计与通知文案兼容），新写入恒为空串。
    name: str = ""

    category: str = "电脑"

    location: str = ""

    status: str = "在用"

    owner_id: int | None = None

    note: str = ""

    ip_address: str = ""

    # 品牌与型号为设备管理的必填项（前端必填 + 后端校验，缺一即 400）
    model: str = Field(min_length=1, max_length=128)

    vendor: str = Field(min_length=1, max_length=64)

    driver_url: str = ""  # 驱动下载地址（打印机等设备）

    expire_date: str | None = None  # 到期日期 YYYY-MM-DD（维保/租期）

class AssetPartIn(BaseModel):

    part_type: str = Field(min_length=1, max_length=32)

    name: str = Field(min_length=1, max_length=128)

    sn: str = ""

    note: str = ""

    sort_order: int = 0

class AssetPartPatchIn(BaseModel):

    part_type: str = Field(min_length=1, max_length=32)

    name: str = Field(min_length=1, max_length=128)

    sn: str = ""

    note: str = ""

    sort_order: int = 0

# ---- Admin ----

class SlaRuleIn(BaseModel):

    priority: str

    response_minutes: int = Field(ge=1)

    resolve_minutes: int = Field(ge=1)

class SlaTemplateIn(BaseModel):

    """SLA 模板：复杂度档位 × 优先级 → 时限 + 计时制 + 里程碑。"""

    id: int | None = None

    name: str = Field(min_length=1, max_length=64)

    complexity_band: str = ""  # simple/normal/complex/hard；空 = 不限档位

    priority: str = ""         # 空 = 不限优先级

    response_minutes: int = Field(ge=1)

    resolve_minutes: int = Field(ge=1)

    calendar_mode: str = "business"  # business / natural

    milestone_minutes: int = Field(default=0, ge=0)

    escalate_to: str = "admin"       # admin / expert

    # 标签映射：这些分类的工单强制走本模板（优先级高于档位匹配）；空 = 不按分类匹配
    match_categories: list[str] = []

    sort: int | None = None

    enabled: bool = True

class RuleIdsIn(BaseModel):

    """分类分派规则 / 值班表通用结构。"""

    category: str = ""  # 值班表为空

    weekday: int | None = None  # 值班表 0-6

    engineer_ids: list[int] = []

    enabled: bool = True

class TemplateFieldIn(BaseModel):

    key: str

    label: str

    type: str = "text"  # text / textarea / select

    options: list[str] = []

    required: bool = False

    # 字段级联：{"field": "other_key", "in": ["值1"]} —— 参照字段值在 in 内才显示

    visible_if: dict | None = None

class TemplateIn(BaseModel):

    name: str = Field(min_length=1, max_length=64)

    category: str

    priority: str = "medium"

    fields: list[TemplateFieldIn] = []

    enabled: bool = True

    # 审批节点

    require_approval: bool = False

    # 预估处理时长（分钟）：长耗时隔离/打散依据

    estimated_minutes: int = Field(default=0, ge=0, le=24 * 60)

    # 复杂度预置：建单时自动带入工单（员工无需填写）
    complexity_impact: str = "single"
    complexity_depth: str = "standard"
    complexity_deps: str = "none"

# ---- 开放平台 ----

class WebhookIn(BaseModel):

    url: str = Field(min_length=8, max_length=500)

    secret: str = Field(min_length=8, max_length=128)

    events: list[str] = []

    enabled: bool = True

class WebhookUpdateIn(BaseModel):

    url: str | None = Field(default=None, min_length=8, max_length=500)

    secret: str | None = Field(default=None, min_length=8, max_length=128)

    events: list[str] | None = None

    enabled: bool | None = None

class ApiKeyIn(BaseModel):

    name: str = Field(min_length=1, max_length=64)

