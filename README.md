# YiDesk

[![CI](https://github.com/LuanJian/YiDesk/actions/workflows/test.yml/badge.svg)](https://github.com/LuanJian/YiDesk/actions/workflows/test.yml)
[![Release: v1.0.0](https://img.shields.io/badge/Release-v1.0.0-blue.svg)](https://github.com/LuanJian/YiDesk/releases/tag/v1.0.0)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

对接**钉钉 / 飞书 / 企业微信**的企业内部 IT 工单台。员工在 IM 里发一条消息即可报修，IT 团队在 Web 管理台受理、流转、闭环，配套 SLA 超时催办、满意度评价、统计看板、知识库与轻量资产关联。

## 命名含义

**YiDesk = 驿（Yì）+ Desk（服务台）**。驿，取自「驿站」——中国古代传递官方文书的节点：文书抵达驿站，登记、分拣、派送、回执归档，全程留痕可查。工单亦是如此：员工的问题送达 YiDesk，在此受理、指派、处理、评价、归档——一座连接员工与 IT 团队的数字驿站。界面与产品名统一使用 **YiDesk**，中文语境下亦可直接称「驿站」。

> 面向场景：公司内部 IT 服务台。纯内网部署可用（钉钉/飞书免公网回调），单进程单端口即可运行。

---

## 目录

- [命名含义](#命名含义)
- [系统亮点](#系统亮点)
- [功能总览](#功能总览)
- [界面预览](#界面预览)
- [快速开始与部署](#快速开始与部署)
- [系统架构](#系统架构)
- [岗位权限分级](#岗位权限分级)
- [API 概览](#api-概览)
- [测试](#测试)
- [常见问题](#常见问题)
- [文档索引](#文档索引)

## 系统亮点

> 为什么选这套系统，而不是直接买一个 SaaS 工单产品——

- **一个进程跑完整套系统**：uvicorn 单进程承载 API + 钉钉 Stream / 飞书长连接 + 定时任务 + 前端静态托管，一个端口部署完，纯内网可用，钉钉/飞书免公网回调
- **一个 YAML 配置全部行为**：分类、派单权重、优先级矩阵、SLA 日历、渠道凭据、岗位映射集中在 `config.yaml`，改配置不改代码；SQLite 起步、可迁 MySQL，无消息队列与外部中间件
- **权限贴合真实 IT 团队**：角色 × 岗位双维度，菜单/按钮到数据行三层隔离，管理员全量、工程师按岗位裁剪、员工只看自己，每账号一枚安全密钥门禁
- **工单全生命周期可追溯**：状态机双层校验（API 依赖 + 服务层），流转/编辑/改派/SLA 挂起全留痕，改派必填原因，操作审计按人按类型回溯
- **员工触达零门槛**：IM 发消息即建单、扫码免登录报修、设备码全员可见避免重复提交、会议室扫码即预约，员工不需要培训
- **派单贴合作息与责任**：关键词规则 → 分类规则/部门路由 → 值班表 → 加权算法四级链路，逐级回退不滞留，规则配错也不会丢单（见 [docs/DISPATCH.md](docs/DISPATCH.md)）
- **质量有底**：201 项 pytest 覆盖状态机越权、SLA 边界、渠道加解密回环、SSRF 防护、权限矩阵、备份恢复回环、监控告警转工单；关键接口全部服务端鉴权，密钥/许可值脱敏

## 功能总览

> 功能按使用场景分组；各功能的版本演进细节统一见 [CHANGELOG.md](CHANGELOG.md)。

### 工单与派单

| 模块 | 说明 |
|---|---|
| **工单闭环** | 待受理 → 处理中 → 待确认 → 已解决 → 已关闭；支持退回、重开、撤销、改派；全流程事件留痕（时间线） |
| **工单编辑** | 标题/描述/优先级可改：发起人限待受理、工程师限未结；逐字段留痕，优先级变化按新规则重算 SLA |
| **SLA** | 按「复杂度档位 × 优先级」矩阵配置响应/解决时限（P0~P4 五档优先级 + 简单/常规/复杂/疑难四档复杂度）；剩余时限低于 20% 自动预警（`sla.warning_percent` 可配）、超时升级；重开自动重新计时 |
| **SLA 里程碑** | 模板可设「多少分钟内必须给出初步结论」：达标计入达成率（看板可见），过截止仍无响应自动提醒处理人并按模板升级；`0` = 不设 |
| **SLA 超时升级对象** | 每个模板可选升级给「管理员」或「疑难专家组」（管理员 + 岗位=工程师的在职人员），响应超时与里程碑未达标都按此投递 |
| **SLA 挂起/解挂** | 「等用户回复/等配件」暂停计时：快照剩余分钟，超时扫描与催单自动暂停，恢复后按剩余时间顺延 |
| **SLA 等待外部输入** | 一键标记「等厂商/等客户/等审批」并**自动挂起** SLA，外部输入到位后一键恢复；时间线记录具体等待原因 |
| **SLA 按单计时制** | 每张工单独立决定 5×8 工作日历或 7×24 连续计时：高难度非紧急走工作日历避免周末无效超时，阻断性故障（P0 / 影响范围全公司 / 分类白名单）强制 7×24；支持法定节假日与调休日配置 |
| **SLA 复杂度评估** | 影响范围 / 技术深度 / 协作环节三维各 1~4 分，合计 3~12 分映射四档；分类模板可预置，员工建单不填取预置值，工程师接单后可上调 |
| **SLA 分类映射** | 模板可绑定分类：命中的分类强制走该模板，优先级高于复杂度档位匹配（如「网络故障」一律走阻断性 SLA） |
| **分层考核与复发率** | 处理人明细按复杂度档位分层给达标率（防简单单稀释复杂单超时）；看板另给「7 天内同人同分类再次开单」的复发率，区别于重开率 |
| **工单模板** | 按分类定义自定义字段（文本/多行/下拉、必填），建单动态渲染、详情展示 |
| **字段级联** | 模板字段带 `visible_if` 显示条件（如选「无线」才显示 AP 位置），前后端双重校验（隐藏字段带值/可见必填为空 → 400 防绕过），模板管理台可视化配置 |
| **重复识别与合并** | 建单时标题相似度识别疑似重复（≥60%），工程师一键合并到主单（源单关闭留痕） |
| **搜索合并** | 合并弹窗支持关键词/工单号搜索任意未结工单并入，解决相似度算法认不出的改写场景 |
| **工单关注** | 工程师/主管跟单：关注后状态变更/评论同收通知；工单列表「我关注的」页签集中查看 |
| **提出者·代报修** | 建单可选「代谁报修」，提出者可见工单并同收通知；全员通讯录接口支撑 |
| **催单与加急** | 工单详情页操作区与扫码页均可一键**加急**：推送处理人；**工单已超过 30 分钟未解决或尚未指派**时同时广播其他工程师（工单台「加急工单」池可见，**一键转办**认领到自己名下并通知发起人）；30 分钟内只推送处理人不广播；与催单共用 30 分钟频控 |
| **改派留痕与操作审计** | 改派必填原因（后端强制，事件记录原处理人）；管理台「操作日志」页：登录记录与操作审计（编辑/指派改派/SLA 挂起恢复/合并/自动派单）合并为一张明细、最新在前，点击账号/姓名/IP 直接筛选，按类型与日期范围过滤 |
| **附件** | 截图/照片/文档上传（≤10MB，Web 端）；**IM 发图片自动作为附件建单**（钉钉/飞书） |
| **知识库联动** | 工单详情自动推荐相关知识文章；已解决工单一键沉淀为知识库 |
| **满意度** | 工单解决后向发起人推送评价（1–5 星），纳入工程师统计 |
| **智能分派** | 核心功能，默认开启。按「关键词 → 分类规则 → 部门路由 → 值班表」自动指派：命中分类规则在该规则工程师内轮询（当班者优先），未命中按当日值班轮询，**全部规则与值班均未配置时按顺序轮询全体在职工程师兜底**，保证每单都有归属<br>· **同分类粘性**——同类工单优先派给当前持有该类单最多的工程师（超过未结上限自动回退轮询）<br>· **岗位路由**（软件→远程、设备→现场，可配）<br>· 管理台可视化配置 |
| **派单引擎增强** | · **关键词规则库**（标题/描述命中 → 直派指定工程师，优先级+回退留痕）<br>· **长耗时隔离/打散**（模板预估时长 ≥ 阈值的单暂出候选池、当日长耗时派单上限）<br>· **严格值班 + 在岗状态**（请假一键切换，请假者所有候选池剔除）<br>· **工单公海**（未指派单池 + 一键认领）<br>· **组织架构路由**（提单部门 → 工程师池，优先于分类规则） |
| **算法派单** | `dispatch.mode: weighted`：池内按「完结率+速度+满意度 − 未结负载−被催率−重开率」加权打分选人，权重/统计窗口/最少样本可配，样本不足自动退回轮询；统计剔除 SLA 挂起时长 |
| **智能分类助手** | 建单时按标题/描述给出分类建议（TF-IDF Top3 + 优先级初判），建单弹窗一键采用；详情页相似工单与知识库推荐 |
| **类目数据权限** | 工程师可配 `category_scope`：列表/详情/分派三重过滤，超出范围的类目不可见也不参与派单 |
| **工单列表增强** | · 列字段自选显示（localStorage 偏好）<br>· **接单广场**——超过 30 分钟未分配的工单池，工程师一键「转给我」认领并计入转交工单<br>· 搜索覆盖发起人姓名/用户名；标记列移除（加急由编号红色着色表达）<br>· 关闭工单仅发起人或管理员（工程师无主动关单权限）<br>· IM/群内发「查 A-xxx」查任意工单进度（编号按优先级取 A/B/C/D 前缀） |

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
| **会议室数据指标** | · 综合区：质量指标（平均会议时长/取消率/爽约数）+ **时段热力图**（星期×小时色块矩阵）+ 部门频次附 **人均场次**（按在职部门人数折算）<br>· 会议室卡片直接显示 预约/取消率/爽约/平均时长/占用/使用率 六项<br>· no-show 依赖**到场签到**（预约人/管理员在预约开始后当天扫码页签到，未签到且已结束计为爽约，仅统计上线后预约） |

### 台账与运维场景

| 模块 | 说明 |
|---|---|
| **软件许可台账** | 许可类型/席位/到期/成本管理，密钥脱敏（完整值仅管理员），到期与席位用满自动预警 |
| **软件列表** | 公司允许安装的软件目录：列序为 状态/软件名称/软件类型/授权类型/软件来源/软件描述（描述占最大宽度）<br>· 来源分 **软件官网 / 项目地址 / 三方网站** 三类标注，标签可点击新标签页直达来源地址；适用部门筛选下拉（岗位维度已移除）<br>· 员工建单选「软件应用」可从目录**申请安装**形成闭环；工程师可据此确认装软范围<br>· 管理员维护，与软件许可同页（**菜单「软件列表」**） |
| **设备管理** | · 定位：**仅作设备信息登记与状态查询**（非资产归属/财务流程）：办公电脑 / 打印机 / 网络设备三页签<br>· 登记（编号/类型/**品牌**/**型号**/位置/状态/IP，品牌与型号必填）、工单关联、设备码贴纸引用；设备标识统一为「编号 + 品牌 + 型号」<br>· **查看弹窗**承接 IP/在线/最近检测/保修到期日/使用人/驱动地址等低频字段，表格只留扫视必需列（三页签均 8 列，无横向滚动）<br>· **全生命周期留痕**（登记/领用/归还/回收/送修/报废时间线，与详情弹窗「生命周期」页签合并展示）；TCP 在线检测<br>· **维修拆装部件溯源**——送修/修复完成登记时记录加装的硬盘/内存等与拆卸部件（名称+序列号+方向），时间线永久可查；维修操作仅限持有 assets.write 权限的登录工程师/管理员 |
| **网络设备台账** | 交换机/AP/防火墙等登记，**定时 TCP 探活**+手动检测，探活开关可配 |
| **终端合规巡检** | 巡检项可配，**PowerShell 代理脚本自动上报**（API Token 鉴权），合规率汇总，不合规**一键生成整改工单** |
| **知识库** | 文章 CRUD + 全文搜索，常见问题自助<br>· **信息来源**——每篇可登记解决出处（自述/官方文档/链接可点击），方便工程师追溯学习<br>· **公开 Wiki**——未登录员工可经登录页入口访问公开常见问题页（问题描述+解决方法自助查阅） |

### 数据与可视化

| 模块 | 说明 |
|---|---|
| **数据看板** | · 全量快照（累计/状态分布/历史满意度）+ 日期区间与日/月/年粒度分析<br>· 工单量/时效剔除挂起/满意度分布与低分明细/高频问题 Top 占比/处理人×分类构成/提单员工部门 Top，全部指标带环比<br>· 类目权限生效；CSV 导出 |
| **实时大屏** | · 深色全屏监控页：独立路由全屏显示（无侧边栏/顶栏、背景铺满零留白、任意分辨率单页无滚动，「返回管理」回工单列表），**仅管理员可见**；刷新间隔可调 10/15/30/60/120/180 秒或手动（默认 180）<br>· 指标卡两行（**本周工单**/当前未结/今日新建/今日解决 + 平均响应/平均解决/解决达标率/满意度）<br>· 左侧**工单列表**（编号按优先级着色，点击单号直达详情）+ 右侧近 30 天新建/解决柱状图 |
| **导出** | 工单 CSV（UTF-8 BOM）：**按日/按月/按年/全部**四种范围，带当前筛选条件；**运维月报 PDF**（数据看板「导出月报」，仅管理员）；**仅管理员可用**（非管理员无任何导出权限，数据看板 CSV 同） |

### 平台集成与数据安全

| 模块 | 说明 |
|---|---|
| **开放 API + Webhook** | 工单事件 HMAC-SHA256 签名 POST 到订阅地址，失败自动重试；默认仅 https 且拒绝内网地址（SSRF）；只读 `GET /api/open/tickets`（X-API-Key）供 ITSM/CRM 拉取；**监控告警转工单**（Prometheus/Zabbix/通用 Webhook，指纹去重聚合并关联资产）；管理台「消息推送」页的 Webhook 订阅 / 只读 API Key 卡片可视化管理 |
| **审批节点** | 模板可开「主管审批」：建单先入「待审批」，管理员通过才进入待受理（SLA 从通过起算），驳回即关闭，发起人可撤回 |
| **数据备份与恢复** | · 三种备份：整库 zip（SQLite 快照+附件）/ JSON 全量数据包 / 工单 CSV<br>· 多条定时计划（每天/每周/每月+时间+保留份数轮换）；备份列表下载/删除<br>· **远程备份目标**（FTPS / SMB3 / SFTP / WebDAV，加密传输）：立即备份与定时计划均可推送，凭据仅存服务端<br>· 恢复=SQLite zip 覆盖库文件（需重启）或 JSON 在线重建（保留原 ID）；支持上传备份文件恢复<br>· 恢复需二次输入确认口令（`backup_recover_confirm_password` 可配，留空回退默认值 RECOVER）并防路径穿越 |

### 权限与安全

| 模块 | 说明 |
|---|---|
| **权限** | 管理员 / 工程师 / 普通员工三角色 + 岗位分级（远程/现场/其他），JWT 登录 + **登录失败限流**（连错 5 次锁 15 分钟）；员工只能看自己的工单 |
| **岗位权限分级** | · 岗位维度：**全部工程师**可管理资产、查看软件许可与网络设备；现场运维额外拥有设备写、合规巡检、二维码标签；管理员全量<br>· 菜单/按钮按岗位裁剪；分派按岗位路由（ops_type_map 可配）；新增资产回收动作 |
| **后台访问安全密钥** | · 防止弱密码被猜测：**每个管理员/工程师账号一枚唯一密钥**（系统随机生成、不可指定不可编辑、仅可重置，入口在用户列表「操作」列「密钥」按钮）<br>· 已启用账号登录后台必须经准入链接 `http://服务器IP:8300/gate/{自己的密钥}`（30 天 HttpOnly Cookie）或登录携带<br>· 员工登录仅需访问 IP；未生成密钥的账号不受限；重置仅影响该账号 |

## 界面预览

> 按实际使用流程排列，16:9 视口实拍；另有手机端扫码（9:16 视口）。全部界面实拍共 20 张，先览登录页：

![登录页](docs/screenshots/login.png)

<details>
<summary>查看全部界面（桌面端 16 张 + 手机端 4 张）</summary>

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
    <td align="center"><b>软件列表</b><br><img src="docs/screenshots/softwares.png" alt="软件管理" width="100%" /></td>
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
    <td align="center"><b>操作日志</b><br><img src="docs/screenshots/operation-logs.png" alt="操作日志" width="100%" /></td>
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
</details>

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
> 第 ① 步不能省。不创建 `config.yaml`（或复制了却没改 `jwt_secret`）服务会拒绝启动——随仓库公开的示例密钥人人可见，凭它可伪造管理员令牌。至少改三项：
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
- **MySQL 迁移与容量**：从 SQLite 迁到 MySQL 的上线前演练步骤；压测数据与并发容量建议
- **安全设计要点**：账号规则、安全密钥门禁、出站请求与公开接口的安全口径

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
  → create_ticket：生成工单号 {A|B|C|D}-yyyyMMdd-NNNN（前缀按优先级），按优先级写入 SLA 截止时间
  → 会话内回复「✅ 已创建工单 A-xxx」
  → notify_ticket_created：给全部工程师/管理员入队 OutboxMessage → 推送工作通知/卡片
  → 工程师在管理台接单 → 状态机流转 → 通知发起人
  → 提交方案 → 发起人确认 → 关闭 → 推送评价卡片
  → SLA 扫描任务每分钟检查未结工单，超时预警/升级
```

## 岗位权限分级

角色（admin/engineer/employee）不变，新增**岗位维度**（仅 engineer 生效，admin 恒全量）：管理台「用户管理」编辑工程师时选择岗位。矩阵定义于 `backend/app/core/permissions.py`（单一事实源），前端按 `/auth/me` 返回的 `perms` 控制菜单/按钮显隐。

| 模块 / 操作 | admin | 远程运维 remote | 现场运维 field | 其他 other |
|---|---|---|---|---|
| 工单台 / 详情 / 流转 / 评论 / 加急 | ✓ | ✓ | ✓ | ✓ |
| 指派/改派/合并/挂起/关注/搜索合并 | ✓ | ✓ | ✓ | ✓ |
| 资产管理-查看/管理 | ✓ | ✓ | ✓ | ✓ |
| 软件许可-查看 / 管理 | ✓ / ✓ | ✓ / ✗ | ✓ / ✗ | ✓ / ✗ |
| 网络设备-查看 / 管理·探活 | ✓ / ✓ | ✓ / ✗ | ✓ / ✓ | ✓ / ✗ |
| 合规巡检 | ✓ | ✗ | ✓ | ✗ |
| 标签制作 | ✓ | ✗ | ✓ | ✗ |
| 统计看板 / 数据看板 | ✓ | ✓（类目范围裁剪） | ✓（同左） | ✓（同左） |
| 实时大屏（仅管理员） | ✓ | ✗ | ✗ | ✗ |
| 数据导出（仅管理员） | ✓ | ✗ | ✗ | ✗ |
| 知识库 | ✓ | ✓ | ✓ | ✓ |
| 系统设置 / 审批 / 开放平台 | ✓ | ✗ | ✗ | ✗ |

工单范围隔离由类目数据权限（category_scope）承担；分派按岗位路由的配置见 [docs/CONFIG.md「岗位权限分级」](docs/CONFIG.md#岗位权限分级)。

## API 概览

统一前缀 `/api`，认证方式 `Authorization: Bearer <JWT>`。

| 分组 | 端点 | 说明 |
|---|---|---|
| 认证 | `POST /auth/login`（已启用密钥的账号需持自己的安全密钥：准入 Cookie 或 body `gate_key`）、`GET /auth/me`（含 perms）、`POST /auth/change-password`、`POST /auth/finish-setup`（首次部署改密引导）、`GET /auth/platform-info` 与 `POST /auth/{dingtalk,feishu,wecom}-code`（登录页 OAuth 按钮数据与换码） | 登录 / 当前用户 / 改密 / 免登 |
| 用户 | `GET/POST /users`、`PATCH/DELETE /users/{id}`、`GET /users/directory`、`GET/PATCH /users/me/notify-prefs`、`GET/POST /users/me/gate-key[/reset]`（本人自助查看/重置密钥） | 管理员维护；directory 全员可查（代报修选人）；notify-prefs 为本人通知偏好；登录日志已并入「操作日志」（`GET /admin/audit/operation-logs`）；gate-key 自助仅限本人 |
| 工单 | `GET/POST /tickets`、`GET /tickets/{id}`、`PATCH /tickets/{id}`、`GET /tickets/classify-suggest`（智能分类建议）、`GET /tickets/templates/by-category`（按分类取模板）、`GET /tickets/track`（匿名查询码跟进）、`POST /tickets/batch-assign`、`batch-close` | 列表（筛选/分页/搜索/urgent）、详情、编辑；批量指派 / 关闭仅管理员 |
| 工单流转 | `POST /tickets/{id}/transition` | accept / cancel / reject_solution / confirm_resolved / finish / close / reopen / approve / reject |
| 工单协作 | `POST /tickets/{id}/comment`、`PATCH /tickets/{id}/comments/{event_id}`（评论编辑）、`/assign`（改派必填 reason）、`/rating`、`POST /tickets/{id}/urge`（催单，30 分钟频控）、`GET /tickets/{id}/similar`、`GET /tickets/{id}/knowledge-suggestions` | 评论、派单、评价、催单、相似列表、知识库推荐 |
| 加急转办 | `POST /tickets/{id}/escalate`、`POST /tickets/{id}/claim`、`GET /tickets?urgent=true` | 发起人加急；工程师转办认领 |
| SLA 挂起 | `POST /tickets/{id}/sla-suspend`、`/sla-resume` | 暂停/恢复计时（staff） |
| 工单关注 | `POST /tickets/{id}/follow`、`/unfollow`、`GET /tickets?followed=true` | 关注/取关/我关注的 |
| 合并 | `GET /tickets/{id}/merge-candidates?q=`、`POST /tickets/{id}/merge` | 搜索候选与合并 |
| 附件 | `POST /tickets/{id}/attachments` 等 | 上传/下载/预览 |
| 统计/看板 | `GET /stats/*`、`GET /analytics/dashboard`、`/analytics/export`、`GET /export/monthly-report`（运维月报 PDF） | 快览与区间分析（staff）；月报 PDF 仅管理员 |
| 知识库 | `GET/POST/PATCH/DELETE /knowledge` | 全员可读，staff 可写 |
| 资产 | `GET/POST/PATCH/DELETE /assets`、`GET /assets/options`、`POST /assets/{id}/detect`、`/detect-all`（TCP 探活）、`POST /assets/{id}/action`（回收/送修等动作）、`POST /assets/{id}/recover` | 列表/事件 staff（assets.read）；options 登录即可（建单选设备）；探活需 assets.write；动作按白名单 |
| 许可/软件/设备/合规 | `/licenses`、`/softwares`、`/network-devices`、`/compliance`、`/org-tags`（部门与岗位字典） | 按岗位权限分级；软件目录与组织字典登录即可读，写仅管理员 |
| 会议管理 | `/meetings/rooms` CRUD、`GET/POST /meetings/bookings`、`POST /meetings/bookings/recurring`、`POST /meetings/bookings/{id}/checkin`、`/end`、`GET /meetings/available`、`GET /meetings/stats`、`GET/POST /meetings/rooms/{id}/inspections`、`POST /meetings/rooms/{id}/inspect` | 预约 / 取消 / 提前结束 / 签到登录即可；会议室台账、统计、检查留痕与巡检建单需 staff |
| 二维码 | `/qr-tags` CRUD、`/qr-tags/{id}/qr.png`、`GET /qr/{code}` | 管理与扫码页数据 |
| 操作日志 | `GET /admin/audit/operation-logs` | 仅管理员；登录记录 + 操作审计的合并明细（最新在前），按日期 / 类型 / 账号 / 姓名 / IP 筛选并分页 |
| 数据备份 | `GET/POST /admin/backups`、`/plans` CRUD、`POST /admin/backups/plans/{plan_id}/run`（单条计划立即执行）、`/{file}/download`、`/restore/{file}`、`/import`、`/run`、`/targets` CRUD、`/targets/{id}/test` | 仅管理员；需确认口令（`backup_recover_confirm_password`，留空回退 RECOVER）；`/run` 与计划可带 `target_id` 推送到远端（FTPS/SMB3，凭据不回显） |
| 开放平台 | `/webhooks` CRUD、`/webhooks/api-keys`、`POST /webhooks/{sub_id}/test`（测试发送）、`GET /webhooks/{sub_id}/deliveries`（投递记录）、`GET /open/tickets`、`/ad/jobs/*` | 订阅/Key/只读拉取/AD 代理 |
| 监控告警 | `POST /alerts/webhook`、`GET/PUT /admin/alerts-config` | Prometheus/Zabbix/通用 JSON 入站（令牌鉴权，未启用 404）；配置保存写回 config.yaml |
| 管理 | `GET /admin/info`、SLA/分派/值班/模板/渠道配置、`GET /admin/outbox` 与 `POST /admin/outbox/{msg_id}/retry`（通知队列查看/手动重试）、`/callbacks/wecom` | 管理与回调 |
| 安全密钥 | `GET /users/{id}/gate-key`、`POST /users/{id}/gate-key/reset` | 每账号一枚：查看 / 随机生成重置（仅管理员，重置即旧密钥失效）；仅限管理员/工程师账号 |
| 公开接口 | `GET /public/softwares`、`GET /public/knowledge[/{id}]`、`GET /public/knowledge/search`、`GET /public/knowledge-images/{name}`、`GET /public/general-qr` | 无需认证：软件目录 / FAQ 列表与详情 / FAQ 搜索与配图 / 通用提单码（PC 端提单入口） |
| 页面准入 | `GET /gate/{key}`（非 /api 前缀） | 安全密钥准入：匹配任一账号密钥则 302 登录页 + HttpOnly Cookie（30 天），错误 404 |

## 测试

```bash
cd backend && python -m pytest     # 224 passed
```

覆盖主题、数据库连接池与目录结构见 [docs/DEV.md](docs/DEV.md)。

## 常见问题

| 现象 | 处理 |
|---|---|
| 钉钉/飞书显示未连接 | 核对凭据；钉钉确认开启 Stream 模式，飞书确认选择长连接订阅并发布版本 |
| 通知发不出去 | 管理台「渠道与系统」看通知队列失败数；钉钉查 AgentId 与工作通知权限，飞书查 im:message 发送权限 |
| PushPlus 提示 token 无效 / 未实名 / 受限 | 903=token 抄错（官网一对一推送页重新复制）；905=未实名认证；900=当日超限熔断（次日凌晨自动恢复），详见 [docs/CONFIG.md「PushPlus 全平台推送」](docs/CONFIG.md#pushplus-全平台推送) |
| 企微卡片点开 404 | `public_base_url` 未改成员工可访问的地址 |
| 扫码页打不开/建单 404 | 手机与服务器是否同内网；`public_base_url` 是否正确；标签是否被停用或删除 |
| 扫码没带位置/设备信息 | 位置码需填位置；设备码需关联资产且资产里型号/IP 已填 |
| Webhook 报「解析到内网地址」 | 目标系统在内网属正常，开启 `webhook.allow_private_network` |
| IM 建单用户名不对 | 自动注册取平台昵称，管理台「用户管理」可改；企微回调暂不含姓名 |
| 时间显示差 8 小时 | 接口返回 UTC（带 Z 后缀），前端按本地时区渲染；直查数据库请按 UTC 理解 |
| 忘记管理员密码 | 不要删库。在项目根执行 `PYTHONPATH=backend backend/.venv/bin/python -m app.cli.reset_password`，按提示输入用户名和新口令。`ITOPS_ADMIN_PASSWORD` 只在首次建库时生效。详见 [docs/DEPLOY.md](docs/DEPLOY.md)「应急恢复」 |
| 忘记安全密钥被锁在门外 | 先确认服务正常（错误密钥 404 属设计行为），再按 [docs/CONFIG.md「后台访问安全密钥」](docs/CONFIG.md#后台访问安全密钥) 的应急三条路径自救（自助重置 / 其他管理员重置 / 服务器查库取回）；**MySQL / Docker / 飞牛部署的查库命令见 [docs/DEPLOY.md](docs/DEPLOY.md)「应急恢复」章节** |

## 文档索引

| 文档 | 内容 |
|---|---|
| [README.md](README.md) | 本文档：功能总览、快速开始、架构、权限、API、测试与常见问题 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 部署：生产部署 / Docker / 飞牛 NAS / MySQL 迁移 / 容量与并发 / 安全设计 / 三平台接入 / 应急恢复 |
| [docs/CONFIG.md](docs/CONFIG.md) | 各功能配置与使用：卡片交互、通知渠道、分派与值班、SLA、二维码、备份、开放平台、安全密钥 |
| [docs/DISPATCH.md](docs/DISPATCH.md) | 工单派单规则：决策链与配置项速查 |
| [docs/DEV.md](docs/DEV.md) | 开发说明：目录结构、模块实现逻辑、连接池、测试覆盖 |
| [CHANGELOG.md](CHANGELOG.md) | 开发历程、待开发计划与批次存档 |
