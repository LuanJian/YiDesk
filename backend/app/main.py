"""应用入口：初始化数据库、挂载 API、启动渠道长连接与定时任务、托管前端静态文件。

单进程部署：uvicorn app.main:app --host 0.0.0.0 --port 8300（务必单 worker，

渠道长连接与调度器都挂在进程内）。

"""

from __future__ import annotations

import logging

from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI

from fastapi.responses import FileResponse

from fastapi.staticfiles import StaticFiles

from app.api import api_router

from app.api.gate import migrate_legacy_gate, router as gate_router  # /gate 准入抽取为独立模块

from app.channels.registry import registry

from app.core.config import get_config

from app.models.database import Base, create_session, get_engine, init_engine

from app.models.user import User

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger("main")

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

def _seed(db) -> None:

    """首启初始化：管理员账号、SLA 规则。"""

    from sqlalchemy import func, select

    from app.core.security import hash_password

    from app.models.system import SlaRule

    if not db.scalar(select(func.count()).select_from(User)):

        cfg = get_config()

        db.add(

            User(

                username=cfg.admin_username,

                name=cfg.admin_name,

                role="admin",

                password_hash=hash_password(cfg.admin_password),

            )

        )

        logger.info("已创建初始管理员: %s", cfg.admin_username)

    # 按档位逐条幂等补齐：老库已有多档时也能补上新增的档位（如 P0 阻断）

    from app.models.ticket import PRIORITIES as _PRIO

    existing = {r.priority for r in db.scalars(select(SlaRule)).all()}

    for p in _PRIO:

        if p in existing:

            continue

        rule = getattr(get_config().sla, p)

        db.add(SlaRule(priority=p, response_minutes=rule.response_minutes, resolve_minutes=rule.resolve_minutes))

    _seed_sla_templates(db)

    _seed_default_templates(db)

    db.commit()

# 内置默认 SLA 模板——按复杂度档位分五条（阻断性单独一条，强制 7×24）
# 空表时整体初始化；用户改过的模板不会被覆盖。对应 docs/SLA-PLAN.md「2.2 SLA 模板矩阵」。
_DEFAULT_SLA_TEMPLATES = [
    # (name, band, priority, response, resolve, calendar_mode, milestone, escalate_to, sort)
    ("标准操作", "simple", "", 10, 60, "business", 0, "admin", 10),
    ("常规故障", "normal", "", 30, 240, "business", 120, "admin", 20),
    ("复杂协作", "complex", "", 60, 480, "business", 240, "expert", 30),
    ("疑难攻关", "hard", "", 60, 1440, "business", 1440, "expert", 40),
    ("阻断性故障", "", "critical", 10, 120, "natural", 60, "admin", 1),
]


def _seed_sla_templates(db) -> None:
    """SLA 模板空表时初始化五条默认模板（老库的 sla_rules 保留不动，作为无模板时的回退）。"""
    from sqlalchemy import func, select

    from app.models.system import SlaTemplate

    if db.scalar(select(func.count()).select_from(SlaTemplate)):
        return
    for name, band, prio, resp, res, mode, milestone, esc, sort in _DEFAULT_SLA_TEMPLATES:
        db.add(SlaTemplate(
            name=name, complexity_band=band, priority=prio,
            response_minutes=resp, resolve_minutes=res,
            calendar_mode=mode, milestone_minutes=milestone, escalate_to=esc,
            sort=sort, enabled=True,
        ))
    logger.info("已初始化 %d 条默认 SLA 模板", len(_DEFAULT_SLA_TEMPLATES))


# 内置默认工单模板——每个分类一条（fields 提取自建单表单的分类专属选项

# 管理台「工单模板」可视化编辑）；按分类幂等补齐（该分类无启用模板时才创建，不覆盖用户改动）

_DEFAULT_TEMPLATES = [

    ("软件安装", "软件安装申请", [], "默认字段走「申请软件」专属下拉；可在此追加部门/岗位等补充说明字段"),

    ("硬件设备", "硬件设备申报", [{"key": "设备类型", "label": "设备类型", "type": "select",

                               "options": ["笔记本", "台式机", "显示器", "键盘鼠标", "其他设备"], "required": False}], ""),

    ("打印设备", "打印设备报修", [{"key": "故障类型", "label": "故障类型", "type": "select",

                               "options": ["连接打印机无法正常打印", "打印报错", "设备报修"], "required": False}], ""),

    ("网络故障", "网络故障申报", [{"key": "故障类型", "label": "故障类型", "type": "select",

                               "options": ["无法访问网络", "无法访问网站", "网站显示异常"], "required": False}], ""),

    ("账号权限", "账号权限申请", [{"key": "申请类型", "label": "申请类型", "type": "select",

                               "options": ["账户密码找回", "账户权限申请"], "required": False}], ""),

    ("其他问题", "其他问题上报", [], "自由描述；可在此追加影响范围、期望完成时间等补充字段"),

]

