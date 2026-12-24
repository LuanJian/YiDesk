# YiDesk 部署手册

> 本文覆盖本机开发、生产部署（systemd / Docker / 飞牛 NAS）、MySQL 迁移与容量、安全设计要点，以及钉钉/飞书/企业微信三平台接入。功能总览见 [README.md](../README.md)，各功能配置见 [CONFIG.md](CONFIG.md)。

## 目录

- [快速开始（本机开发）](#快速开始本机开发)
- [部署手册（生产）](#部署手册生产)（含 [5. Docker 部署](#5-docker-部署方案可选与-systemd-方案二选一)、[6. 飞牛 NAS 部署](#6-飞牛-nasfnos部署)、[7. MySQL 迁移演练](#7-mysql-迁移演练上线前必做) 与 [8. 容量与并发建议](#8-容量与并发建议)）
- [应急恢复：忘记安全密钥 / 管理员密码](#应急恢复忘记安全密钥--管理员密码)
- [安全设计要点](#安全设计要点)
- [三平台接入指引](#三平台接入指引)

## 快速开始（本机开发）

### 后端

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
cd ..    # 回到项目根目录

# 配置：复制示例并修改必改项（见下文「部署手册（生产）」第 1 节）
cp config.example.yaml config.yaml && vi config.yaml
```

### 前端

```bash
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run build        # 产物 dist/ 由后端自动托管；仓库不分发构建产物，首次必须构建
cd ..    # 回到项目根目录
```

### 启动（项目根目录）

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8300 --app-dir backend
# 浏览器打开 http://127.0.0.1:8300，用 config.yaml 里设置的 admin_username / admin_password 登录
```

> [!IMPORTANT]
> 先创建 `config.yaml` 并改 `jwt_secret` 再启动：密钥与随仓库公开的示例值相同时，服务拒绝启动（示例密钥人人可见，凭它可伪造管理员令牌）。需要局域网访问时，启动参数改为 `--host 0.0.0.0`，并把 `public_base_url` 改成 `http://服务器IP:8300`。

> ⚠️ 务必**单 worker** 启动（不加 `--workers N`）：渠道长连接与定时任务都挂在进程内。数据库默认是项目内的 SQLite 单文件，不要起多个进程同时写它。

### macOS 开机自启

前台或 `nohup` 启动的进程会在关机或重启后消失。用用户级 launchd 拉起。项目路径如果含中文，**不要**把工作目录或日志路径直接写进 plist，launchd 会以退出码 78（EX_CONFIG）拒绝启动。改成 ASCII 路径的启动脚本，由脚本自己 `cd` 到项目根目录（必须是项目根，才会读到 `config.yaml` 和 `backend/data/helpdesk.db`）：

```bash
cat > ~/Library/LaunchAgents/yidesk-start.sh <<'EOF'
#!/bin/bash
cd "项目根目录" || exit 1
exec "项目根目录/backend/.venv/bin/python" -m uvicorn app.main:app --host 0.0.0.0 --port 8300 --app-dir backend
EOF
chmod +x ~/Library/LaunchAgents/yidesk-start.sh
cat > ~/Library/LaunchAgents/com.yidesk.helpdesk.plist <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.yidesk.helpdesk</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$HOME/Library/LaunchAgents/yidesk-start.sh</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/yidesk.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/yidesk.log</string>
</dict>
</plist>
EOF
launchctl bootout gui/$(id -u)/com.yidesk.helpdesk 2>/dev/null || true
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.yidesk.helpdesk.plist
```

上面的 `$HOME` 写在单引号 heredoc 里不会展开，复制后改成自己的绝对家目录。日志路径必须是纯 ASCII。

## 部署手册（生产）

### 1. 环境与安装

- Python ≥ 3.11（生产建议 3.11/3.12）
- Node.js ≥ 18：构建前端用。仓库不分发 `frontend/dist/` 产物，部署前必须构建（也可先在自己电脑上构建，再把 `frontend/dist/` 一并上传）

```bash
# 上传整个 YiDesk 目录到服务器，如 /opt/yidesk
cd /opt/yidesk/backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 配置
cd /opt/yidesk
cp config.example.yaml config.yaml
vi config.yaml
```

`config.yaml` 必改项：

| 配置 | 说明 |
|---|---|
| `public_base_url` | 内网实际访问地址，如 `http://192.168.1.100:8300`（IM 卡片跳转 + 二维码贴纸链接用） |
| `jwt_secret` | 改成随机长字符串：`python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `admin_password` | 初始管理员密码 |
| `dingtalk/feishu/wecom` | 按下文各平台指引填入凭据并把 `enabled` 改为 `true` |

### 2. 启动与常驻运行

```bash
cd /opt/yidesk
nohup backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8300 --app-dir backend > helpdesk.log 2>&1 &
```

- 访问 `http://<服务器IP>:8300` 登录管理台
- **务必单 worker**（不要加 `--workers N`）：渠道长连接、SLA 定时器都在该进程内
- SQLite 数据库在 `backend/data/helpdesk.db`，附件在 `backend/data/attachments/`，备份在 `backend/data/backups/`

systemd 常驻示例：

```ini
# /etc/systemd/system/yidesk.service
[Unit]
Description=YiDesk Helpdesk
After=network.target

[Service]
WorkingDirectory=/opt/yidesk
ExecStart=/opt/yidesk/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8300 --app-dir backend
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
systemctl daemon-reload && systemctl enable --now yidesk
```

### 3. 前端更新

```bash
cd frontend && npm install && npm run build
# dist/ 产物由后端自动托管，重启后端即可生效
```

### 4. 部署验证清单

部署完成后逐项确认：

- [ ] 管理台可登录，`admin` 改密
- [ ] 系统设置 → 消息推送：目标平台显示 **已连接**
- [ ] 在 IM 里给机器人发「打印机坏了」→ 收到「已创建工单 A-xxx」回复（编号前缀按优先级为 A/B/C/D）
- [ ] 管理台工单台出现该单；受理后 IM 收到状态通知
- [ ] 提交解决方案 → 发起人确认 → 关闭 → IM 收到评价提醒
- [ ] 数据看板数据正常
- [ ] 二维码：生成一个位置码 → 打印 → 手机扫码登录 → 提交工单 → 详情里能看到「扫码位置」，提交结果里能看到分派的工程师
- [ ] 把一张工单留到超时，确认收到 SLA 预警/升级通知（可临时把响应时限调成 1 分钟验证）
- [ ] 立即做一次「整库 zip」备份并下载异地保存
- [ ] （建议）系统设置 → 用户管理 → 后台访问安全密钥：**生成密钥**，并把准入链接 `http://服务器IP:8300/gate/{密钥}` 分发给全部管理员/工程师；员工登录入口 `http://服务器IP:8300/login` 无需密钥

### 5. Docker 部署方案（可选，与 systemd 方案二选一）

Docker 方式更新回滚方便、环境隔离；systemd 更轻量。数据（SQLite/附件/备份）全部落在宿主机 `./data` 目录，两种方案可平滑切换（停旧 → 拷贝 data 与 config.yaml → 起新）。

**① 构建前端产物**（镜像内只含后端，前端 dist 需宿主机先构建）：

```bash
cd frontend && npm install && npm run build && cd ..
```

**② 准备配置**：

```bash
cp config.example.yaml config.yaml && vi config.yaml
```

必改三项：`jwt_secret`（随机长字符串）、`admin_password`（首次启动后立即改密）、`public_base_url`（准入链接与二维码指向）。

**③ 构建镜像并启动**：

```bash
docker build -t yidesk .
docker compose up -d
docker compose logs -f helpdesk   # 观察启动日志（渠道连接/定时任务注册）
```

**关键点说明**：

| 项 | 说明 |
|---|---|
| 单 worker | 镜像内 CMD 固定 uvicorn 单进程——钉钉 Stream/飞书长连接与 APScheduler 全在进程内，**禁止多副本/多 worker**（会重复消费与重复调度） |
| 数据持久化 | `./data` 挂载到容器 `backend/data`：helpdesk.db + attachments/ + backups/；升级镜像数据不受影响 |
| 配置 | `./config.yaml` 只读挂载；改配置需 `docker compose restart` |
| 时区 | 镜像内置 `TZ=Asia/Shanghai`，依赖包含 `tzdata`（slim 镜像无系统时区数据，ZoneInfo 必需）——统计口径/签到/提醒/编号日期均已按上海时区计算 |
| 健康检查 | compose 自带 healthcheck（每 60s 探测首页），`docker compose ps` 查看 healthy |
| 环境变量覆盖 | 支持 `ITOPS_JWT_SECRET`、`ITOPS_ADMIN_PASSWORD`、`ITOPS_CONFIG` 等（环境变量优先于 yaml） |

**④ 升级流程**：

```bash
cd frontend && npm install && npm run build && cd ..
git pull                              # 或同步代码
docker compose build && docker compose up -d
# 旧库自动补列/数据迁移在启动时执行（upgrade.ensure_columns + 分类更名迁移），无需手工干预
```

**⑤ 备份**：数据卷内 `./data/backups/` 已含定时备份产物；建议宿主机 cron 调用 `scripts/backup-sync.sh` 异地同步，或停止容器后直接备份整个 `./data` 目录。

**⑥ 常见问题**：

- 端口占用：compose 中改映射端口（如 `"8301:8300"`），`public_base_url` 同步修改
- data 目录权限：Linux 宿主机以非 root 运行容器时需对齐 `./data` 目录属主（默认 root）
- 首次启动：自动创建 admin 账号（密码取 config），登录后立即改密并为管理员/工程师生成安全密钥

### 6. 飞牛 NAS（fnOS）部署

> 飞牛私有云 fnOS 基于 Debian 12，Docker 出厂预装，可跑标准 `docker` / `docker compose` 命令。本文步骤均按 2026 年社区公开教程核实；涉及界面名称以 fnOS 实际版本为准。
>
> **为什么必须有一台电脑配合**：YiDesk 镜像内只含后端，前端 `dist/` 需先构建（且 dist 不随源码仓库分发）——NAS 上没有 Node 环境，构建在电脑上完成。以下步骤假设你有一台能跑 npm 和浏览器的电脑。

**① 电脑端：准备项目目录**

```bash
# 在电脑上取得源码（克隆或下载解压均可）
cd frontend && npm install --registry=https://registry.npmmirror.com && npm run build
cd ..
cp config.example.yaml config.yaml && vi config.yaml
# 必改：public_base_url（填 http://NAS局域网IP:8300，二维码/准入链接用）、
#       jwt_secret（随机长字符串）、admin_password
```

完成后项目目录里应有：`backend/`、`frontend/dist/`、`Dockerfile`、`docker-compose.yml`、`config.yaml`、`config.example.yaml`。

**② NAS 端：开启 SSH 与镜像加速**

- 开启 SSH：fnOS 网页管理界面 → **设置 → 安全 → SSH**（部分版本在 **设置 → SSH**）勾选启用，默认端口 22；电脑上 `ssh 用户名@NAS的IP` 登录，`sudo -i` 切换 root
- 配置镜像加速（拉取 `python:3.12-slim` 基础镜像需要）：Docker 应用 → **镜像仓库 → 仓库设置**，添加可用加速地址（如 `https://docker.1ms.run`）；**修改后在 Docker 概览右上角停止再启动 Docker 服务**生效

**③ NAS 端：上传项目并启动**

1. fnOS 文件管理在存储空间新建目录（如 `/vol1/1000/yidesk`——`/vol1/1000/` 是飞牛用户数据的习惯路径），把电脑上整个项目目录上传进去；`config.yaml`、`docker-compose.yml`、`backend/`、`frontend/` 需保持同级关系
2. SSH 登录后进入项目目录启动（YiDesk 的 compose 使用 `build: .` 本地构建，标准 compose 直接支持）：

```bash
cd /vol1/1000/yidesk
docker compose up -d --build
docker compose logs -f helpdesk    # 观察启动日志（渠道连接/定时任务注册）
```

> **关于网页界面部署**：fnOS Docker 应用的 **Compose 页签**支持新建项目并粘贴 yml（适合直接拉现成镜像的应用）。但 YiDesk 需要本地构建镜像，Compose 对 `build:` 的界面支持未经官方文档证实——若在界面创建项目构建失败，请以上述 SSH 方式为准。

**④ 访问与验证**

- 同内网浏览器打开 `http://NAS的IP:8300`，用 `admin` / 配置的初始密码登录（首启自动建号，立即改密）；fnOS 默认不拦截容器端口，打不开时检查 fnOS 防火墙与 compose 端口映射（左端口为宿主机端口，改了需同步改 `public_base_url`）
- Docker 应用的 **容器** 页签可查看 helpdesk 容器状态与日志（绿色=运行中；compose 自带 healthcheck）
- NAS 重启后自动恢复：compose 已设 `restart: unless-stopped`，在 Docker **概览** 页确认 Docker 服务「开机自启」已开启即可
- 部署后按上文「部署验证清单」逐项确认（渠道连接/建单/二维码/备份）

**⑤ 数据与备份**

- 全部数据（SQLite + 附件 + 备份）在项目目录的 `./data/` 卷内；升级时 `docker compose pull`（如有新镜像）或更新代码后重新 `docker compose up -d --build`，数据不受影响
- 可用 fnOS 的快照/计划任务功能对 `./data` 目录做定期快照，或配合管理台内置定时备份（「系统设置 → 数据备份」）异地保存

**⑥ 与 systemd/Docker 通用方案的关系**

fnOS 方式只是「Docker 部署方案」在飞牛上的落地变体：镜像与 compose 完全一致，差异仅在——构建前端在电脑上做、目录放在 NAS 存储空间、用 SSH 执行 compose 命令。fnOS 系统重装只影响系统盘，`/vol*` 上的项目目录与 `data/` 保留即可重新拉起。

**参考来源**（2026-11 查证）：

- [飞牛NAS部署各种Docker应用通用教程（含镜像源设置/路径获取）](https://cloud.tencent.com/developer/article/2643815)
- [云瞰文档 · 飞牛fnOS 部署（Debian 12 底层/SSH compose 用法）](https://yun-kan.com/zh-CN/docs/install-fnos)
- [全网最详细介绍飞牛NAS之Docker篇（界面页签结构）](https://blog.csdn.net/qq_25467441/article/details/144373846)
- [飞牛 fnOS 开启 SSH 教程](https://blog.csdn.net/fab8611220/article/details/147817258)

### 7. MySQL 迁移演练（上线前必做）

1. **演练环境**：MySQL 8.x 建库 `itops_helpdesk`（charset utf8mb4）；`config.yaml` 填
   `database_url: "mysql+pymysql://user:password@127.0.0.1:3306/itops_helpdesk?charset=utf8mb4"` 并
   `pip install pymysql`
2. **建表**：直接以 MySQL 配置启动一次服务——`Base.metadata.create_all` 自动建全部表；
   `ensure_columns` 仅对 SQLite 生效（MySQL 建表即最新结构，无需补列）
3. **数据迁移**：管理台「数据备份」导出 **JSON 数据包** → 切换 MySQL 配置 → 「上传备份恢复」导入
   （JSON 与数据库无关，ID 全量保留；附件文件需手工拷贝 `backend/data/attachments/`）
4. **验证**：登录/建单/流转/看板数据抽查；对比 JSON 备份里的工单数与库内 count
5. **回退**：`config.yaml` 改回 SQLite 配置重启即可

### 8. 容量与并发建议

以下为 2026-11-17 的实测数据：单进程部署（uvicorn + SQLite），压测工具为 100/200/500 线程并发 HTTP 建单。

| 场景 | 结果 | 说明 |
|---|---|---|
| 100 并发建单 | ✅ 100/100 成功 | 总耗时 1.0s，p50=454ms / p95=930ms |
| 200 并发建单 | ✅ 200/200 成功 | 总耗时 3.8s，无锁错误 |
| 50 混合并发（30 评论+20 受理） | ✅ 50/50 成功 | 总耗时 194ms |
| 500 瞬发（同一毫秒） | ⚠️ 483 成功 / 217 超时 | 客户端 OS 连接层限制，服务端数据零损坏 |
| **持续到达 500 单**（25 并发 × 20 批） | ✅ **500/500 成功** | 总耗时 34.7s（约 14 单/秒），每批稳定 1.4~2.1s |

**已落地的并发优化**：SQLite 写锁等待 30s、WAL 模式（读写不互斥）、会议室预约并发竞态兜底、track 接口限流。

#### 容量建议

- **SQLite（默认，百人级团队推荐）**：稳态吞吐约 **14 单/秒**（持续到达），瞬时并发建议控制在 **25 以内**；500 人公司日常高峰（早高峰 30 分钟内 50~100 单）完全可承载；数据库文件放本地 SSD
- **MySQL（千人级或更高并发推荐）**：迁移后连接池峰值 50 并发数据库操作，配合 `max_connections ≥ 60`；吞吐远高于 SQLite，建议压测后再定峰值
- **通用建议**：高峰期（如周一早晨集中报修）如出现明显变慢，优先检查服务器 CPU 与磁盘 IO

## 应急恢复：忘记安全密钥 / 管理员密码

> **现象**：访问 `/gate/{密钥}` 返回 `{"detail":"Not Found"}`（404），或已启用密钥的账号登录提示需持密钥。
>
> **先别误判**：错误密钥一律返回 404（不暴露门禁存在性），属**设计行为**，不代表服务故障——先确认首页 `http://服务器IP:8300/` 能打开，再按下面三条路径自救。日常预防：把准入链接存进密码管理器，并给至少两名管理员各生成一枚密钥互为备份。

**路径 1：本机仍在准入期（准入 Cookie 30 天内）**

已准入设备的浏览器右上角菜单 →「安全密钥」→ 自助重置，旧密钥与旧 Cookie 立即失效并生成新链接。

**路径 2：系统内还有其他管理员**

请其在 系统设置 → 用户管理 → 目标账号「操作」列「密钥」按钮 → 重置密钥，把新准入链接发给你。重置只影响该账号。

**路径 3：唯一管理员且所有设备均被锁 → 服务器上自救**

密钥为明文存储，可直接查库取回（推荐，旧链接失效就取现值）或清空绕过。按部署形态选命令：

**SQLite（默认部署）**——在项目根目录执行：

```bash
# 取回现值，访问 http://服务器IP:8300/gate/{查到的值} 完成准入
sqlite3 backend/data/helpdesk.db "SELECT gate_key FROM users WHERE username='admin'"

# 或清空绕过：该账号此后不受门禁限制，直接访问 /login 登录，
# 再到 用户管理→密钥 重新生成并保存新链接
sqlite3 backend/data/helpdesk.db "UPDATE users SET gate_key=NULL WHERE username='admin'"
```

**MySQL 部署**——用任意 SQL 客户端连接后执行：

```sql
SELECT gate_key FROM users WHERE username = 'admin';
-- 或清空绕过：
UPDATE users SET gate_key = NULL WHERE username = 'admin';
```

**Docker / 飞牛 NAS（fnOS）部署**——在 compose 项目目录下用容器内 Python 查库（镜像不含 sqlite3 CLI，Python 内置模块即够）：

```bash
# 取回现值
docker compose exec helpdesk python - <<'EOF'
import sqlite3
conn = sqlite3.connect('/opt/itops-helpdesk/backend/data/helpdesk.db')
print(conn.execute("SELECT gate_key FROM users WHERE username='admin'").fetchone()[0])
EOF
```

```bash
# 或清空绕过（成功输出 cleared）
docker compose exec helpdesk python - <<'EOF'
import sqlite3
conn = sqlite3.connect('/opt/itops-helpdesk/backend/data/helpdesk.db')
conn.execute("UPDATE users SET gate_key=NULL WHERE username='admin'")
conn.commit()
print("cleared")
EOF
```

**注意事项**：

- 查库取回后访问 `http://服务器IP:8300/gate/{现值}`，302 跳登录页并种 30 天准入 Cookie；清空绕过只影响该账号，其他账号密钥不受影响
- 重新启用门禁：登录后 系统设置 → 用户管理 → 「密钥」→ 生成密钥，把新准入链接存进密码管理器
- 密钥明文存储是有意的设计取舍（应急恢复路径依赖）；能登录服务器的人本就掌握全部数据，此路径不构成额外越权，但**不要把查到的密钥发到聊天工具/群里**
- 忘记的是**管理员密码**（而非密钥）：不要删库。在项目根执行下面的命令，按提示输入用户名和新口令（口令不回显，不会出现在命令参数里）。成功后该账号已发出的登录令牌失效，用新口令重新登录即可。`ITOPS_ADMIN_PASSWORD` 只在首次建库时生效，改不了已经在用的账号。

```bash
PYTHONPATH=backend backend/.venv/bin/python -m app.cli.reset_password
```

Docker / 飞牛 NAS 在 compose 项目目录执行（需要能交互输入）：

```bash
docker compose exec -it -w /opt/itops-helpdesk/backend helpdesk python -m app.cli.reset_password
```

## 安全设计要点

- **账号规则**：登录用户名仅允许字母和数字、长度需大于 4 字符（5 位及以上，管理台创建时强制）；密码长度需大于 8 字符（创建 / 管理员重置 / 自助改密 / 首次部署引导统一强制）；**姓名最长 6 个汉字**（创建/编辑强制，IM/AD 自动注册的昵称自动截断）；IM/AD 自动注册的账号标识不受此限（平台侧受控标识）
- 密码 bcrypt 哈希；JWT 签名；角色权限在服务层双重校验（API 依赖 + 状态机）；岗位权限矩阵单一事实源（`core/permissions.py`）
- 钉钉 sessionWebhook 仅放行 `https://*.dingtalk.com`；Webhook 目标默认 https + 拒内网（SSRF 防护，含 DNS rebinding 校验）
- 企微回调验签 + AES 解密按官方协议实现；不可信 XML 用 defusedxml 解析（防实体攻击）
- 出站通知与 Webhook 事件先落库再投递，失败重试，不丢消息
- 备份/恢复：确认口令（`backup_recover_confirm_password` 配置下发，留空回退默认值 RECOVER，部署时建议修改）+ 白名单文件名防穿越 + 解压走临时目录（不覆盖活库）；API Key 仅存摘要；备份文件含敏感信息需妥善保管
- 改派必填原因 + 全量操作事件留痕（时间线），支持审计报表追溯
- **后台访问安全密钥（每账号一枚）**：管理员/工程师各自持有唯一密钥，已启用账号登录需经 `/gate/{key}` 准入（HttpOnly Cookie 30 天）或登录携带；员工与未启用账号不受影响；密钥随机生成不可编辑、重置仅影响该账号；错误密钥 404 不暴露门禁；与登录失败限流（5 次/15 分钟锁 15 分钟）构成双层防爆破
- **启动密钥校验**：`jwt_secret` 与随仓库公开的示例值相同则拒绝启动（防未配置时用公开密钥伪造管理员令牌）；环境变量 `ITOPS_JWT_SECRET` 可覆盖校验，跳过本项
- **公开 FAQ 按匿名可见过滤**：知识库文章勾选「匿名可见」（public_visible）后才出现在登录页公开常见问题页，默认不公开
- 公开接口（`/api/public/*`）只读且不含凭据/密钥字段：软件目录（仅启用项）、FAQ 正文、通用提单码；匿名工单走独立系统用户，track 查询接口限流 30 次/分钟/IP

## 三平台接入指引

| 平台 | 收消息方式 | 需要公网？ | 关键权限 |
|---|---|---|---|
| 钉钉 | Stream 模式（SDK 长连接） | ❌ | 机器人 + 工作通知 + AgentId |
| 飞书 | WebSocket 长连接 | ❌ | 机器人 + im:message + 通讯录读取 |
| 企业微信 | HTTP 回调（发送不需要） | 接收✅ 发送❌ | 自建应用 + 消息推送 |

### 钉钉开通（Stream 模式，免公网回调）

1. 登录[钉钉开放平台](https://open.dingtalk.com/) → **应用开发** → **创建应用**（企业内部应用 / H5 微应用均可）
2. **应用凭据**页：记录 `AppKey`（= `client_id`）、`AppSecret`（= `client_secret`）、`AgentId`
3. **添加应用能力 → 机器人**：消息接收模式选择 **Stream 模式**（无需公网地址）；记录机器人编码 `robotCode`（一般与 AppKey 相同）
4. **权限管理**：开通「企业内部应用-工作通知」，用于给工程师推送新工单通知
5. **版本管理与发布**：发布应用（企业内部应用发布后成员可见）
6. 使用方式：**单聊**直接给机器人发消息 → 自动建单；**群聊**把机器人拉进群，**@机器人** 说「打印机坏了」→ 自动建单
7. `config.yaml` 填写：

```yaml
dingtalk:
  enabled: true
  client_id: "dingXXXXXXXX"
  client_secret: "xxxxxxxx"
  agent_id: 123456789
  robot_code: ""      # 留空默认取 client_id
```

重启服务，管理台「系统设置 → 消息推送」应显示钉钉 **已连接**。

### 飞书开通（WebSocket 长连接，免公网回调）

1. 登录[飞书开放平台](https://open.feishu.cn/) → **开发者后台** → **创建企业自建应用**
2. **凭证与基础信息**：记录 `App ID`、`App Secret`
3. **添加应用能力 → 机器人**
4. **权限管理**开通：`im:message`（收发消息）、`im:message.group_at_msg:readonly`（群内 @机器人 建单）、`contact:user.base:readonly`（读取姓名用于自动注册显示名）
5. **事件与回调 → 事件配置**：订阅方式选择 **使用长连接接收事件**，添加事件 `接收消息 im.message.receive_v1`
6. **版本管理与发布**：创建版本并发布，管理员审核通过
7. `config.yaml`：

```yaml
feishu:
  enabled: true
  app_id: "cli_xxxxxxxx"
  app_secret: "xxxxxxxx"
```

使用方式同钉钉：单聊直接发，群里需 @机器人。

### 企业微信开通

**发送通知（免公网，开箱即用）：**

1. 登录[企业微信管理后台](https://work.weixin.qq.com/) → **应用管理** → **自建** → **创建应用**
2. 记录 `AgentId`、`Secret`；**我的企业 → 企业信息** 记录 `企业ID`（corp_id）
3. `config.yaml`：

```yaml
wecom:
  enabled: true
  corp_id: "wwXXXXXXXX"
  agent_id: 1000002
  corp_secret: "xxxxxxxx"
```

重启后即可收到工单通知（textcard 卡片，点击跳转管理台）。员工在企微侧「发消息建单」需要下面的回调配置。

**接收回调（需公网 HTTPS 地址，可后置）：**

企微的接收消息必须配置公网可达的 HTTPS 回调 URL。纯内网用 frp 内网穿透示例：

```ini
# frpc.ini（公网机器跑 frps，内网跑 frpc）
[yidesk]
type = https
local_ip = 127.0.0.1
local_port = 8300
custom_domains = helpdesk.example.com   # 需备案域名
```

企微管理后台 → 自建应用 → **接收消息** → 设置 API 接收：URL 填 `https://helpdesk.example.com/api/callbacks/wecom`，Token / EncodingAESKey 随机生成并**同时填入 config.yaml**；先打开开关再点企微「保存」（保存时会立刻回调验证）：

```yaml
wecom:
  callback_enabled: true
  callback_token: "企微后台生成的Token"
  callback_encoding_aes_key: "43位EncodingAESKey"
```

也可以保持 `callback_enabled: false`，一期仅用企微收通知，员工报修走钉钉/飞书或 Web。
