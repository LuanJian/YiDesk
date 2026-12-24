# YiDesk — IT Helpdesk & Ticketing

> Naming: **Yi** from 驿站 (Yìzhàn, the ancient courier post where official documents were received, dispatched, and archived) + **Desk**. A digital post station connecting employees and IT — see the Chinese README for details.

English quick overview. For the complete documentation, read both:

- [README.md](README.md) — features, architecture, permission matrix, API, testing, FAQ (authoritative)
- [docs/DEPLOY.md](docs/DEPLOY.md) — local setup, production deployment (systemd / Docker / fnOS NAS), MySQL migration, capacity, security, and the DingTalk / Feishu / WeCom integration guide

A single-process, self-hosted helpdesk platform for internal IT / desktop-support teams. Employees raise tickets from DingTalk, Feishu (Lark), or WeCom (WeChat Work) — or by scanning a QR sticker — while the IT team triages, dispatches, and closes everything in a Vue 3 admin console. Designed for a pure intranet deployment: one Python process serves the API, IM long connections, background jobs, and the built frontend on a single port.

## Highlights

- **Single process, zero middleware** — FastAPI + SQLite (MySQL-ready): uvicorn carries the REST API, DingTalk Stream / Feishu WebSocket clients, APScheduler jobs, and static frontend hosting together (port `8300`). No public callback URL, no domain or TLS certificate needed on an intranet.
- **Unified IM channel adapter** — inbound messages from all three platforms normalize into one `TicketDraft`; outbound cards share one interface. DingTalk uses Stream mode and Feishu a WebSocket long connection, so both are callback-free. An optional PushPlus integration delivers notifications to WeChat, mobile app, QQ, WeCom, e-mail, or any webhook target (DingTalk/Feishu/bark/...) via PushPlus multi-channel fan-out — no per-platform adapters needed; scope is configurable (by default only urgent and SLA-breach notices) to stay within the free daily quota.
- **Four-level dispatch engine** — QR designated-code → keyword rules → category rules / department route / duty roster → weighted scoring (completion rate, speed, satisfaction, load, SLA urgency), with sticky assignment, long-task isolation, leave filtering, a claim pool ("ticket marketplace"), and graceful fallback at every level. When no rules or duty roster are configured, tickets are round-robined across all active engineers so every ticket gets an owner. Full decision chain documented in the Chinese docs/DISPATCH.md.
- **Full lifecycle with audit trail** — ticket state machine (API guard + service layer), merge groups with cascade transfer/close, SLA on a complexity-band × priority matrix (five priorities P0–P4, four complexity bands) with per-ticket business-vs-natural timing (5×8 calendar for hard non-urgent work, forced 7×24 for blocking incidents), suspension, satisfaction ratings, mandatory reason on reassignment, per-action event timeline, and an audit report.
- **Employee reach with zero training** — IM message → ticket, QR scan → anonymous reporting (no login), device codes visible to everyone to avoid duplicates, meeting-room code → booking, self-service guest entries on the login page.
- **Ops toolbox included** — QR asset tags (location / device / designated-engineer / meeting-room codes), software catalog with install-request loop, license ledger with expiry alerts, device inventory with TCP probing and repair part tracing, terminal compliance agent (PowerShell), meeting-room booking with check-in / no-show stats and inspection cycles, real-time wallboard, analytics dashboard with YoY, monthly PDF report. Prometheus / Zabbix / generic JSON webhooks can open tickets with fingerprint dedup and auto-close on resolve.
- **Security by default** — per-account gate key with URL admission (HttpOnly cookie) for admin/engineer sign-in, login rate limiting, SSRF-guarded webhooks, HMAC-signed deliveries, hashed API keys, masked license keys, admin-only export, and a public API surface that is read-only and credential-free.
- **Quality** — 224 pytest cases covering state-machine authorization, SLA edges, channel encrypt/decrypt round-trips, SSRF protection, the permission matrix, backup/restore round-trips, remote backup targets (FTPS/SMB3), and monitoring-alert ticket ingest; a dedicated runtime authorization test suite probes cross-role access (employee → admin assets/tickets, guest → private/open APIs) and asserts every denial.

## Quick start

```bash
# 1. Config: copy the example and edit the required values (see below)
cp config.example.yaml config.yaml

# 2. Backend (Python 3.11+)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd ..

# 3. Frontend (the repo ships no build output, so build it once; the server serves frontend/dist)
cd frontend
npm install && npm run build
cd ..

# 4. Run from the project root — single worker!
uvicorn app.main:app --host 127.0.0.1 --port 8300 --app-dir backend
```

> [!IMPORTANT]
> Create `config.yaml` before the first start and change `jwt_secret`: if it still equals the public example value the server refuses to start (the example secret is known to everyone and can be used to forge admin tokens). Change at least: `jwt_secret` (a random long string, e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`), `admin_password`, and — once deployed on a server — `public_base_url`. This quick start listens on `127.0.0.1` only; to let colleagues on the LAN connect, start with `--host 0.0.0.0` and point `public_base_url` at `http://<server-ip>:8300`.

Open `http://127.0.0.1:8300` and sign in with the `admin_username` / `admin_password` you set (the setup wizard will prompt you to change the password on first login). Run uvicorn with a **single worker** — the IM long connections and scheduler jobs live inside the process.

## Testing

```bash
cd backend && python -m pytest   # 224 passed
```

## Documentation

| Topic | Where |
|---|---|
| Feature overview, permission matrix, API reference, testing, FAQ | [README.md](README.md) (Chinese, authoritative) |
| Local setup, production deployment (systemd / Docker / fnOS NAS), MySQL migration, capacity, security, platform setup, deployment checklist | [docs/DEPLOY.md](docs/DEPLOY.md) (Chinese) |
| DingTalk Stream / Feishu WebSocket / WeCom callback setup per platform | [docs/DEPLOY.md](docs/DEPLOY.md) § 三平台接入指引 |
| Version history and roadmap | [CHANGELOG.md](CHANGELOG.md) |

## License

Released under the [MIT License](LICENSE). Third-party dependencies keep their own licenses (FastAPI/SQLAlchemy/Element Plus/Vue — MIT; ECharts — Apache-2.0; uvicorn/httpx/qrcode — BSD; fpdf2/ldap3 — LGPL-3.0); verify against each package's metadata before redistribution.
