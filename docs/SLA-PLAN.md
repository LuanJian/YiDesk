# SLA 多维矩阵方案

> 目标：把 SLA 从「按优先级一刀切的两个数字」升级为「复杂度矩阵 + 按单选择计时制 + 里程碑 + 自动挂载 + 分层考核 + 复发率」。
>
> **阶段 1 已实施（2026-12-23）**：优先级五档、复杂度评估、SLA 模板矩阵、按单计时制、分类白名单、统一挂载。
> **阶段 2 / 3 已实施（2026-12-24）**：里程碑（提醒 + 自动升级 + 达成率统计）、`escalate_to` 生效、等待外部输入自动挂起、标签→模板映射、分层考核、复发率。

---

## 一、现状盘点

### 已经具备（不重做）

| 能力 | 位置 | 说明 |
|---|---|---|
| 工作日历计时 | `services/business_time.py` | `add_business_minutes` / `business_minutes_between`，支持 workdays、holidays、extra_workdays（调休），5×8 与 7×24 算法都有 |
| 挂起 / 解挂 | `ticket_service.suspend_sla/resume_sla`、`POST /api/tickets/{id}/sla-suspend` | 挂起时快照剩余分钟，解挂按日历顺延；`sla_suspended_total` 累计时长 |
| 统计剔除挂起 | `analytics_service._resolve_minutes`、`v12_service:338` | 解决时长已减 `sla_suspended_total` |
| 超时预警 + 升级 | `sla_service.scan` | 剩余 20% 预警、响应超时升级管理员、解决超时提醒 |
| 升级动作 | `POST /api/tickets/{id}/escalate` | 手动升级 |
| 重开统计 | `analytics_service`（按工程师） | `reopen_rate` = 重开事件数 / 已解决数 |

### 当前短板

1. **SLA 只由优先级决定**：`sla_rules` 表只有 `priority → response_minutes / resolve_minutes` 四行。同为"高"的「重置密码」和「数据库主从切换失败」时限完全相同。
2. **工作日历是全局开关**：`sla.work_hours.enabled` 一刀切，不能按工单选择 5×8 或 7×24。
3. **无复杂度维度**：模型、表单、库里都没有「影响范围 / 技术深度 / 协作环节」之类的字段。
4. **挂起只有手动**：靠工程师记得点按钮，没有「状态变成等待外部输入就自动暂停」。
5. **无里程碑**：只看最终解决时间，没有「24 小时内必须给初步结论」的检查点。
6. **无标签→模板映射**：SLA 模板不能按分类 / 关键词 / 部门自动挂载。
7. **考核不分层**：`analytics` 的 `response_sla_rate` 只给总体和按工程师，没有按优先级 / 分类分层，简单工单会稀释复杂工单的超时。
8. **无复发率**：只有「重开率」（同一工单被重开），没有「7 天内同一问题重新开单率」。

---

## 二、目标模型

### 2.1 复杂度评估（可量化，三级打分）

新增三个维度，建单时评估，落在工单上：

| 维度 | 取值 | 权重示例 |
|---|---|---|
| 影响范围 `impact` | 单人 / 单部门 / 跨部门 / 全公司 | 1 / 2 / 3 / 4 |
| 技术深度 `depth` | 标准化操作 / 需排查 / 需改造 / 架构级 | 1 / 2 / 3 / 4 |
| 协作环节 `deps` | 无需协作 / 内部协作 / 需外部厂商 / 多厂商+审批 | 1 / 2 / 3 / 4 |

`complexity_score = impact + depth + deps`（3~12 分），映射到复杂度档位：

- **简单**（3~4）：高频标准操作（重置密码、装软件）
- **常规**（5~7）：需排查的常见故障
- **复杂**（8~10）：跨系统、需协作
- **疑难**（11~12）：架构级、多厂商

> 评估方式：**模板预置为主 + 建单时可调**。分类模板里为常见问题预设三维度值（如「账号权限」预置 1/1/1），工程师接单后可上调。不强制员工填。

### 2.2 SLA 模板矩阵

新增 `sla_templates` 表，替代（或并存于）现有 `sla_rules`：

