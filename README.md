# YiDesk

对接**钉钉 / 飞书 / 企业微信**的企业内部 IT 工单台。员工在 IM 里发一条消息即可报修，IT 团队在 Web 管理台受理、流转、闭环，配套 SLA 超时催办、满意度评价、统计看板、知识库与轻量资产关联。

## 关于 YiDesk（命名含义）

**YiDesk = 驿（Yì）+ Desk（服务台）**。驿，取自「驿站」——中国古代传递官方文书的节点：文书抵达驿站，登记、分拣、派送、回执归档，全程留痕可查。工单亦是如此：员工的问题送达 YiDesk，在此受理、指派、处理、评价、归档——一座连接员工与 IT 团队的数字驿站。界面与产品名统一使用 **YiDesk**，中文语境下亦可直接称「驿站」。

> 面向场景：公司内部 IT 服务台。纯内网部署可用（钉钉/飞书免公网回调），单进程单端口即可运行。
>
> **本文与 [docs/DEPLOY.md](docs/DEPLOY.md) 构成完整说明**：本文覆盖功能总览、架构、各功能配置与使用、API、测试、路线图与常见问题；安装部署与三平台开通见 [docs/DEPLOY.md](docs/DEPLOY.md)。

---

## 目录

- [界面预览](#界面预览)
- [功能总览](#功能总览)（[工单与派单](#工单与派单) / [员工触达与 IM 集成](#员工触达与-im-集成) / [二维码与现场服务](#二维码与现场服务) / [台账与运维场景](#台账与运维场景) / [数据与可视化](#数据与可视化) / [平台集成与数据安全](#平台集成与数据安全) / [权限与安全](#权限与安全)）
- [系统亮点](#系统亮点)
- [系统架构](#系统架构)
- [快速开始与部署](#快速开始与部署)（详见 [docs/DEPLOY.md](docs/DEPLOY.md)：生产部署 / Docker / 三平台接入）
- [各功能配置与使用](#各功能配置与使用)
- [工单派单规则总览](#工单派单规则总览)
- [API 概览](#api-概览)
- [目录结构](#目录结构与模块实现逻辑)
- [MySQL 迁移](#mysql-迁移演练指南上线前必做)
- [压力测试与容量](#压力测试与容量建议)
- [测试](#测试)
- [安全设计要点](#安全设计要点)
- [常见问题](#常见问题)
- [开发路线图](#开发路线图)
- [许可证](#许可证)
- [变更历史](CHANGELOG.md)

---

## 界面预览

> 按实际使用流程排列：登录 → 工单受理 → 大屏与看板 → 台账与现场 → 会议与审计 → 系统配置 → 游客自助。16:9 视口实拍。下方另有**手机端扫码（9:16 视口）**小节。

<table>
  <tr>
    <td align="center"><b>登录页</b><br><img src="docs/screenshots/login.png" alt="登录页" width="100%" /></td>
    <td align="center"><b>工单列表</b><br><img src="docs/screenshots/tickets.png" alt="工单列表" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>工单详情</b><br><img src="docs/screenshots/ticket-detail.png" alt="工单详情" width="100%" /></td>
    <td align="center"><b>实时大屏</b><br><img src="docs/screenshots/screen.png" alt="实时大屏" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>数据看板</b><br><img src="docs/screenshots/analytics.png" alt="数据看板" width="100%" /></td>
    <td align="center"><b>设备管理</b><br><img src="docs/screenshots/devices.png" alt="设备管理" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>软件管理（软件列表）</b><br><img src="docs/screenshots/softwares.png" alt="软件管理" width="100%" /></td>
    <td align="center"><b>常见问题</b><br><img src="docs/screenshots/knowledge.png" alt="常见问题" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>标签制作</b><br><img src="docs/screenshots/qr-tags.png" alt="标签制作" width="100%" /></td>
    <td align="center"><b>合规检查</b><br><img src="docs/screenshots/compliance.png" alt="合规检查" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>会议管理（综合统计）</b><br><img src="docs/screenshots/meetings.png" alt="会议管理" width="100%" /></td>
    <td align="center"><b>会议管理（会议室台账）</b><br><img src="docs/screenshots/meetings-rooms.png" alt="会议室台账" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>操作审计</b><br><img src="docs/screenshots/audit.png" alt="操作审计" width="100%" /></td>
    <td align="center"><b>系统设置（消息推送）</b><br><img src="docs/screenshots/settings-push.png" alt="消息推送" width="100%" /></td>
  </tr>
  <tr>
    <td align="center"><b>游客 · 软件列表</b><br><img src="docs/screenshots/public-softwares.png" alt="游客软件列表" width="100%" /></td>
    <td align="center"><b>游客 · 常见问题</b><br><img src="docs/screenshots/public-knowledge.png" alt="游客常见问题" width="100%" /></td>
  </tr>
</table>

### 手机端扫码（9:16 视口）

> 手机扫码进入 `/qr/{短码}` 的实拍，1080×1920（9:16，1080p）视口，与手机端实际访问效果一致。四种码各一张。
>
> **提交工单 vs 预约**：位置码、设备码、指定派单码扫码后是**提交工单**界面；**会议室码**扫码后是**预约会议室**界面（显示设备检查、使用说明与预约表单，不用于报修建单）。二者都属于扫码现场服务，按实测如实区分。

<table>
  <tr>
    <td align="center"><b>位置码 · 提交工单</b><br><img src="docs/screenshots/qr-location.png" alt="位置码扫码提交工单" width="60%" /></td>
    <td align="center"><b>设备码 · 提交工单</b><br><img src="docs/screenshots/qr-device.png" alt="设备码扫码提交工单" width="60%" /></td>
  </tr>
  <tr>
    <td align="center"><b>指定派单码 · 提交工单</b><br><img src="docs/screenshots/qr-assignee.png" alt="指定派单码扫码提交工单" width="60%" /></td>
    <td align="center"><b>会议室码 · 预约</b><br><img src="docs/screenshots/qr-room.png" alt="会议室码扫码预约" width="60%" /></td>
  </tr>
</table>

> 未登录时：位置码、指定派单码可匿名提交；设备码需登录后提交（表单区显示「登录后可提交工单」引导）。登录后均可跟踪进度、留言与加急。

## 功能总览

> 功能按使用场景分组；各功能的版本演进细节统一见 [CHANGELOG.md](CHANGELOG.md)。

### 工单与派单

| 模块 | 说明 |
|---|---|
| **工单闭环** | 待受理 → 处理中 → 待确认 → 已解决 → 已关闭；支持退回、重开、撤销、改派；全流程事件留痕（时间线） |
| **工单编辑** | 标题/描述/优先级可改：发起人限待受理、工程师限未结；逐字段留痕，优先级变化按新规则重算 SLA |
| **SLA** | 按优先级配置响应/解决时限；剩余时限低于 20% 自动预警（`sla.warning_percent` 可配）、超时升级管理员；重开自动重新计时 |
| **SLA 挂起/解挂** | 「等用户回复/等配件」暂停计时：快照剩余分钟，超时扫描与催单自动暂停，恢复后按剩余时间顺延 |
| **SLA 工作日历** | 可选工作时间（如 9:00-18:00、周一至五）内推进 SLA 时限，支持法定节假日与调休日配置，默认 7×24 |
| **工单模板** | 按分类定义自定义字段（文本/多行/下拉、必填），建单动态渲染、详情展示 |
| **字段级联** | 模板字段带 `visible_if` 显示条件（如选「无线」才显示 AP 位置），前后端双重校验（隐藏字段带值/可见必填为空 → 400 防绕过），模板管理台可视化配置 |
| **重复识别与合并** | 建单时标题相似度识别疑似重复（≥60%），工程师一键合并到主单（源单关闭留痕） |
| **搜索合并** | 合并弹窗支持关键词/工单号搜索任意未结工单并入，解决相似度算法认不出的改写场景 |
| **工单关注** | 工程师/主管跟单：关注后状态变更/评论同收通知；列表「我关注的」一键过滤 |
| **提出者·代报修** | 建单可选「代谁报修」，提出者可见工单并同收通知；全员通讯录接口支撑 |
| **催单与加急** | 扫码页一键**加急处理**：推送处理人；处理人排队 >2 单时同时广播其他工程师（工单台「加急工单」池可见，**一键转办**认领到自己名下并通知发起人）；排队 ≤2 单只推送处理人不广播；与催单共用 30 分钟频控 |
| **改派留痕与操作审计** | 改派必填原因（后端强制，事件记录原处理人）；管理台「操作审计」页：编辑/指派改派/SLA 挂起恢复/合并/自动派单 分类统计 + 按操作人汇总 + 明细检索 |
| **附件** | 截图/照片/文档上传（≤10MB，Web 端）；**IM 发图片自动作为附件建单**（钉钉/飞书） |
| **知识库联动** | 工单详情自动推荐相关知识文章；已解决工单一键沉淀为知识库 |
| **满意度** | 工单解决后向发起人推送评价（1–5 星），纳入工程师统计 |
| **智能分派** | 按「分类规则 → 值班表」自动指派：命中分类规则在该规则工程师内轮询（当班者优先），未命中按当日值班轮询<br>· **同分类粘性**——同类工单优先派给当前持有该类单最多的工程师（超过未结上限自动回退轮询）<br>· **岗位路由**（软件→远程、设备→现场，可配）<br>· 管理台可视化配置 |
| **派单引擎增强** | · **关键词规则库**（标题/描述命中 → 直派工程师或改判分类，优先级+回退留痕）<br>· **长耗时隔离/打散**（模板预估时长 ≥ 阈值的单暂出候选池、当日长耗时派单上限）<br>· **严格值班 + 在岗状态**（请假一键切换，请假者所有候选池剔除）<br>· **工单公海**（未指派单池 + 一键认领）<br>· **组织架构路由**（提单部门 → 工程师池，优先于分类规则） |
| **算法派单** | `dispatch.mode: weighted`：池内按「完结率+速度+满意度 − 未结负载−被催率−重开率」加权打分选人，权重/统计窗口/最少样本可配，样本不足自动退回轮询；统计剔除 SLA 挂起时长 |
| **类目数据权限** | 工程师可配 `category_scope`：列表/详情/分派三重过滤，超出范围的类目不可见也不参与派单 |
| **工单列表增强** | · 列字段自选显示（localStorage 偏好）<br>· **接单广场**——超过 30 分钟未分配的工单池，工程师一键「转给我」认领并计入转交工单<br>· 搜索覆盖发起人姓名/用户名；标记列移除（加急由编号红色着色表达）<br>· 关闭工单仅发起人或管理员（工程师无主动关单权限）<br>· IM/群内发「查 GD-xxx」查任意工单进度 |

### 员工触达与 IM 集成

| 模块 | 说明 |
|---|---|
| **IM 建单** | 钉钉（Stream 模式）/ 飞书（WebSocket 长连接）免公网回调；企微应用消息免公网、接收回调可开关 |
| **IM 命令** | 直接发问题描述建单；`我的工单` 查进度；`帮助` 看用法 |
| **身份打通** | 首次 IM 建单按平台 userid 自动注册绑定，管理台可维护；无需员工预先建号 |
| **IM 免登** | 钉钉 JSAPI 一键登录；飞书/企微 OAuth 免登（客户端与浏览器均可） |
| **卡片内交互** | 飞书通知卡片直接「接单/确认解决/关闭/重开」（卡内回调）；钉钉支持卡片平台互动卡片回调 |
| **通知** | 状态变更推送到发起人/处理人/关注者/提出者；Outbox 落库 + 失败自动重试（最多 5 次） |
| **邮件通知** | SMTP 渠道，覆盖未绑定 IM 但有邮箱的用户 |
| **PushPlus 全平台推送** | 自建渠道之外的**可选新增渠道**：一次接入扇出 微信/App/QQ/企业微信/邮箱/Webhook（钉钉·飞书·bark 等），可并存也可单独使用；token 全局一枚、邮箱字段匹配接收人、**推送渠道与范围均可勾选**（默认仅加急+SLA 超时）、900 限流当日自动熔断 |
| **每日日报** | 定时汇总昨日新建/解决、未结/超期、满意度，推送全部 IT 人员，可选钉钉群机器人播报 |

### 二维码与现场服务

| 模块 | 说明 |
|---|---|
| **二维码报修** | · 位置码 / 设备码 / 指定派单码三种贴纸：员工扫码建单自动带位置或设备信息（型号/IP），IT 可到工位现场处理；指定码工单直接派给绑定工程师<br>· 员工再扫码可看每单的处理人与排队位次（前面还有几单），也可继续提交其他问题<br>· **匿名提交**——扫码无需登录，IM 容器内自动带员工身份，浏览器/微信一律按匿名提交<br>· 设备码工单全员可见（避免同一问题重复提交）；15 分钟内重复提交提示合并<br>· **设备信息独立展示**——设备码工单的设备/位置/IP 在详情页独立单元格显示，不挤占问题描述<br>· 改绑定信息不用重印贴纸 |
| **游客服务入口** | 登录页底部「无需登录，自助服务」三入口：**可安装软件**（公开页浏览允许安装的软件目录）、**常见问题**（公开 Wiki 自助查阅问题描述+解决方法）、**提交工单**（PC 端无实体码时经通用报修码直达匿名提单页）；公开页无侧边栏独立呈现，接口只读且不含凭据字段 |
| **会议室预约管理** | · 会议室台账（位置/容量/**设备使用说明**/维修公告）；标签制作生成会议室码，扫码即进预约页<br>· 全员可见预约状态（未来 14 天）与设备说明，登录员工可预约（**同时段冲突校验**，取消限本人/管理员）<br>· **重要设备维修中扫码弹公告**并暂停预约<br>· 管理员扫码可填报**设备检查留痕**（开机/默认投屏/连接线/自动切信号/遥控器电池/麦克风六项逐项 正常/异常 + 丢失损坏报修备注，记录检查人与时间）<br>· 后台「会议管理」页查看各室预约情况与检查历史 |
| **会议室数据指标** | · 综合区：质量指标（平均会议时长/取消率/爽约数）+ **时段热力图**（星期×小时色块矩阵）+ **下周预约趋势**（未来 7 天柱状）+ 部门频次附 **人均场次**（按在职部门人数折算）<br>· 会议室卡片直接显示 预约/取消率/爽约/平均时长/占用/使用率 六项<br>· no-show 依赖**到场签到**（预约人/管理员在预约开始后当天扫码页签到，未签到且已结束计为爽约，仅统计上线后预约） |

### 台账与运维场景

| 模块 | 说明 |
|---|---|
| **软件许可台账** | 许可类型/席位/到期/成本管理，密钥脱敏（完整值仅管理员），到期与席位用满自动预警 |
| **软件列表** | 公司允许安装的软件目录：列序为 状态/软件名称/软件类型/授权类型/软件来源/软件描述（描述占最大宽度）<br>· 来源分 **软件官网 / 项目地址 / 三方网站** 三类标注，标签可点击新标签页直达来源地址；适用部门筛选下拉（岗位维度已移除）<br>· 员工建单选「软件应用」可从目录**申请安装**形成闭环；工程师可据此确认装软范围<br>· 管理员维护，与软件许可同页（**菜单「软件管理」**） |
| **设备管理** | · 定位：**仅作设备信息登记与状态查询**（非资产归属/财务流程）：办公电脑 / 打印机 / 网络设备三页签<br>· 登记（编号/类型/位置/状态/使用人/型号/IP）、工单关联、设备码贴纸引用<br>· **全生命周期留痕**（登记/领用/归还/回收/送修/报废时间线）；TCP 在线检测<br>· **维修拆装部件溯源**——送修/修复完成登记时记录加装的硬盘/内存等与拆卸部件（名称+序列号+方向），时间线永久可查；维修操作仅限持有 assets.write 权限的登录工程师/管理员 |
| **网络设备台账** | 交换机/AP/防火墙等登记，**定时 TCP 探活**+手动检测，探活开关可配 |
| **终端合规巡检** | 巡检项可配，**PowerShell 代理脚本自动上报**（API Token 鉴权），合规率汇总，不合规**一键生成整改工单** |
| **知识库** | 文章 CRUD + 全文搜索，常见问题自助<br>· **信息来源**——每篇可登记解决出处（自述/官方文档/链接可点击），方便工程师追溯学习<br>· **公开 Wiki**——未登录员工可经登录页入口访问公开常见问题页（问题描述+解决方法自助查阅） |

### 数据与可视化

| 模块 | 说明 |
|---|---|
| **数据看板** | · 全量快照（累计/状态分布/历史满意度）+ 日期区间与日/月/年粒度分析<br>· 工单量/时效剔除挂起/满意度分布与低分明细/高频问题 Top 占比/处理人×分类构成/提单员工部门 Top，全部指标带环比<br>· 类目权限生效；CSV 导出 |
| **实时大屏** | · 深色全屏监控页：独立路由全屏显示（无侧边栏/顶栏、背景铺满零留白、任意分辨率单页无滚动，「返回管理」回工单列表），**仅管理员可见**；刷新间隔可调 5~60 秒/手动<br>· 指标卡两行（**本周工单**/当前未结/今日新建/今日解决 + 平均响应/平均解决/解决达标率/满意度）<br>· 左侧**工单列表**（未结编号红色、已完结绿色，点击单号直达详情）+ 右侧近 30 天新建/解决柱状图 |
| **导出** | 工单 CSV（UTF-8 BOM）：**按日/按月/按年/全部**四种范围，带当前筛选条件；**仅管理员可用**（非管理员无任何导出权限，数据看板 CSV 同） |

### 平台集成与数据安全

| 模块 | 说明 |
|---|---|
| **开放 API + Webhook** | 工单事件 HMAC-SHA256 签名 POST 到订阅地址，失败自动重试；默认仅 https 且拒绝内网地址（SSRF）；只读 `GET /api/open/tickets`（X-API-Key）供 ITSM/CRM 拉取；**监控告警转工单**（Prometheus/Zabbix/通用 Webhook，指纹去重聚合并关联资产）；管理台「开放平台」页可视化管理 |
| **审批节点** | 模板可开「主管审批」：建单先入「待审批」，管理员通过才进入待受理（SLA 从通过起算），驳回即关闭，发起人可撤回 |
| **AD 域操作联动** | 审批通过按模板配置生成 AD 任务，域内代理机（`scripts/AdJobRunner.ps1`）执行脚本并回写工单事件；服务端零进程执行 |
| **数据备份与恢复** | · 三种备份：整库 zip（SQLite 快照+附件）/ JSON 全量数据包 / 工单 CSV<br>· 多条定时计划（每天/每周/每月+时间+保留份数轮换）；备份列表下载/删除<br>· **远程备份目标**（FTPS / SMB3，加密传输）：立即备份与定时计划均可推送，凭据仅存服务端<br>· 恢复=SQLite zip 覆盖库文件（需重启）或 JSON 在线重建（保留原 ID）；支持上传备份文件恢复<br>· 恢复需二次输入确认口令（`backup_recover_confirm_password` 可配，留空回退默认值 RECOVER）并防路径穿越 |

### 权限与安全

| 模块 | 说明 |
|---|---|
| **权限** | 管理员 / 工程师 / 普通员工三角色 + 岗位分级（远程/现场/其他），JWT 登录 + **登录失败限流**（连错 5 次锁 15 分钟）；员工只能看自己的工单 |
| **岗位权限分级** | · 岗位维度：**全部工程师**可管理资产、查看软件许可与网络设备；现场运维额外拥有设备写、合规巡检、二维码标签；管理员全量<br>· 菜单/按钮按岗位裁剪；分派按岗位路由（ops_type_map 可配）；新增资产回收动作 |
| **后台访问安全密钥** | · 防止弱密码被猜测：**每个管理员/工程师账号一枚唯一密钥**（系统随机生成、不可指定不可编辑、仅可重置，入口在用户列表「操作」列「密钥」按钮）<br>· 已启用账号登录后台必须经准入链接 `http://服务器IP:8300/gate/{自己的密钥}`（30 天 HttpOnly Cookie）或登录携带<br>· 员工登录仅需访问 IP；未生成密钥的账号不受限；重置仅影响该账号 |

## 系统亮点

> 为什么选这套系统，而不是直接买一个 SaaS 工单产品——

- **一个进程跑完整套系统**：uvicorn 单进程承载 API + 钉钉 Stream/飞书长连接 + 定时任务 + 前端静态托管，一个端口部署完，纯内网可用，钉钉/飞书免公网回调——不需要公网服务器、不需要域名证书
- **一个 YAML 配置全部行为**：分类、派单权重、优先级矩阵、SLA 日历、渠道凭据、岗位映射全部集中在 `config.yaml`，改配置不改代码；旧库自动补列迁移，升级不断数据
- **成本几乎为零**：SQLite 起步（SQLAlchemy 全程 ORM，迁移 MySQL 只是换连接串），无消息队列、无 Redis、无外部中间件；通知可靠性靠 Outbox 落库重试实现，不丢消息
- **权限体系贴合真实 IT 团队**：角色（管理员/工程师/员工）× 岗位（远程/现场/其他）双维度，矩阵单一文件一处定义；管理员全量、工程师按岗位裁剪、员工只看自己，部门管理员可看本部门——菜单按钮到数据行三层隔离
- **工单全生命周期可追溯**：状态机双层校验（API 依赖 + 服务层）、每次流转/编辑/改派/SLA 挂起全留痕，改派必填原因、操作审计报表可按人按类型回溯；关单、审批、导出等敏感动作明确到人
- **派单引擎贴合作息与责任**：关键词规则 → 分类规则/部门路由 → 值班表 → 加权算法（绩效+负载+SLA 紧迫度）四级链路，粘性同类工单、长耗时隔离、请假剔除、公海接单广场——工程师少盯着屏幕抢单
- **员工触达零门槛**：IM 发消息即建单、扫码免登录匿名报修、设备码全员可见避免重复提交、会议室扫码即预约/即检查——员工不需要培训就会用
- **管理与运维场景全覆盖**：软件许可预警、资产全生命周期、设备在线探活、终端合规巡检自动生成整改单、会议室预约+设备检查留痕、实时大屏值守——桌面运维的日常都在一个系统里
- **质量有底**：201 项 pytest 覆盖状态机越权、SLA 边界、渠道加解密回环、SSRF 防护、权限矩阵、备份恢复回环、监控告警转工单等关键路径；关键接口全部服务端鉴权，密钥/许可值脱敏

## 系统架构

```
┌────────────────────────── 单进程 (uvicorn :8300) ──────────────────────────┐
│                                                                            │
│  ┌─────────┐   ┌──────────────┐   ┌──────────────────────────────────┐    │
│  │ Vue3 前端│   │  FastAPI API │──▶│  渠道适配层 channels/             │    │
│  │ dist/静态│   │  /api/*      │   │  dingtalk  Stream 长连接(收)      │    │
│  └─────────┘   └──────┬───────┘   │  feishu    WebSocket 长连接(收)   │    │
│                       │           │  wecom     REST 推送(发) + 回调   │    │
│                       ▼           └────────────┬─────────────────────┘    │
│  ┌──────────────────────────────┐              │                          │
│  │ services/ 领域服务            │◀─────────────┘                          │
│  │  状态机/SLA/通知/分派/审计      │         ┌────────────────────┐         │
│  │  看板/备份/加急/开放平台        │         │ jobs/ APScheduler  │         │
│  └──────────────┬───────────────┘         │  SLA扫描/Outbox重试 │         │
│                 ▼                         │  Webhook投递/备份扫描│         │
│  ┌──────────────────────────────┐         └────────────────────┘         │
│  │ SQLite (可迁 MySQL) + 附件    │                                        │
│  └──────────────────────────────┘                                        │
└────────────────────────────────────────────────────────────────────────────┘
```

**一次 IM 报修的完整数据流：**

```
员工在钉钉/飞书发「打印机坏了」
  → 渠道长连接收到消息，归一化为 InboundDraft
  → intake_service：按 userid 找到/自动注册用户 → 识别命令或建单
  → create_ticket：生成工单号 GD-yyyyMMdd-NNNN，按优先级写入 SLA 截止时间
  → 会话内回复「✅ 已创建工单 GD-xxx」
  → notify_ticket_created：给全部工程师/管理员入队 OutboxMessage → 推送工作通知/卡片
  → 工程师在管理台接单 → 状态机流转 → 通知发起人
  → 提交方案 → 发起人确认 → 关闭 → 推送评价卡片
  → SLA 扫描任务每分钟检查未结工单，超时预警/升级
```

## 快速开始与部署

四步上手（详细步骤见 [docs/DEPLOY.md](docs/DEPLOY.md)）：

```bash
# ① 配置：复制示例并修改必改项（见下方说明）
cp config.example.yaml config.yaml

# ② 后端：建虚拟环境装依赖（Python ≥ 3.11）
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
cd ..

# ③ 前端：构建产物（仓库不分发构建产物，首次必须构建）
cd frontend && npm install --registry=https://registry.npmmirror.com && npm run build
cd ..

# ④ 启动（项目根目录，务必单 worker）
uvicorn app.main:app --host 127.0.0.1 --port 8300 --app-dir backend
# 浏览器打开 http://127.0.0.1:8300，用 config.yaml 里设置的 admin_username / admin_password 登录
```

> [!IMPORTANT]
> 第 ① 步不能省。不创建 `config.yaml` 服务也能启动，但会回落到随仓库公开的示例配置，其中的 `jwt_secret` 和初始密码人人可见。至少改三项：
>
> - `jwt_secret`：随机长字符串，可用 `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` 生成
> - `admin_password`：自己的管理员密码
> - `public_base_url`：本机试用保持默认即可；部署到服务器后改成员工实际访问的地址
>
> 这里只监听本机（`127.0.0.1`），用于先跑起来看看。要让局域网内的同事访问，启动参数改为 `--host 0.0.0.0`，并把 `public_base_url` 改成 `http://服务器IP:8300`。

完整部署内容见 **[docs/DEPLOY.md](docs/DEPLOY.md)**：

- **生产部署**：环境要求、`config.yaml` 必改项、systemd 常驻、部署验证清单
- **Docker 部署**：镜像构建、数据持久化、升级与备份流程（与 systemd 二选一）
- **飞牛 NAS（fnOS）部署**：电脑构建前端 → 上传 NAS → SSH compose 构建，含镜像加速与开机自启说明
- **三平台接入指引**：钉钉（Stream 模式）/ 飞书（WebSocket 长连接）免公网回调，企业微信通知与回调配置

## 各功能配置与使用

> 按功能模块列出配置入口与用法；派单相关的完整决策链见下文「[工单派单规则总览](#工单派单规则总览)」。

### 卡片内交互

- **飞书**：通知卡片自带「接单/确认解决/关闭/重开」按钮，走卡内回调（免公网）。仅需确认事件订阅为**长连接方式**。点击按钮按角色校验权限（员工点「接单」会收到无权限回复）
- **钉钉**：机器人「工作通知」的按钮是链接跳转。要在卡内直接操作：钉钉开放平台 → **卡片平台** → 创建互动卡片模板（按钮动作自定义参数需传 `ticket_action`，值为 `ticket:accept:<工单ID>` 形式），模板 ID 填入 `dingtalk.card_template_id`

### 邮件通知

管理台「系统设置 → 消息推送 → 邮件推送」可视化配置（写入 config.yaml，热更新）；也可直接编辑：

```yaml
mail:
  enabled: true
  smtp_host: "smtp.company.com"
  smtp_port: 465
  username: "it-helpdesk@company.com"
  password: "授权码/密码"
  use_tls: true
  from_addr: "it-helpdesk@company.com"
```

- 发件账号 = SMTP 登录账号；发件地址（From）留空自动回退账号
- **未绑定 IM 的用户**通过 SMTP 邮箱接收通知（用户管理里填了邮箱的用户，通知在自建渠道之外同时走邮件，IM 绑定与邮件并存）
- 配置后点击「发送测试」验证连通性

### PushPlus 全平台推送

第三方消息中转渠道：**自建渠道之外的可选新增渠道**——与钉钉/飞书/企微/邮件自建渠道并存（都启用则同时接收），也可只用其一，不启用时对原有渠道无任何影响。无需逐一对接各平台，一次接入即可把通知送达微信/App/QQ/企业微信/邮箱等。适合个人运维或员工分散在多个 IM 的团队。

```yaml
pushplus:
  enabled: true
  token: "你的PushPlus令牌"   # pushplus.plus 官网「一对一推送」页获取
  template: "html"            # html/txt/markdown/json
  api_url: "https://www.pushplus.plus/send"
  channels: ["wechat"]        # 推送渠道多选（见下）
  option: ""                  # 渠道配置编码（webhook/cp/mail/qq 用）
  kinds: ["urgent", "sla"]    # 推送范围勾选（见下）
```

- **开通**：[pushplus.plus](https://www.pushplus.plus/) 微信扫码登录 → **完成实名认证**（未实名调用返回 905 不能发送）→ 「一对一推送」页复制 token → `config.yaml` 填入并重启，或直接用管理台「系统设置 → 消息推送 → PushPlus 推送」可视化配置（可「发送测试」验证）
- **接收人匹配**：token 全局一枚；在「用户管理」把用户的**邮箱字段**填成该用户在 PushPlus 官网一对一推送绑定的用户标识（多人逗号分隔）——启用后该用户的通知在自建渠道之外同时走 PushPlus 勾选的平台
- **全平台渠道多选（channels）**：一次对接覆盖 微信公众号 / 手机App / 浏览器插件 / QQ 机器人 / 企业微信应用 / 邮箱 / 微信ClawBot / 移动ClawBot，以及 **Webhook 扇出**（钉钉、飞书、bark、Gotify、server酱 等）——无需为每个平台单独对接；多渠道经官方 `/batchSend` 接口扇出（按渠道数计请求次数）；**webhook/企微/邮箱/QQ 渠道需在 PushPlus 个人中心「渠道设置」预先创建配置编码**填入 `option`（多渠道逗号分隔、与勾选顺序一一对应、不用留空占位）；`to` 仅对 公众号/QQ/企微 渠道生效（好友令牌/企微用户 id）；短信/语音为收费渠道（10/30 积分每条），谨慎勾选
- **推送范围（kinds）**：仅勾选的通知类型走 PushPlus（自建渠道 IM/邮件不受影响）——可选 状态变更/催办/加急/SLA预警超时（SLA 类含资产到期·许可席位·账户冻结等运营预警），管理台勾选或 config.yaml `kinds` 配置，默认只推**加急 + SLA 超时**；未标注类型的运营类消息（每日日报、巡检提醒等）不推送。消息额度详见平台官网，建议保持最小勾选
- **限流与熔断**：各渠道额度以 pushplus.plus 官网为准（多渠道按渠道数累计请求次数）；超限返回 900 后系统**当日自动熔断**（次日凌晨自动恢复，防止账号被加重受限）；token 无效（903）等配置类失败直接落失败终态不空耗重试
- **安全**：接口地址固定 http/https 且拒绝内网解析（SSRF 防护，与 Webhook 同口径）；token 仅存服务端，管理台不回显

### IM 免登

- **飞书 / 企微**：无需额外配置，登录页自动出现 OAuth 登录按钮。飞书需在「安全设置」把 `http://<IP>:8300/login` 加入重定向白名单；企微需配置可信域名
- **钉钉**：把应用发布为**工作台应用**（首页地址填 `http://<IP>:8300`），员工在钉钉工作台打开即自动免登

### 附件

无需配置。文件落盘 `backend/data/attachments/`（纳入备份）；单文件 ≤10MB。

### 智能分派与值班表

系统设置 → 智能分派：**分类分派规则**（按工程师视角配置——选择工程师 → 勾选其负责的分类，保存后该工程师进入这些分类的轮询池；取消勾选=退出池，某分类无人负责时自动删除该规则回退值班表；下方汇总表展示每人负责的分类）；**值班表**（周一~周日各配值班工程师，未命中分类规则时按当日值班轮询）。总开关 `dispatch.auto_assign`（默认开启）。完整派单链路与各规则优先级见下文「**工单派单规则总览**」章节。

### 部门管理

系统设置 → 部门管理：公司部门的**全局字典**——软件目录「适用部门」下拉、用户管理、数据看板部门筛选等组织相关引用均来自此处。登记软件时用到的新部门会**自动沉淀**进字典，也可在此手动增删；员工档案（User.department）与部门路由（DeptRoute）以此为口径。

### SLA 工作日历

```yaml
sla:
  work_hours:
    enabled: true          # true=按工作时间推进 SLA；false（默认）=7x24
    start: "09:00"
    end: "18:00"
    workdays: [0, 1, 2, 3, 4]   # 0=周一 … 6=周日
    holidays: ["2026-10-01"]        # 法定节假日
    extra_workdays: ["2026-09-26"]  # 调休上班日
```

启用后 SLA 截止时间只累计工作时间内分钟（跨班次顺延、跳节假日、计调休）。重开工单按日历重算。

### 每日工单日报

```yaml
report:
  enabled: true
  time: "09:00"
  dingtalk_group_webhook: "https://oapi.dingtalk.com/robot/send?access_token=xxx"  # 可选群播报
```

内容：昨日新建/解决、当前未结与超期、最集中分类、满意度。群播报仅放行 `oapi.dingtalk.com` 官方域名。

### 工单模板 / 相似合并 / 字段级联

- 模板：系统设置 → 工单模板，按分类配字段（文本/多行/下拉、必填），建单表单自动渲染
- 字段级联：字段可配 `visible_if` 显示条件（模板编辑表格内「显示条件」列），前后端双重校验
- 相似识别与合并：标题相似度 ≥60% 自动提示；详情页可搜索合并

### 台账与合规巡检

- **软件许可**：菜单直接使用；到期预警每日 09:30 扫描，`licenses.alert_days: 30`；密钥脱敏显示
- **网络设备**：登记后可手动探活；定时探活 `network.probe_enabled: true`（默认 300 秒，自动尝试 22/443/80/8443/8080）
- **终端合规巡检**：
  1. `compliance.agent_api_key` 配置随机串并重启
  2. 终端在「资产管理」登记（资产编号 = 上报 asset_tag）
  3. `scripts/ComplianceAgent.ps1` 分发到 Windows 终端配计划任务：

  ```
  powershell -ExecutionPolicy Bypass -File ComplianceAgent.ps1 -Server "http://工单台IP:8300" -ApiKey "你的APIKey" -AssetTag "PC-0001"
  ```

  自动检查 Defender/补丁/BitLocker；人工项由工程师登记；不合规一键「整改建单」关联资产

### 二维码报修

**前置确认**：贴纸链接基于 `public_base_url`——先改成员工手机可访问的地址再打印；之后修改该地址需重印。手机需与服务器同内网。

管理台「二维码标签」→ 生成二维码，三选一：

| 类型 | 用途 | 关键项 |
|---|---|---|
| 位置码 | 贴工位 | 位置描述（如「5 层 B 区 12 工位」） |
| 设备码 | 贴打印机等设备 | 关联资产（先补全型号、IP） |
| 指定派单码 | 专人响应位置 | 绑定工程师；扫码提交直接派给他（离职/停用自动回退智能分派并留痕） |

三者都可配「默认分类」。弹窗内「打印贴纸」输出带名称、短码、链接的打印页。后台改绑定**不用重印**（贴纸只编码短链 `/qr/{code}`）。

员工体验：扫码 → 提交工单（位置/设备自动附上）→ 立即看到分给谁；再次扫码可见此码未结单的状态、处理人、**排队位次**，可继续提交其他问题，可**一键加急**（见下）。扫码页为独立页面（无管理台侧边栏）。

### 匿名扫码提交

- **扫码免登录**：`/qr/{code}` 落地页公开访问，浏览器/微信扫码未登录也可提交工单；钉钉/飞书/企微容器内打开仍自动免登带员工身份
- **匿名落库**：未登录提交的工单统一记到系统用户「匿名用户」（`__anonymous__`，不可登录），工单编号/时间线/通知与正常工单一致，IT 侧完全可受理；无码的普通建单接口仍要求登录
- **设备码全员可见**：设备码下的未结工单对所有扫码者（含匿名）可见并展示提交人，避免同一设备问题被多名员工重复提交；位置码/指定码仍只显示登录用户自己的单
- **匿名合并**：匿名访客 15 分钟内重复提交同一码，弹窗提示后可直接合并到原单（仅限同码重复单）
- **匿名限制**：匿名状态不能看工单详情/留言/加急（页面提示登录后可用）；登录后恢复完整功能
- **四类码样式统一**：位置/设备/指定派单码与会议室码一致——顶部不再显示匿名提示条，登录引导统一为底部 `el-result` 卡片（圆图标+标题+说明+员工登录按钮）：位置码/指定派单码底部引导「登录后可跟踪进度」（匿名提交保留）、设备码提交卡内引导「登录后可提交工单」（设备码需登录提交）

### 加急与转办

- 员工在扫码页对未结单点「加急处理」（30 分钟频控）：处理人收到加急推送
- 处理人**排队 >2 单**（或未指派）时，同时广播其他全部 IT 人员——工单台范围筛选「加急工单」池可见，有余量的工程师点「转给我」一键认领到自己名下（自动改派留痕），发起人收到接手通知
- 排队 **≤2 单**时只推送处理人，不广播其他工程师

### 数据看板

管理台「数据看板」：日期区间（今天/近 7 天/近 30 天/本月/本年/自定义）+ 日/月/年粒度，全部指标带环比；含全量快照条、趋势、高频问题 Top（占总数百分比）、分类/优先级/满意度分布、处理人×分类构成、处理人明细、提单员工/部门 Top、低分单列表；CSV 导出。

**指标口径**（设计存档）：

- 新建按 `created_at`、解决按 `resolved_at` 归属区间——**上月创建本月解决的单计入本月解决量**
- 解决时长 = `resolved_at − created_at − sla_suspended_total`（剔除挂起）；待审批单不计入时效分母
- 满意度按评价计入；高频关键词过滤停用词、丢弃 ≥4 字全串，取 2-3 字窗口 Top15，百分比按区间新建总数
- 工程师只能看 `category_scope` 范围内的数据

### 岗位权限分级

角色（admin/engineer/employee）不变，新增**岗位维度**（仅 engineer 生效，admin 恒全量）：管理台「用户管理」编辑工程师时选择岗位。矩阵定义于 `backend/app/core/permissions.py`（单一事实源），前端按 `/auth/me` 返回的 `perms` 控制菜单/按钮显隐。

| 模块 / 操作 | admin | 远程运维 remote | 现场运维 field | 其他 other |
|---|---|---|---|---|
| 工单台 / 详情 / 流转 / 评论 / 加急 | ✓ | ✓ | ✓ | ✓ |
| 指派/改派/合并/挂起/关注/搜索合并 | ✓ | ✓ | ✓ | ✓ |
| 资产管理-查看/管理 | ✓ | ✓ | ✓ | ✓ |
| 软件许可-查看 / 管理 | ✓ / ✓ | ✓ / ✗ | ✓ / ✗ | ✓ / ✗ |
| 网络设备-查看 / 管理·探活 | ✓ / ✓ | ✓ / ✗ | ✓ / ✓ | ✓ / ✗ |
| 合规巡检 | ✓ | ✗ | ✓ | ✗ |
| 二维码标签管理 | ✓ | ✗ | ✓ | ✗ |
| 统计看板 / 数据看板 | ✓ | ✓（类目范围裁剪） | ✓（同左） | ✓（同左） |
| 实时大屏（仅管理员） | ✓ | ✗ | ✗ | ✗ |
| 数据导出（仅管理员） | ✓ | ✗ | ✗ | ✗ |
| 知识库 | ✓ | ✓ | ✓ | ✓ |
| 系统设置 / 审批 / 开放平台 / AD 联动 | ✓ | ✗ | ✗ | ✗ |

工单范围隔离由类目数据权限（category_scope）承担；分派按岗位路由在 `config.yaml`：

```yaml
dispatch:
  ops_type_map:
    软件应用: remote
    硬件设备: field
    网络故障: field
    打印设备: field
```

存量工程师升级后默认「远程运维」，请按实际分工调整。

### 开放平台、审批与 AD 联动

**Webhook**：系统设置 → 开放平台 → 新建订阅（https 地址 + 签名密钥 + 事件勾选）。事件 `POST` JSON 推送，带 `X-ITOps-Signature: sha256=<HMAC>` 供外部验签，失败自动重试最多 5 次。默认仅 https 且拒内网地址；内网对接放开：

```yaml
webhook:
  allow_private_network: true
```

**只读开放 API**：「开放平台」页新建 API Key（明文只显示一次，服务端仅存 SHA-256 摘要），外部以 `X-API-Key` 头调用 `GET /api/open/tickets?status=&category=&page=`。

**监控告警转工单**：系统设置 → 消息推送 →「监控告警转工单」启用并保存令牌。Prometheus Alertmanager / Zabbix / 通用 JSON `POST {public_base_url}/api/alerts/webhook`（头 `X-Alert-Token` 或 `?token=`）。相同指纹的 firing 合并进未结工单；resolved 且工单仍待受理则自动关闭。可按告警 IP 匹配资产。配置项见 `config.example.yaml` 的 `alerts` 段。

**审批节点**：工单模板开「主管审批」（可配 AD 脚本名）→ 该分类建单先入「待审批」→ 管理员审批通过/驳回（SLA 自通过起算，驳回即关闭，发起人可撤回）。

**AD 域联动**：审批通过生成任务 → 域内机器（装 RSAT/AD 模块）部署代理并配计划任务：

```
powershell -ExecutionPolicy Bypass -File AdJobRunner.ps1 -Server "http://工单台IP:8300" -ApiKey "你的令牌" -ScriptDir "C:\itops-ad-scripts"
```

代理拉取任务 → 在 ScriptDir 执行同名 .ps1（参数 -TicketNo/-CustomFields）→ 结果回写工单事件。代理令牌用 `ad_integration.api_key`（留空复用 `compliance.agent_api_key`），`config.yaml` 开启 `ad_integration.enabled: true`。

### 数据备份与恢复

系统设置 → 数据备份：**立即备份**（整库 zip / JSON / CSV 三选一）、**定时计划**（多条，每天/每周/每月+时间+保留份数自动轮换）、**备份文件列表**（下载/删除/恢复）、**上传备份恢复**（.json 在线重建；.zip 覆盖整库与附件，需重启）。

- 恢复为覆盖式操作，需输入确认口令：取 `config.yaml` 的 `backup_recover_confirm_password`（也可用环境变量 `ITOPS_BACKUP_RECOVER_PASSWORD` 覆盖），留空时回退默认值 **RECOVER**。默认值随仓库公开，部署时请改成自己的强口令
- JSON 数据包不含附件文件（附件仅随整库 zip）；CSV 仅报表留档不作为恢复源
- 建议组合：每天凌晨整库 zip 保留 7 份 + 每周 JSON 保留 4 份；上线后立即备份一次并异地保存

**远程备份目标**：备份产出后可推送到远端。系统设置 → 数据备份 → 「远程备份目标」新增，支持两种加密传输协议：**FTPS**（TLS 加密，`ftp`）与 **SMB3**（Samba 共享加密，`smb`）。立即备份可勾选推送目标；定时计划编辑可为每条计划绑定一个目标，产出后自动推送、失败记录到目标的 `last_error`。

- 凭据仅存服务端，接口与界面只回显「已配置」，绝不返回口令明文；数据库文件含敏感信息，需妥善保管
- FTPS：`remote_path` 填远端目录（如 `/backups/daily`）；SMB：`remote_path` **首段为共享名**、其余为共享内目录（如 `yidesk/daily`）
- 可用「测试」按钮推送一个临时探针文件验证连通与凭据有效性；备份文件仍同时落本地 `data/backups/`，远程为额外投递

### 数据导出

工单台「导出」（仅管理员可见）→ 弹窗选范围：**按日 / 按月 / 按年 / 全部**（带当前列表筛选条件）；数据看板处理人 CSV 同样仅管理员。员工与工程师无任何导出权限。

### 后台访问安全密钥

**作用**：防止管理员/工程师弱密码被外网猜测——**每个管理员/工程师账号持有唯一安全密钥**，已生成密钥的账号登录后台必须持密钥；普通员工登录仅需访问 `http://服务器IP:8300/login`，不受任何影响。

**生成与分发**：系统设置 → 用户管理 → 目标账号「操作」列点 **「密钥」** → 「生成密钥」。系统随机生成（`secrets.token_urlsafe(24)`，**不可指定、不可编辑**），弹窗显示密钥与该账号专属准入链接，复制发给该账号使用者：

```
http://服务器IP:8300/gate/{该账号的密钥}
```

访问链接 302 跳登录页并种准入 Cookie（HttpOnly，30 天）——期间该设备直接访问 IP 登录即可；也可在登录页 URL 追加 `?k={密钥}` 随登录提交。

**重置**：同一弹窗「重置密钥」→ **旧密钥与该账号已准入设备立即失效**（其他账号不受影响），重新分发新链接。未生成密钥的账号可直接登录（渐进启用，避免管理员锁死）。

**忘记密钥被锁的应急恢复**：

1. 本机仍在准入期（Cookie 30 天内）→ 右上角「安全密钥」自助重置；
2. 系统内还有其他管理员 → 请其在「用户管理 → 密钥」为你重置并分发新链接；
3. 唯一管理员且所有设备均被锁 → 在服务器上取回（密钥明文存储）：`sqlite3 backend/data/helpdesk.db "SELECT gate_key FROM users WHERE username='admin'"`，访问 `/gate/{取回的密钥}` 完成准入；或直接清空绕过：`UPDATE users SET gate_key=NULL WHERE username='admin'`（清空后该账号不受门禁限制，可重新启用）。**MySQL / Docker / 飞牛 NAS 部署的对应命令见 [docs/DEPLOY.md](docs/DEPLOY.md)「应急恢复」章节**。

**旧版升级迁移**：旧版本为全局单密钥（config.yaml `gate_key`）；升级后首次访问 `/gate/{旧密钥}` 自动迁移为 admin 账号的密钥并清除全局配置——旧准入链接不断。密钥仅管理员可见；错误密钥 404 不暴露门禁；与登录失败限流构成双层防护。

### 登录页游客服务入口

登录页底部「无需登录，自助服务」三入口，面向未登录员工：

| 入口 | 页面 | 说明 |
|---|---|---|
| 可安装软件 | `/public/softwares` | 浏览公司允许安装的软件目录（名称/类型/授权类型/适用部门/描述），仅启用项、不含任何凭据字段 |
| 常见问题 | `/public/knowledge` | Wiki 式自助查阅：左侧文章列表（可搜索标题/标签）+ 右侧详情（问题描述 + 解决方法），无法解决再提单 |
| 提交工单 | 自动跳转 `/qr/{通用码}` | PC 端无实体二维码也能提单：系统自动使用「通用报修入口」位置码进入匿名提单页，体验与扫码一致 |

公开页为独立页面（无管理台侧边栏，深色顶栏 + 返回登录按钮），对应只读接口挂在 `/api/public/*`，无需认证。

## 工单派单规则总览

> 按当前代码实现梳理（2026-11-20 更新），一张图看懂一张工单从提交到落到处理人手里的完整决策链。实现位置：`app/api/tickets.py`（create 建单分支）、`app/services/v12_service.py`（pick_assignee / auto_assign / assign_deferred）、`app/services/qr_service.py`（指定派单码直派）、`app/jobs/scheduler.py`（延迟分派定时任务）。

### 1. 派单入口与总决策链

工单来源：管理台建单、员工扫码（位置码/设备码/指定派单码）、IM 消息建单（钉钉/飞书/企微）、登录页匿名提单。所有来源共用同一条决策链，**按以下优先级从上到下，命中即停**：

```
建单
 ├─ ① 「其他问题」分类 → 延迟分派：15 分钟内不指派，挂接单广场等认领；
 │     超时由定时任务按「未结最少→全员空闲则按顺序轮询」分配（deferred_minutes，0=关闭）
 ├─ ② 指定派单码（二维码绑定具体工程师）→ 强制直派该工程师
 │     （目标停用/请假 → 不指派、不回退，工单挂接单广场可被认领）
 └─ ③ 自动派单链（dispatch.auto_assign=true 时）：
       关键词规则 → 智能分派 pick_assignee
       （dispatch.auto_assign=false 或派单失败 → 不指派，挂接单广场可被认领）
```

### 2. 关键词规则（KeywordRule，优先级最高的自动规则）

- 匹配范围：工单**标题 + 描述**包含规则关键词即命中；多条规则命中取 **priority 数值最小（最优先）** 的一条
- 规则动作二选一：
  - **直派**（target_engineer_id）：直接指派目标工程师；目标请假/停用/类目权限不符 → 留痕「回退智能分派」
  - **改判分类**（target_category）：把工单分类改成规则指定分类后，再走智能分派（改判后的分类参与岗位路由/粘性统计）
- 留痕：命中/回退/改判全部写系统事件，时间线可追溯

### 3. 智能分派候选池构建（pick_assignee）

```
候选池 = 分类规则工程师池 ∪ 当日值班工程师
   ↓ 过滤：在职（is_active）+ 非请假（status != leave）+ 类目权限（category_scope）
   ↓ 岗位路由：扫码单强制 qr_ops_type（默认 field 现场运维）优先；
     否则按 ops_type_map 分类映射（软件安装/账号权限→remote，网络/硬件/打印→field）；
     过滤后池空 → 回退不限岗位
   ↓ 严格值班（strict_duty，默认关）：非当日值班剔除；池空 → 回退全量
   ↓ 长耗时隔离/打散（long_task_minutes=30）：
     隔离 = 名下已有未结长耗时单的工程师暂出池；
     打散 = 当日已被派长耗时单达 max_long_tasks_per_day(1) 不再接；
     全员被隔离 → 回退不过滤（避免任务滞留）
```

- 分类规则 vs 部门路由：**部门路由优先**——提单部门命中 DeptRoute（启用中）时按部门路由的工程师池，未命中才查分类规则 DispatchRule
- 候选池为空（规则/值班都未配置或全员不可用）→ 不指派，工单挂**接单广场**由工程师自行认领

### 4. 选人算法（池内三选一，按序尝试）

| 顺序 | 算法 | 规则 | 失败回退 |
|---|---|---|---|
| ① | **同类粘性**（sticky_same_category，默认开） | 池内「同分类未结工单最多」的工程师优先——同类问题积累经验；但未结总数超过 max_open（默认 8）则放弃 | 超载 → 下一步 |
| ② | **加权算法**（dispatch.mode="weighted"，默认 round_robin 不启用） | 90 天窗口绩效打分，样本 ≥ min_samples（5）才参与：<br>`score = 3×完结率 + 2×速度 + 2×满意度 − 2×未结负载 − 1×被催率 − 1×重开率 − 1×SLA紧迫度` | 全员样本不足 → 下一步 |
| ③ | **轮询兜底** | 规则池顺序内按 `工单id % 池大小` 取人；当班工程师排在非当班之前 | 池空 → 不指派挂公海 |

### 5. 延迟分派（「其他问题」专用）

- 建单后 `deferred_minutes`（默认 15 分钟）内不做任何指派（含关键词规则也不触发），事件留痕；期间工单在**接单广场**可被任何工程师主动认领
- 超时后定时任务（每分钟扫描）调用 `assign_deferred`：
  - **全员无未结工单** → 按工程师顺序（id）依次轮询分配
  - **否则** → 派给当前未结工单最少的工程师（并列取 id 小者）
  - 候选 = 在职 + 在岗（不含请假，不筛岗位/类目权限——保证兜底必达）

### 6. 手动指派与约束

- **指派/改派**（详情页或批量操作）：管理员与工程师均可；**改派必须填写原因**（留痕「改派给 X（原处理人 Y）：原因」）
- **类目权限**：非本人指派时，目标工程师的 category_scope 不含工单分类 → 400 拦截；**自行转入不受限**（接单广场认领/指定派单码接收/关键词直派均视为本人接收）
- **批量操作**：工单管理页签勾选批量指派（合并源单与已结单自动跳过并逐单说明原因）/批量关闭
- **合并组级联**：主工单转出（指派/认领）时，全部合并源单**自动跟随转给同一工程师**——源单不可单独指派（400 提示在主工单上操作）
- **待审批工单**：审批通过（回 pending）后才进入自动派单

### 7. 配置项速查（config.yaml → dispatch 节）

| 配置 | 默认 | 说明 |
|---|---|---|
| `auto_assign` | true | 建单后自动指派总开关（关=全部挂接单广场） |
| `sticky_same_category` | true | 同类粘性派单开关 |
| `max_open` | 8 | 工程师未结上限：粘性选中者超载则回退轮询 |
| `mode` | round_robin | round_robin 轮询 / weighted 加权打分 |
| `weights.*` | close 3 / speed 2 / sat 2 / load 2 / urge 1 / reopen 1 / sla_urgent 1 | 加权打分权重 |
| `window_days` / `min_samples` | 90 / 5 | 绩效窗口 / 加权参与最低样本数 |
| `ops_type_map` | 软件安装·账号权限→remote；网络·硬件·打印→field | 分类→岗位路由（未映射不限岗位） |
| `qr_ops_type` | field | 扫码单（位置/设备码）强制岗位 |
| `deferred_minutes` | 15 | 「其他问题」延迟分派分钟数（0=关闭） |
| `long_task_minutes` / `max_long_tasks_per_day` | 30 / 1 | 长耗时阈值 / 当日长耗时打散上限 |
| `strict_duty` | false | 严格值班（非当班不参与分派） |

### 8. 设计原则：逐级回退，绝不滞留

自动派单的每一层过滤（岗位 → 严格值班 → 长耗时）与每一步选人（粘性超载 → weighted 样本不足 → 轮询池空）**失败时都回退上一级**，最坏情况不指派而挂接单广场——保证任何工单都能被工程师看到并认领，不会因规则配置错误而丢失。

## API 概览

统一前缀 `/api`，认证方式 `Authorization: Bearer <JWT>`。

| 分组 | 端点 | 说明 |
|---|---|---|
| 认证 | `POST /auth/login`（已启用密钥的账号需持自己的安全密钥：准入 Cookie 或 body `gate_key`）、`GET /auth/me`（含 perms）、`POST /auth/change-password` | 登录 / 当前用户 / 改密 |
| 用户 | `GET/POST /users`、`PATCH/DELETE /users/{id}`、`GET /users/directory`、`GET/PATCH /users/me/notify-prefs` | 管理员维护；directory 全员可查（代报修选人）；notify-prefs 为本人通知偏好 |
| 工单 | `GET/POST /tickets`、`GET /tickets/{id}`、`PATCH /tickets/{id}`、`POST /tickets/batch-assign`、`batch-close` | 列表（筛选/分页/搜索/urgent）、详情、编辑；批量指派 / 关闭仅管理员 |
| 工单流转 | `POST /tickets/{id}/transition` | accept / cancel / submit_solution / reject_solution / confirm_resolved / close / reopen / approve / reject |
| 工单协作 | `POST /tickets/{id}/comment`、`/assign`（改派必填 reason）、`/rating` | 评论、派单、评价 |
| 加急转办 | `POST /tickets/{id}/escalate`、`POST /tickets/{id}/claim`、`GET /tickets?urgent=true` | 发起人加急；工程师转办认领 |
| SLA 挂起 | `POST /tickets/{id}/sla-suspend`、`/sla-resume` | 暂停/恢复计时（staff） |
| 工单关注 | `POST /tickets/{id}/follow`、`/unfollow`、`GET /tickets?followed=true` | 关注/取关/我关注的 |
| 合并 | `GET /tickets/{id}/merge-candidates?q=`、`POST /tickets/{id}/merge` | 搜索候选与合并 |
| 附件 | `POST /tickets/{id}/attachments` 等 | 上传/下载/预览 |
| 统计/看板 | `GET /stats/*`、`GET /analytics/dashboard`、`/analytics/export` | 快览与区间分析（staff） |
| 知识库 | `GET/POST/PATCH/DELETE /knowledge` | 全员可读，staff 可写 |
| 资产 | `GET/POST/PATCH/DELETE /assets`、`GET /assets/options`、`POST /assets/{id}/recover` | 列表/事件 staff（assets.read）；options 登录即可（建单选设备）；写/回收需 assets.write |
| 许可/软件/设备/合规 | `/licenses`、`/softwares`、`/network-devices`、`/compliance`、`/org-tags`（部门与岗位字典） | 按岗位权限分级；软件目录与组织字典登录即可读，写仅管理员 |
| 会议管理 | `/meetings/rooms` CRUD、`GET/POST /meetings/bookings`、`POST /meetings/bookings/recurring`、`POST /meetings/bookings/{id}/checkin`、`/end`、`GET /meetings/available`、`GET /meetings/stats`、`GET/POST /meetings/rooms/{id}/inspections`、`POST /meetings/rooms/{id}/inspect` | 预约 / 取消 / 提前结束 / 签到登录即可；会议室台账、统计、检查留痕与巡检建单需 staff |
| 二维码 | `/qr-tags` CRUD、`/qr-tags/{id}/qr.png`、`GET /qr/{code}` | 管理与扫码页数据 |
| 操作审计 | `GET /admin/audit/events` | 仅管理员；按日期 / 操作人 / 类型 / 关键词筛选并分页 |
| 数据备份 | `GET/POST /admin/backups`、`/plans` CRUD、`/{file}/download`、`/restore/{file}`、`/import`、`/run`、`/targets` CRUD、`/targets/{id}/test` | 仅管理员；需确认口令（`backup_recover_confirm_password`，留空回退 RECOVER）；`/run` 与计划可带 `target_id` 推送到远端（FTPS/SMB3，凭据不回显） |
| 开放平台 | `/webhooks` CRUD、`/webhooks/api-keys`、`GET /open/tickets`、`/ad/jobs/*` | 订阅/Key/只读拉取/AD 代理 |
| 监控告警 | `POST /alerts/webhook`、`GET/PUT /admin/alerts-config` | Prometheus/Zabbix/通用 JSON 入站（令牌鉴权，未启用 404）；管理员热更新配置 |
| 管理 | `GET /admin/info`、SLA/分派/值班/模板/渠道配置、`/callbacks/wecom` | 管理与回调 |
| 安全密钥 | `GET/POST /users/{id}/gate-key[/reset]` | 每账号一枚：查看 / 随机生成重置（仅管理员，重置即旧密钥失效）；仅限管理员/工程师账号 |
| 公开接口 | `GET /public/softwares`、`GET /public/knowledge[/{id}]`、`GET /public/general-qr` | 无需认证：软件目录 / FAQ 列表与详情 / 通用提单码（PC 端提单入口） |
| 页面准入 | `GET /gate/{key}`（非 /api 前缀） | 安全密钥准入：匹配任一账号密钥则 302 登录页 + HttpOnly Cookie（30 天），错误 404 |

## 目录结构与模块实现逻辑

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
│   │   │   ├── system.py    # SlaRule/DispatchRule/DutyRule/TicketTemplate(审批+AD)/KeywordRule/DeptRoute/AdJob/OutboxMessage/BackupPlan/BackupTarget
│   │   │   ├── knowledge.py # KnowledgeArticle + Asset（含 IP/型号）
│   │   │   ├── qr.py        # QrTag（位置码/设备码/指定派单码）
│   │   │   ├── webhook.py   # WebhookSubscription + WebhookDelivery（HMAC 签名投递）
│   │   │   └── ...
│   │   ├── schemas/         # Pydantic 请求/响应模型
│   │   ├── api/             # 路由层（见 API 概览）：含 public.py 公开只读接口（软件目录/FAQ/通用提单码）、alerts.py 监控告警入站与 gate 准入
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
│   │   │   ├── remote_backup.py     # 远程备份投递：FTPS(TLS) / SMB3(Samba 共享，加密)
│   │   │   └── ad_service.py        # AD 联动任务管理（域内代理拉取-执行-回传）
│   │   ├── channels/        # 渠道适配：dingtalk(Stream)/feishu(WS)/wecom(回调+推送)/mail(SMTP)/pushplus(全平台推送)
│   │   └── jobs/            # APScheduler：SLA扫描(60s)/Outbox重试(60s)/Webhook投递(60s)/备份扫描(5min)/日报/探活/许可预警
│   ├── tests/               # pytest 201 例（全功能覆盖，含权限矩阵/回环/跨期/审计/安全密钥门禁/越权运行时复核/监控告警/备份远程目标）
│   ├── data/                # helpdesk.db + attachments/ + backups/
│   └── requirements.txt
├── frontend/                # Vue3 + TS + Element Plus + ECharts + Pinia
│   └── src/views/           # Login(含游客服务入口)/TicketList(工单列表)/TicketDetail/QrView(扫码报修+预约)/QrTag(标签制作)/Screen(实时大屏)/Analytics(数据看板)/Knowledge(常见问题)/PublicSoftwares(公开软件页)/PublicKnowledge(公开FAQ页)/MeetingManage(会议管理)/Asset/License/Device/Compliance/NetworkDevice/Settings
├── scripts/                 # ComplianceAgent.ps1（合规代理）、AdJobRunner.ps1（AD 联动代理）、backup-sync.sh（备份同步）、seed_demo_data.py（演示数据）
├── Dockerfile + docker-compose.yml  # 容器化部署
├── config.example.yaml      # 配置模板（含全部注释）
├── docs/                    # DEPLOY.md（安装部署 / Docker / 飞牛 NAS / 三平台接入 / 应急恢复）+ screenshots/
├── README.md                # 功能、架构、配置、API 与测试说明（本文档）
├── README.en.md             # 英文简介
├── CHANGELOG.md             # 开发历程、待开发计划与批次存档
└── LICENSE                  # MIT
```

### 核心模块实现逻辑

| 模块 | 实现逻辑 |
|---|---|
| **工单状态机** | `ACTIONS` 字典定义合法流转（from→to），`apply_transition` 统一入口：权限校验→状态变更→事件留痕→Webhook 发射→通知扇出。所有变更必经此入口 |
| **智能分派** | `pick_assignee` 四段链路：①关键词规则直派（建单时匹配）→ ②同类粘性（池内同类未结最多者，超 max_open 回退）→ ③weighted 算法（绩效打分，样本不足退回）→ ④轮询（当班优先）。池经过：请假过滤+类目权限+岗位路由+长耗时隔离+严格值班 五重过滤，每级池空自动回退上一级 |
| **SLA 引擎** | 建单按优先级写入截止时间（工作日历可选）；扫描任务每 60s 检查：预警→升级管理员→解决超时。挂起时快照剩余分钟并跳过扫描，恢复后按剩余时间顺延 |
| **岗位权限** | `PERM_MATRIX` 矩阵定义岗位→权限集合映射；`require_perm` 依赖注入到端点；前端按 `/auth/me` 的 perms 显隐菜单/按钮。后端为唯一执行点 |
| **优先级矩阵** | config `priority_matrix` 定义影响范围×紧急程度→优先级映射；建单时两者都填则自动计算覆盖手选值 |
| **审批节点** | 模板 `require_approval` → 建单入 `pending_approval` → admin 通过（SLA 起算+可触发 AD 任务）或驳回关闭 |
| **数据备份** | `BackupPlan` 定时计划 → `backup_service.run_due_plans` 每 5 分钟扫描 → 产出 zip/json/csv → keep_last 轮换；恢复走 RECOVER 确认+白名单文件名；备份产出后可按 `target_id` 经 `remote_backup` 推送到远端（FTPS/SMB3，凭据不回显） |
| **Webhook** | 事件先落 `webhook_deliveries` → 投递带 HMAC 签名 → 失败重试 5 次 → SSRF 防护（https+拒内网） |
| **数据看板** | `analytics_service.dashboard` 一次返回全部块（区间+粒度分桶+环比），解决类指标按 resolved_at 归属、时效剔除挂起、满意度按评价计入；权限按 category_scope 裁剪 |
| **安全密钥门禁** | 每账号一枚（`User.gate_key`，空=该账号未启用）。登录校验 `_check_gate`：已启用账号必须满足（Cookie `itops_gate` == SHA256(该账号密钥) 或 body `gate_key` 匹配）否则 403；准入 `/gate/{key}` 按用户表匹配后 302 种 HttpOnly Cookie（30 天）；重置接口 `secrets.token_urlsafe(24)` 写入用户行，重置仅影响该账号；旧版全局密钥首次访问 /gate 时自动迁移给 admin |

## MySQL 迁移演练指南（上线前必做）

1. **演练环境**：MySQL 8.x 建库 `itops_helpdesk`（charset utf8mb4）；`config.yaml` 填
   `database_url: "mysql+pymysql://user:password@127.0.0.1:3306/itops_helpdesk?charset=utf8mb4"` 并
   `pip install pymysql`
2. **建表**：直接以 MySQL 配置启动一次服务——`Base.metadata.create_all` 自动建全部表；
   `ensure_columns` 仅对 SQLite 生效（MySQL 建表即最新结构，无需补列）
3. **数据迁移**：管理台「数据备份」导出 **JSON 数据包** → 切换 MySQL 配置 → 「上传备份恢复」导入
   （JSON 与数据库无关，ID 全量保留；附件文件需手工拷贝 `backend/data/attachments/`）
4. **验证**：登录/建单/流转/看板数据抽查；对比 JSON 备份里的工单数与库内 count
5. **回退**：`config.yaml` 改回 SQLite 配置重启即可

### MySQL 连接池配置（已内置）

连接池参数在 `backend/app/models/database.py` 中统一配置（SQLite 与 MySQL 同口径）：

| 参数 | 值 | 说明 |
|---|---|---|
| `pool_size` | 20 | 常驻连接数 |
| `max_overflow` | 30 | 高峰临时连接上限（合计峰值 50 连接） |
| `pool_recycle` | 3600 | 连接回收周期（秒），需小于 MySQL `wait_timeout` |
| `pool_timeout` | 30 | 借出等待超时（秒），超时抛 TimeoutError |
| `pool_pre_ping` | MySQL 开启 | 每次借出前探活，断连自动重建 |

调整建议：MySQL 侧 `max_connections` 应 ≥ 60（50 连接 + 管理余量）；连接数对应**并发数据库操作数**而非在线用户数（SQLAlchemy 按需借还）。

## 压力测试与容量建议

以下为 2026-11-17 的实测数据：单进程部署（uvicorn + SQLite），压测工具为 100/200/500 线程并发 HTTP 建单。

| 场景 | 结果 | 说明 |
|---|---|---|
| 100 并发建单 | ✅ 100/100 成功 | 总耗时 1.0s，p50=454ms / p95=930ms |
| 200 并发建单 | ✅ 200/200 成功 | 总耗时 3.8s，无锁错误 |
| 50 混合并发（30 评论+20 受理） | ✅ 50/50 成功 | 总耗时 194ms |
| 500 瞬发（同一毫秒） | ⚠️ 483 成功 / 217 超时 | 客户端 OS 连接层限制，服务端数据零损坏 |
| **持续到达 500 单**（25 并发 × 20 批） | ✅ **500/500 成功** | 总耗时 34.7s（约 14 单/秒），每批稳定 1.4~2.1s |

**已落地的并发优化**：SQLite 写锁等待 30s、WAL 模式（读写不互斥）、会议室预约并发竞态兜底、track 接口限流。

### 容量建议

- **SQLite（默认，百人级团队推荐）**：稳态吞吐约 **14 单/秒**（持续到达），瞬时并发建议控制在 **25 以内**；500 人公司日常高峰（早高峰 30 分钟内 50~100 单）完全可承载；数据库文件放本地 SSD
- **MySQL（千人级或更高并发推荐）**：迁移后连接池峰值 50 并发数据库操作，配合 `max_connections ≥ 60`；吞吐远高于 SQLite，建议压测后再定峰值
- **通用建议**：高峰期（如周一早晨集中报修）如出现明显变慢，优先检查服务器 CPU 与磁盘 IO

## 测试

```bash
cd backend && python -m pytest     # 201 passed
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

## 安全设计要点

- **账号规则**：登录用户名仅允许字母和数字、长度需大于 4 字符（5 位及以上，管理台创建时强制）；密码长度需大于 8 字符（创建 / 管理员重置 / 自助改密 / 首次部署引导统一强制）；**姓名最长 6 个汉字**（创建/编辑强制，IM/AD 自动注册的昵称自动截断）；IM/AD 自动注册的账号标识不受此限（平台侧受控标识）
- 密码 bcrypt 哈希；JWT 签名；角色权限在服务层双重校验（API 依赖 + 状态机）；岗位权限矩阵单一事实源（`core/permissions.py`）
- 钉钉 sessionWebhook 仅放行 `https://*.dingtalk.com`；Webhook 目标默认 https + 拒内网（SSRF 防护，含 DNS rebinding 校验）
- 企微回调验签 + AES 解密按官方协议实现；不可信 XML 用 defusedxml 解析（防实体攻击）
- 出站通知与 Webhook 事件先落库再投递，失败重试，不丢消息
- 备份/恢复：确认口令（`backup_recover_confirm_password` 配置下发，留空回退默认值 RECOVER，部署时建议修改）+ 白名单文件名防穿越 + 解压走临时目录（不覆盖活库）；API Key 仅存摘要；备份文件含敏感信息需妥善保管
- 改派必填原因 + 全量操作事件留痕（时间线），支持审计报表追溯
- **后台访问安全密钥（每账号一枚）**：管理员/工程师各自持有唯一密钥，已启用账号登录需经 `/gate/{key}` 准入（HttpOnly Cookie 30 天）或登录携带；员工与未启用账号不受影响；密钥随机生成不可编辑、重置仅影响该账号；错误密钥 404 不暴露门禁；与登录失败限流（5 次/15 分钟锁 15 分钟）构成双层防爆破
- **公开 FAQ 按匿名可见过滤**：知识库文章勾选「匿名可见」（public_visible）后才出现在登录页公开常见问题页，默认不公开
- 公开接口（`/api/public/*`）只读且不含凭据/密钥字段：软件目录（仅启用项）、FAQ 正文、通用提单码；匿名工单走独立系统用户，track 查询接口限流 30 次/分钟/IP

## 常见问题

| 现象 | 处理 |
|---|---|
| 钉钉/飞书显示未连接 | 核对凭据；钉钉确认开启 Stream 模式，飞书确认选择长连接订阅并发布版本 |
| 通知发不出去 | 管理台「渠道与系统」看通知队列失败数；钉钉查 AgentId 与工作通知权限，飞书查 im:message 发送权限 |
| PushPlus 提示 token 无效 / 未实名 / 受限 | 903=token 抄错（官网一对一推送页重新复制）；905=未实名认证；900=当日超限熔断（次日凌晨自动恢复），详见「PushPlus 全平台推送」小节 |
| 企微卡片点开 404 | `public_base_url` 未改成员工可访问的地址 |
| 扫码页打不开/建单 404 | 手机与服务器是否同内网；`public_base_url` 是否正确；标签是否被停用或删除 |
| 扫码没带位置/设备信息 | 位置码需填位置；设备码需关联资产且资产里型号/IP 已填 |
| Webhook 报「解析到内网地址」 | 目标系统在内网属正常，开启 `webhook.allow_private_network` |
| AD 任务一直 pending | 域内代理未部署或令牌不对；检查 AdJobRunner.ps1 计划任务与 `ad_integration` 配置 |
| IM 建单用户名不对 | 自动注册取平台昵称，管理台「用户管理」可改；企微回调暂不含姓名 |
| 时间显示差 8 小时 | 接口返回 UTC（带 Z 后缀），前端按本地时区渲染；直查数据库请按 UTC 理解 |
| 忘记管理员密码 | 不要删库。在项目根执行 `PYTHONPATH=backend backend/.venv/bin/python -m app.cli.reset_password`，按提示输入用户名和新口令。`ITOPS_ADMIN_PASSWORD` 只在首次建库时生效。详见 [docs/DEPLOY.md](docs/DEPLOY.md)「应急恢复」 |
| 忘记安全密钥被锁在门外 | 先确认服务正常（错误密钥 404 属设计行为），再按「后台访问安全密钥」章节的应急三条路径自救（自助重置 / 其他管理员重置 / 服务器查库取回）；**MySQL / Docker / 飞牛部署的查库命令见 [docs/DEPLOY.md](docs/DEPLOY.md)「应急恢复」章节** |

## 开发路线图

**已完成里程碑**（详细历程见 [CHANGELOG.md](CHANGELOG.md)）：

- **工单核心**：状态机 / 附件 / 催单 / 邮件 / CSV 导出 / 三平台免登 / 卡片交互
- **运维效率**：智能分派 / 工单模板与合并 / SLA 工作日历 / 台账与合规巡检
- **深化扩展**：算法派单与公海 / 开放 API 与 Webhook / 审批与 AD 联动 / 会议室预约 / 实时大屏 / 数据看板与月报 / 安全密钥门禁 / 二维码四类码 / 智能分类助手 / 监控告警转工单 / 远程备份目标

**待办**（按建议优先级）：WebSocket 实时推送、批量导入与标签打印、维修联动工单、部件级配置台账、知识库向量检索问答；需外部资源的项（群内进度卡片、AI 辅助识别、多节点审批流等）与完整说明见 [CHANGELOG.md](CHANGELOG.md)「待开发计划」。

## 许可证

本项目以 [MIT License](LICENSE) 开源。第三方依赖沿用各自许可：FastAPI / SQLAlchemy / Pydantic / Element Plus / Vue — MIT，ECharts — Apache-2.0，uvicorn / httpx — BSD-3-Clause，qrcode — BSD-3-Clause，fpdf2 / ldap3 — LGPL-3.0（以各包官方元数据为准，发布前建议 `pip list --format=json` 逐包复核）。英文项目简介见 [README.en.md](README.en.md)。
