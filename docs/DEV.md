# YiDesk 开发指南

> 面向要读代码或二次开发的人：目录结构、核心模块实现逻辑、数据库连接池与测试。使用与配置见 [README](../README.md) 和 [CONFIG.md](CONFIG.md)，部署见 [DEPLOY.md](DEPLOY.md)。

## 目录

- [目录结构](#目录结构)
- [核心模块实现逻辑](#核心模块实现逻辑)
- [数据库连接池](#数据库连接池)
- [测试](#测试)

## 目录结构

后端 FastAPI 分层（core/models/schemas/api/services/channels/jobs）+ 前端 Vue3 单页，关键文件与职责如下：

```
YiDesk/
├── backend/
│   ├── app/
│   │   ├── main.py          # 入口：初始化 DB（create_all + ensure_columns 补列）、挂路由、启动渠道与定时任务、托管前端
│   │   ├── core/
│   │   │   ├── config.py    # pydantic 模型加载 config.yaml（全部配置项 + 默认值；环境变量可覆盖）
│   │   │   ├── security.py  # JWT 签发/验证、bcrypt 密码哈希
│   │   │   ├── deps.py      # get_current_user / require_staff / require_admin 依赖
│   │   │   ├── permissions.py # 岗位权限矩阵（PERM_MATRIX：remote/field/other → 权限集合），require_perm 工厂
│   │   │   └── rate_limit.py  # 持久化频率限制（rate_hits 表：登录 / IM 免登 / gate 准入 / 查询码跟踪）
│   │   ├── models/
│   │   │   ├── user.py      # User（角色+岗位+类目权限+在岗状态）、三方身份绑定
│   │   │   ├── ticket.py    # Ticket（状态机 ACTIONS 字典 + SLA 字段 + 加急/转交标记）、TicketEvent（时间线）、TicketFollower
│   │   │   ├── system.py    # SlaRule/DispatchRule/DutyRule/TicketTemplate(审批+字段)/KeywordRule/DeptRoute/OutboxMessage/BackupPlan/BackupTarget
│   │   │   ├── knowledge.py # KnowledgeArticle + Asset（含 IP/型号）
│   │   │   ├── qr.py        # QrTag（位置码/设备码/指定派单码）
│   │   │   ├── webhook.py   # WebhookSubscription + WebhookDelivery（HMAC 签名投递）
│   │   │   ├── ledger.py / meeting.py / org.py / qr.py / rate_hit.py  # 软件许可·网络设备·合规 / 会议室 / 组织字典 / 二维码 / 频率限制
│   │   │   ├── upgrade.py   # 启动时 ensure_columns 补列与分类更名迁移（老库平滑升级）
│   │   │   └── ...
│   │   ├── schemas/         # Pydantic 请求/响应模型
│   │   ├── api/             # 路由层（见 API 概览）：含 public.py 公开只读接口（软件目录/FAQ/通用提单码）、alerts.py 监控告警入站（gate 准入在 gate.py）；
│   │   │                        工单路由按职责拆为 tickets.py（列表/建单/派单/合并/评价等核心）+ tickets_escalation / tickets_sla / tickets_follow / tickets_collab（加急转办、SLA 挂起、关注、协作操作），在 __init__.py 统一挂载
│   │   ├── services/
│   │   │   ├── ticket_service.py    # 工单状态机（apply_transition）+ 建单（审批/矩阵/关键词/字段校验）+ SLA 挂起恢复 + 加急
│   │   │   ├── v12_service.py       # 智能分派（粘性→加权→轮询 + 岗位路由 + 长耗时隔离 + 严格值班 + 部门路由）+ 相似识别 + 日报
│   │   │   ├── sla_service.py       # SLA 扫描：预警→升级→解决超时（跳过挂起中工单）
│   │   │   ├── notify_service.py    # Outbox 通知（IM/邮件）+ 关注者/提出者/部门管理员通知扇出
│   │   │   ├── intake_service.py    # IM 消息→建单（关键词/自动注册/审批跳过必填/进度查询）
│   │   │   ├── qr_service.py        # 扫码标签解析/建单覆盖/排队位次
│   │   │   ├── analytics_service.py # 数据看板聚合（区间+粒度分桶+环比）
│   │   │   ├── webhook_service.py   # Webhook HMAC 签名投递 + SSRF 防护 + 重试
│   │   │   ├── alert_service.py     # 监控告警转工单：Prometheus/Zabbix/通用 JSON 解析、指纹去重、恢复关单
│   │   │   ├── backup_service.py    # 三格式备份 + 恢复/导入 + 轮换 + 远程推送接线
│   │   │   ├── remote_backup.py     # 远程备份投递：FTPS / SMB / SFTP / WebDAV
│   │   ├── channels/        # 渠道适配：dingtalk(Stream)/feishu(WS)/wecom(回调+推送)/mail(SMTP)/pushplus(全平台推送)
│   │   └── jobs/            # APScheduler（12 个任务）：SLA扫描(60s)/Outbox重试(60s)/Webhook投递(60s)/备份扫描(5min)/延迟派单(60s)/会议提醒(1min)/巡检到期(6h)/日报/探活/许可预警/资产到期(09:05)/登录日志清理(03:10)
│   ├── tests/               # pytest 224 例（全功能覆盖，含权限矩阵/回环/跨期/审计/安全密钥门禁/越权运行时复核/监控告警/备份远程目标）
│   ├── data/                # helpdesk.db + attachments/ + backups/ + knowledge_images/
│   └── requirements.txt
├── frontend/                # Vue3 + TS + Element Plus + ECharts + Pinia
│   └── src/
│       ├── views/           # Login(含游客服务入口)/TicketList(工单列表)/TicketDetail/QrView(扫码报修+预约)/QrTag(标签制作)/Screen(实时大屏)/Analytics(数据看板)/Knowledge(常见问题)/PublicSoftwares(公开软件页)/PublicKnowledge(公开FAQ页)/MeetingManage(会议管理)/License/Device(内嵌 Asset、NetworkDevice 两个页签)/Compliance/Settings
│       ├── components/      # ModuleCard（设置页统一卡片）/BackupSettings/DispatchSettings/OpenPlatformSettings/OrgSettings/TemplateSettings
│       ├── layouts/ stores/ api/ utils/  # 主布局 / Pinia / HTTP+WS 封装 / 日期与设备工具
├── scripts/                 # ComplianceAgent.ps1（合规代理）、backup-sync.sh（备份同步）、seed_demo_data.py（演示数据）
├── Dockerfile + docker-compose.yml  # 容器化部署
├── config.example.yaml      # 配置模板（含全部注释）
├── docs/                    # 专题文档：DEPLOY.md 部署 / CONFIG.md 配置与使用 / DISPATCH.md 派单规则 / DEV.md 开发说明（本文档），以及 screenshots/
├── README.md                # 功能总览、快速开始、架构、权限、API 与常见问题
├── README.en.md             # 英文简介
├── CHANGELOG.md             # 开发历程、待开发计划与批次存档
└── LICENSE                  # MIT
```

## 核心模块实现逻辑

| 模块 | 实现逻辑 |
|---|---|
| **工单状态机** | `ACTIONS` 字典定义合法流转（from→to），`apply_transition` 统一入口：权限校验→状态变更→事件留痕→Webhook 发射→通知扇出。所有变更必经此入口 |
| **智能分派** | `pick_assignee` 四段链路：①关键词规则直派（建单时匹配）→ ②同类粘性（池内同类未结最多者，超 max_open 回退）→ ③weighted 算法（绩效打分，样本不足退回）→ ④轮询（当班优先）。池经过：请假过滤+类目权限+岗位路由+长耗时隔离+严格值班 五重过滤，每级池空自动回退上一级 |
| **SLA 引擎** | `sla_service.apply_sla()` 统一挂载（建单/改优先级/审批通过/重开四处）：`pick_template()` 四级匹配 阻断性→档位+优先级→档位→优先级→全局默认，写入响应/解决截止时间与 `sla_calendar_mode`。扫描任务每 60s 检查：预警→升级管理员→解决超时。挂起时快照剩余分钟并跳过扫描，恢复后按剩余时间顺延 |
| **SLA 复杂度评估** | 三维度各 1~4 分（影响范围/技术深度/协作环节），合计 3~12 映射四档：≤4 简单 / ≤7 常规 / ≤10 复杂 / 其余疑难。工单模板可预置，员工不填取预置值，工程师接单后可上调 |
| **按单计时制** | `business_time.add_business_minutes(start, minutes, mode)`：`business`=5×8 工作日历、`natural`=7×24 连续、空=回退全局 `work_hours.enabled`。阻断性（`priority=critical` / `complexity_impact=all` / 命中 `sla.force_natural_categories`）无论模板如何一律强制 `natural` |
| **岗位权限** | `PERM_MATRIX` 矩阵定义岗位→权限集合映射；`require_perm` 依赖注入到端点；前端按 `/auth/me` 的 perms 显隐菜单/按钮。后端为唯一执行点 |
| **优先级矩阵** | config `priority_matrix` 定义影响范围×紧急程度→优先级映射；建单时两者都填则自动计算覆盖手选值 |
| **审批节点** | 模板 `require_approval` → 建单入 `pending_approval` → admin 通过（SLA 起算+可触发 AD 任务）或驳回关闭 |
| **数据备份** | `BackupPlan` 定时计划 → `backup_service.run_due_plans` 每 5 分钟扫描 → 产出 zip/json/csv → keep_last 轮换；恢复走 RECOVER 确认+白名单文件名；备份产出后可按 `target_id` 经 `remote_backup` 推送到远端（FTPS/SMB3，凭据不回显） |
| **Webhook** | 事件先落 `webhook_deliveries` → 投递带 HMAC 签名 → 失败重试 5 次 → SSRF 防护（https+拒内网） |
| **数据看板** | `analytics_service.dashboard` 一次返回全部块（区间+粒度分桶+环比），解决类指标按 resolved_at 归属、时效剔除挂起、满意度按评价计入；权限按 category_scope 裁剪 |
| **安全密钥门禁** | 每账号一枚（`User.gate_key`，空=该账号未启用）。登录校验 `_check_gate`：已启用账号必须满足（Cookie `itops_gate` == SHA256(该账号密钥) 或 body `gate_key` 匹配）否则 403；准入 `/gate/{key}` 按用户表匹配后 302 种 HttpOnly Cookie（30 天）；重置接口 `secrets.token_urlsafe(24)` 写入用户行，重置仅影响该账号；旧版全局密钥首次访问 /gate 时自动迁移给 admin |

## 数据库连接池

连接池参数在 `backend/app/models/database.py` 中统一配置（SQLite 与 MySQL 同口径）：

| 参数 | 值 | 说明 |
|---|---|---|
| `pool_size` | 20 | 常驻连接数 |
| `max_overflow` | 30 | 高峰临时连接上限（合计峰值 50 连接） |
| `pool_recycle` | 3600 | 连接回收周期（秒），需小于 MySQL `wait_timeout` |
| `pool_timeout` | 30 | 借出等待超时（秒），超时抛 TimeoutError |
| `pool_pre_ping` | MySQL 开启 | 每次借出前探活，断连自动重建 |

调整建议：MySQL 侧 `max_connections` 应 ≥ 60（50 连接 + 管理余量）；连接数对应**并发数据库操作数**而非在线用户数（SQLAlchemy 按需借还）。

## 提交约定

- **每天最多提交一次**：一天的改动不随改随提交，先全部累积在工作区；等当天的任务全部完成，**次日**再提交并推送前一日的成果。同一天内已提交过就不要再提交，剩下的改动并入下一次。
- **任务未完成不提交**：如果前一日的任务还没做完，就暂时不提交，等任务完成后随当日成果一起提交；不要为了「按时提交」把半成品推进仓库。
- **合并同类修改统一提交**：同一主题的改动（如一批界面微调、同一功能的多次修补）先累积在工作区，全部完成并验证后合并为一笔提交，不要每改一处就提交一次。
- 不同主题的改动分开提交；单笔提交只做一件事，便于回溯与回滚。
- 提交信息格式：`类型(范围): 中文标题`，正文用一段中文说明「为什么改、改了什么」。
- 提交前必须验证：前端 `npx vite build` + `npx eslint .`，后端 `cd backend && .venv/bin/python -m pytest`。
- 汇报「已提交/已推送」前先核对 `git log --oneline -1`、`git status --short`、`git rev-list --left-right --count origin/master...HEAD`，不凭记忆宣称。

## 测试

```bash
cd backend && python -m pytest     # 224 passed
```

覆盖（按主题）：

- 工单全生命周期流转与越权拒绝；工单编辑/代报修/搜索合并/关注订阅；完结留痕分级必填（>1h 双必填/30min~1h 反馈必填/<30min 选填）
- SLA 预警/升级/挂起/解挂幂等
- 企微回调加解密回环；钉钉 webhook 域名白名单（SSRF）
- IM 自动注册与命令识别（含审批分类跳过必填）
- 统计与管理接口；数据看板（粒度分桶/区间环比/挂起剔除/关键词占比/类目权限/跨期解决）；统计时区口径（上海凌晨单计入今日新建）
- 二维码三种码建单/排队位次/粘性派单与超载回退；匿名扫码提交与设备码全员可见
- 算法派单/字段级联/类目权限
- Webhook 签名投递/开放 API/审批节点（含撤回与合并守卫）/AD 任务链路
- 监控告警转工单（禁用 404/令牌 401/Prometheus 去重/恢复关单/Zabbix 关联资产/处理中不自动关单）
- 岗位权限矩阵（403 矩阵/me.perms/资产回收/分派岗位路由）；改派必填原因与操作审计
- 导出仅管理员（非管理员一律 403）
- 数据备份与恢复（三格式/定时计划/JSON 回环含日期列还原/远程备份目标/防穿越）
- 扫码加急与一键转办（广播阈值/频控/池可见性）
- 会议室预约冲突/取消与提前结束/维修拦截/检查留痕/会议室码扫码数据；定期巡检到期扫描（到期建单并派现场运维 / 已有未结单不重复建单）
- 后台访问安全密钥（test_gate_key.py：staff 无密钥 403/带密钥 200/员工放行/gate 302+HttpOnly Cookie/更换后旧密钥与旧 Cookie 双失效）
- 员工/游客越权运行时复核（test_idor_runtime.py：员工打管理员资产与工单、游客打私密与开放接口，全部拒绝且数据不变）