| 字段 | 说明 |
|---|---|
| `name` | 模板名，如「标准操作-业务时间」「金融级-连续计时」 |
| `complexity_band` | 简单 / 常规 / 复杂 / 疑难 |
| `priority` | 可选，留空 = 不限优先级（与复杂度组合匹配） |
| `response_minutes` / `resolve_minutes` | 时限（按下面的计时制解释） |
| `calendar_mode` | `business`（5×8）/ `natural`（7×24） |
| `milestone_minutes` | 首个里程碑：多少分钟内必须给出初步结论（0=关闭） |
| `escalate_to` | 超时转给谁：`expert_group` / 指定工程师 / 管理员 |
| `enabled` | 启用 |

**匹配顺序**（建单时）：标签规则命中 → 分类+复杂度精确匹配 → 复杂度档位兜底 → 全局默认。

示例配置：

| 模板 | 档位 | 响应 | 解决 | 计时 | 里程碑 |
|---|---|---|---|---|---|
| 标准操作 | 简单 | 10min | 60min | 5×8 | — |
| 常规故障 | 常规 | 30min | 4h | 5×8 | 2h |
| 复杂协作 | 复杂 | 60min | 1 工作日 | 5×8 | 4h |
| 疑难攻关 | 疑难 | 60min | 3 工作日 | 5×8 | 24h |
| 阻断性故障 | 任意 | 15min | 4h | **7×24** | 1h |

> 阻断性 = `impact == 全公司` **或** 优先级 urgent，强制 `natural` 计时，覆盖档位模板。

### 2.3 按单选择计时制

工单新增 `sla_calendar_mode`（`business` / `natural`），建单时由模板写入，`business_time` 的 `add_business_minutes` 增加 `mode` 参数按单判断，不再只读全局开关。

### 2.4 自动挂起

在状态机之外引入「等待外部输入」子状态（不新增主状态，避免影响现有流转）：

- 新增工单字段 `waiting_external`（bool）+ `waiting_reason`
- 工程师可标记「等待厂商 / 等待客户补日志 / 等待审批」，此时自动调用现有 `suspend_sla`
- 收到回复 / 手动恢复时自动 `resume_sla`
- 权限：工程师及以上；每次切换写事件留痕

### 2.5 里程碑检查点

- 模板带 `milestone_minutes`，建单时算 `sla_milestone_deadline`
- `sla_service.scan` 增加一档：到点未填「初步结论」→ 提醒处理人 + 记 `milestone_missed`
- 工单新增 `first_conclusion_at`（首次填写初步结论的时间）+ `first_conclusion`（文本）
- 里程碑不达标不进「解决超时」，但计入分层考核的独立指标

### 2.6 标签 → SLA 模板映射

复用现有 `keyword_rules` 的思路，新增映射表或用规则表：

| 匹配维度 | 说明 |
|---|---|
| 分类 | 如「网络故障」→ 复杂协作模板 |
| 关键词 | 如「支付接口」→ 金融级模板 |
| 部门 | 如「财务部」提单 → 提高一档 |

优先级：关键词 > 分类 > 部门 > 复杂度兜底。

### 2.7 分层考核

`analytics` 增加两个分组视图：

- **按优先级 × 复杂度**：P0-P4（当前 low/medium/high/urgent 四档，可按需扩成 5 档）各自的达成率
- **按分类**：每类的达成率 + 平均解决时长

前端「数据看板」增加「SLA 分层」卡片：总体 / 按优先级 / 按复杂度 / 按分类 四张表并列，明确标注"总体均值仅作参考"。

### 2.8 复发率

新增指标 `recurrence_rate`：**7 天内同一发起人 + 同一分类 + 相似标题关键词** 的重新开单比例。

- 实现：建单时比对近 7 天同 creator 的已关闭工单，标题归一化（去标点空格）后完全相同或关键词重合 ≥ 阈值即判定复发
- 落库 `recurrence_of_id`（指向原单），统计时按原单归组
- 考核口径：`recurrence_rate` 与 `resolution_sla_rate` 并列展示，附提示"达标率高但复发率也高 = 难度分级低估"

---

## 三、分阶段实施

### 阶段 1：矩阵与计时制（核心，先做）

1. 工单表加 `impact` / `depth` / `deps` / `complexity_band` / `sla_calendar_mode`
2. 新建 `sla_templates` 表 + 迁移 + 初始化默认五条模板
3. `business_time` 支持按单 `mode`
4. 建单时按模板挂载 SLA；阻断性强制 `natural`
5. 模板配置界面（设置 → 智能分派 → SLA 模板，替换现有四行表格）