def _seed_default_templates(db) -> None:

    import json

    from sqlalchemy import func, select

    from app.models.system import TicketTemplate

    created = 0

    filled = 0

    for category, name, fields, _note in _DEFAULT_TEMPLATES:

        has = db.scalar(

            select(func.count()).select_from(TicketTemplate).where(TicketTemplate.category == category, TicketTemplate.enabled.is_(True))

        )

        if has:

            # 分类已有启用模板：fields 为空时补默认字段定义（不覆盖用户已配置的内容）

            tpl = db.scalar(

                select(TicketTemplate).where(TicketTemplate.category == category, TicketTemplate.enabled.is_(True)).order_by(TicketTemplate.id)

            )

            if not (tpl.fields or "").strip() or tpl.fields == "[]":

                tpl.fields = json.dumps(fields, ensure_ascii=False)

                filled += 1

            continue

        db.add(

            TicketTemplate(

                name=name,

                category=category,

                priority="medium",

                fields=json.dumps(fields, ensure_ascii=False),

                enabled=True,

            )

        )

        created += 1

    if created:

        logger.info("已补齐默认工单模板 %d 条（分类：%s）", created, "、".join(c for c, *_ in _DEFAULT_TEMPLATES))

    if filled:

        logger.info("已为 %d 条空字段模板填充默认字段定义", filled)

def _build_adapters() -> None:

    cfg = get_config()

    if cfg.dingtalk.enabled:

        from app.channels.dingtalk import DingTalkAdapter

        registry.register(DingTalkAdapter(cfg.dingtalk))

        logger.info("钉钉渠道已启用（Stream 模式）")

    if cfg.feishu.enabled:

        from app.channels.feishu import FeishuAdapter

        registry.register(FeishuAdapter(cfg.feishu))

        logger.info("飞书渠道已启用（长连接模式）")

    if cfg.wecom.enabled:

        from app.channels.wecom import WeComAdapter

        registry.register(WeComAdapter(cfg.wecom))

        logger.info("企业微信渠道已启用（应用消息）")

    if cfg.mail.enabled:

        from app.channels.mail import MailAdapter

        registry.register(MailAdapter(cfg.mail))

        logger.info("邮件通知渠道已启用（SMTP %s）", cfg.mail.smtp_host)

    if cfg.pushplus.enabled:

        from app.channels.pushplus import PushPlusAdapter

        registry.register(PushPlusAdapter(cfg.pushplus))

        logger.info("PushPlus 通知渠道已启用（%s）", cfg.pushplus.api_url)

@asynccontextmanager

async def lifespan(app: FastAPI):

    # 启动前安全校验：JWT 弱密钥拒绝启动（防未配置时凭默认值伪造令牌）

    cfg_jwt = get_config()

    if len(cfg_jwt.jwt_secret) < 32:

        raise RuntimeError("jwt_secret 过弱（需至少 32 字符）。请在 config.yaml 配置或设置环境变量 ITOPS_JWT_SECRET。")

    from app.jobs import scheduler as jobs

    db = create_session()

    try:

        _seed(db)

    finally:

        db.close()

    _build_adapters()

    registry.start_all()

    jobs.start()

    # WebSocket 广播后台任务：消费变更事件队列，推给在线管理台连接
    from app.services.ws_service import manager as ws_manager

    await ws_manager.start()

    logger.info("%s 启动完成", get_config().app_name)

    yield

    jobs.shutdown()

    registry.stop_all()

    await ws_manager.stop()

def create_app() -> FastAPI:

    cfg = get_config()

    init_engine(cfg.resolved_database_url())

    from app.models.meeting import MeetingBooking, MeetingRoom, RoomInspection  # noqa: F401 注册会议室三表到 metadata

    from app.models.qr import QrTag  # noqa: F401 注册 qr_tags 到 metadata（create_all 建表）

    from app.models.login_log import LoginLog  # noqa: F401 注册登录日志到 metadata（create_all 建表）

    from app.models.asset_part import AssetPart  # noqa: F401 注册部件台账 asset_parts 到 metadata（create_all 建表）

    from app.models.rate_hit import RateHit  # noqa: F401 注册频率限制表

    from app.models.upgrade import ensure_columns

    Base.metadata.create_all(get_engine())

    ensure_columns()  # 旧库升级：assets 补 ip_address/model 列

    app = FastAPI(title=cfg.app_name, lifespan=lifespan)

    # 安全响应头：MIME 嗅探、点击劫持防护（SPA 同源部署）

    @app.middleware("http")

    async def _security_headers(request, call_next):

        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"

        response.headers["X-Frame-Options"] = "DENY"

        response.headers["Referrer-Policy"] = "same-origin"

        return response

    app.include_router(api_router, prefix="/api")

    # /gate/{key} 准入路由与旧版全局密钥迁移抽取至 app/api/gate.py；

    # 准入路由挂根路径（不带 /api 前缀，准入链接印在贴纸上须稳定）；迁移为一次性动作移到启动时执行

    app.include_router(gate_router)

    migrate_legacy_gate()

    # 前端构建产物托管（SPA 回退到 index.html）

    if (FRONTEND_DIST / "index.html").exists():

        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)

        async def spa(full_path: str):  # noqa: ANN202

            if full_path.startswith(("api/", "docs", "openapi.json", "redoc")):

                return FileResponse(FRONTEND_DIST / "index.html", status_code=404)

            candidate = (FRONTEND_DIST / full_path).resolve()

            if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST)):

                return FileResponse(candidate)

            # index.html 不缓存：版本更新后 hash chunk 引用立即生效，避免旧缓存白屏

            return FileResponse(FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})

    return app

app = create_app()