### 阶段 2：里程碑 + 自动挂起

6. `first_conclusion` / `sla_milestone_deadline` + 扫描提醒
7. `waiting_external` 标记 + 自动挂起/恢复
8. 工单详情页显示里程碑与挂起状态

### 阶段 3：标签映射 + 分层考核 + 复发率

9. 标签 → 模板映射配置
10. analytics 分层分组 + 前端看板卡片
11. 复发率计算与展示

---

## 四、已确认的决策（2026-12-23）

1. **优先级**：扩成五档，新增 `critical`（P0 阻断）。五档由高到低：P0 阻断 / P1 紧急 / P2 高 / P3 中 / P4 低
2. **复杂度评估**：模板预置 + 建单可调，不增加员工负担。员工建单不填则取分类模板预置值，工程师接单后可上调
3. **旧表去留**：新建 `sla_templates` 完全替代。`sla_rules` 保留但仅在模板表为空时作为兜底
4. **阻断性判定**：`优先级=critical` 或 `影响范围=all(全公司)` 或 `分类在 force_natural_categories 白名单`，三者任一即强制 7×24
5. **里程碑未达标**：提醒 + 统计 + 自动升级（阶段 2 实施）
6. **节奏**：分阶段逐步完成——阶段 1 已完成，阶段 2/3 待实施

## 五、阶段 1 实施结果（2026-12-23）

### 语义速查（原「SLA 模板」表格下方的前端说明文字，已从界面移除）

- **计时制**：高难度非紧急用 5×8 工作日（避免周末无效超时）；阻断性故障（优先级=阻断 / 影响范围=全公司 / 分类白名单）一律强制 7×24
- **里程碑**：多少分钟内必须给出初步结论，`0` = 不设
- **匹配顺序**：阻断性 → 档位+优先级 → 档位 → 优先级 → 全局默认（同级内按 `sort`、`id` 升序取第一条启用模板）

### 实测验证

同为 **P2 高** 优先级的三张单，因复杂度不同拿到完全不同的 SLA：

| 工单 | 优先级 | 复杂度 | 匹配模板 | 计时制 | 解决时限 |
|---|---|---|---|---|---|
| 重置密码 | P2 高 | 简单(3) | 标准操作 | 5×8 工作日 | 当天 +1h |
| 数据库主从切换失败 | P2 高 | 疑难(11) | 疑难攻关 | 5×8 工作日 | 跨周末 +3 工作日 |
| 全公司断网 | P0 阻断 | 简单(3) | 阻断性故障 | **7×24 连续** | 当天 +2h |

### 落地清单

- 五档优先级：`PRIORITIES` / `PRIORITY_LABELS` / `PRIORITY_CODES`；前端 `PRIORITY_LABELS` 遍历处自动获得五档
- 复杂度：工单表 4 列（impact/depth/deps/band）+ 工单模板 3 列预置 + `complexity_score()` / `complexity_band()`
- SLA 模板：`sla_templates` 表 + 5 条默认种子 + `GET/PUT /api/admin/sla-templates`
- 统一挂载：`sla_service.apply_sla()` 替换建单/改优先级/审批通过/重开四处；`pick_template()` 四级匹配
- 按单计时制：`business_time.add_business_minutes(..., mode)` 支持 `business`/`natural`
- 分类白名单：`sla.force_natural_categories`（config.yaml）
- 前端：SLA 模板可编辑表格（新增/删除行、档位/优先级/计时制/里程碑下拉）
- 测试：`test_sla_matrix.py` 8 个用例；全套 233 passed

---

## 六、对现有功能的兼容

- `sla_rules` 的四条配置会在迁移时转成四条模板（简单档），老工单的 `sla_response_deadline` 不动
- `work_hours.enabled` 保留为「默认计时制」，单张工单的 `sla_calendar_mode` 为空时回退到它
- 现有挂起接口、`sla_suspended_total` 统计口径全部复用
- 现有 `analytics` 的总体达成率字段保留不变，新增分层字段

---

## 七、阶段 2 / 3 实施结果（2026-12-24）

此前 `milestone_minutes` 与 `escalate_to` 是「能存、能编辑，但没有任何代码读取」的半成品。本节记录把它们接上逻辑的改动。

### 7.1 里程碑（阶段 2）

- **数据**：工单新增 `sla_milestone_deadline` / `sla_milestone_met` / `sla_milestone_missed`（`upgrade.py` 幂等加列）
- **挂载**：`apply_sla()` 读取模板 `milestone_minutes`，`>0` 才写入截止时间（0 = 不设），并重置达标/未达标标记
- **判定**（`sla_service.scan()` 第 4 段，每 60 秒）：
  - 已首次响应且早于截止 → `met=True`
  - 已首次响应但晚于截止 → `missed=True`（只记录，不再打扰）
  - 未响应且已过截止 → `missed=True`，**提醒处理人 + 按 `escalate_to` 自动升级**（各一次，靠 `missed` 标记幂等）
- **统计**：`analytics.summary` 新增 `milestone_total` / `milestone_rate`；看板加「里程碑达成率」指标卡
- **语义**：里程碑 = 「多少分钟内必须给出初步结论」，判定口径取**首次响应时间**

### 7.2 escalate_to 生效（阶段 2）

- 新增 `sla_service._escalation_targets()`：读工单匹配到的模板 `escalate_to`
  - `admin`（默认）→ 全部在职管理员
  - `expert` → 管理员 + `role=engineer 且 ops_type=other` 的在职工程师（即「疑难专家组」）+ 当前处理人
- 响应超时升级与里程碑未达标升级都改走这个函数（此前硬编码只发管理员）
- 前端 SLA 模板表新增「升级对象」下拉

### 7.3 等待外部输入 = 自动挂起（阶段 2）

- 工单新增 `waiting_external` / `waiting_reason`（`vendor` 等厂商 / `customer` 等客户 / `approval` 等审批 / `other`）
- `ticket_service.mark_waiting()` / `clear_waiting()`：复用既有 `suspend_sla` / `resume_sla`，标记时自动快照剩余分钟，清除时按剩余时间顺延
- 端点：`POST /tickets/{id}/waiting`、`POST /tickets/{id}/waiting-clear`
- 时间线额外写一条说明事件（「等待外部输入：等厂商（HP 3 天内上门）」），比单纯「SLA 挂起」可读
- 前端：工单详情的「挂起 SLA」按钮改为下拉——「仅挂起（不标记原因）」/「等待外部输入 · 等厂商/等客户/等审批」；已标记时按钮显示「等待中 · 等厂商」

### 7.4 标签→模板映射（阶段 3）

- `sla_templates` 新增 `match_categories`（逗号分隔的分类列表）
- `pick_template()` 匹配顺序插入第 2 级：**阻断性 → 分类映射 → 档位+优先级 → 档位 → 优先级 → 全局默认**
- 用途：让某个分类强制走某个模板（如「网络故障」一律走阻断性模板），不受复杂度档位影响
- 前端 SLA 模板表新增「分类映射」多选下拉

### 7.5 分层考核（阶段 3）

- `analytics.engineers[]` 每行新增 `tiers`：按复杂度档位分组的解决数 / 响应达标率 / 解决达标率 / 重开率
- 目的：防止简单工单稀释复杂工单的超时——「简单档 100% 达标」不能掩盖「疑难档 40% 达标」
- 前端：处理人明细表加展开行，子表展示各档位指标；达标率 <70% 红、<90% 橙

### 7.6 复发率（阶段 3）

- `analytics.recurrence`：`{ total, recurred, rate, window_days: 7 }`
- 判定：本区间新建的工单中，同一发起人在 7 天内对同一分类已开过单的比例
- **与重开率的区别**：重开是同一张单被重新打开；复发是问题没解决、用户又开了一张新单
- 前端：指标卡下方一条提示条，显示「复发率 62.5% · 5/8 单为 7 天内同人同分类重复报修」

### 7.7 顺带修复的既有 bug

- **SLA 模板无法新增**：`PUT /api/admin/sla-templates` 的新建分支未把新行 id 收进 `keep` 集合，收尾的「删除不在 keep 里的行」会把刚建的模板当场删掉——前端「新增模板」保存后消失。修复为先赋值再 `flush()` 取 id、再 `keep.add()`。此问题在阶段 2 开发中被测试用例暴露

### 7.8 测试

新增 `tests/test_sla_phase2.py` 9 个用例：里程碑写入/达标/未达标+幂等、escalate_to 目标解析、等待外部输入挂起恢复、reason 校验、分类映射覆盖档位、analytics 三个新块、复发率判定。全套 **242 passed**。
