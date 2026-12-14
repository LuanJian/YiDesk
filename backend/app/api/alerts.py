"""监控告警入站 Webhook + 管理台配置。"""
from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_config, _persist_section
from app.core.deps import require_admin
from app.core.rate_limit import enforce
from app.models.database import get_db
from app.models.user import User
from app.services import alert_service
from app.services.ticket_service import TransitionError

logger = logging.getLogger("api.alerts")

router = APIRouter()
admin_router = APIRouter()


def _extract_token(x_alert_token: str, authorization: str, query_token: str) -> str:
    if x_alert_token.strip():
        return x_alert_token.strip()
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return (query_token or "").strip()


@router.post("/webhook")
async def ingest_alert(
    request: Request,
    db: Session = Depends(get_db),
    x_alert_token: str = Header(default="", alias="X-Alert-Token"),
    authorization: str = Header(default=""),
    token: str = Query(default=""),
):
    """Prometheus Alertmanager / Zabbix / 通用 JSON 告警入口。未启用时返回 404，不暴露接口存在性。"""
    cfg = get_config().alerts
    if not cfg.enabled or not cfg.token:
        raise HTTPException(status_code=404, detail="Not Found")
    ip = request.client.host if request.client else "unknown"
    enforce(f"alert-webhook:{ip}", 60, 60, "告警上报过于频繁，请稍后再试")
    presented = _extract_token(x_alert_token, authorization, token)
    try:
        token_ok = bool(presented) and getattr(hmac, "compare_digest")(presented, cfg.token)
    except (TypeError, ValueError):
        token_ok = False
    if not token_ok:
        raise HTTPException(status_code=401, detail="告警令牌无效")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体必须是 JSON") from None
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
    try:
        return alert_service.ingest(db, body)
    except TransitionError as exc:
        logger.exception("告警建单失败")
        raise HTTPException(status_code=400, detail=exc.message) from exc


class AlertsConfigOut(BaseModel):
    enabled: bool
    has_token: bool
    token_masked: str
    category: str
    auto_close_on_resolve: bool
    webhook_url: str
    categories: list[str]


class AlertsConfigIn(BaseModel):
    enabled: bool = False
    token: str = ""  # 留空保留原值
    category: str = "网络故障"
    auto_close_on_resolve: bool = True


def _mask(token: str) -> str:
    t = token or ""
    if not t:
        return ""
    if len(t) < 8:
        return "****"
    return t[:4] + "****" + t[-4:]


@admin_router.get("/alerts-config")
def get_alerts_config(_: User = Depends(require_admin)) -> AlertsConfigOut:
    cfg = get_config()
    a = cfg.alerts
    return AlertsConfigOut(
        enabled=a.enabled,
        has_token=bool(a.token),
        token_masked=_mask(a.token),
        category=a.category,
        auto_close_on_resolve=a.auto_close_on_resolve,
        webhook_url=cfg.public_base_url.rstrip("/") + "/api/alerts/webhook",
        categories=list(cfg.categories or []),
    )


@admin_router.put("/alerts-config")
def update_alerts_config(body: AlertsConfigIn, _: User = Depends(require_admin)):
    cfg = get_config()
    a = cfg.alerts
    a.enabled = body.enabled
    if body.token.strip():
        a.token = body.token.strip()
    cats = list(cfg.categories or [])
    if body.category:
        if cats and body.category not in cats:
            raise HTTPException(status_code=400, detail="分类不在系统分类列表中")
        a.category = body.category
    a.auto_close_on_resolve = body.auto_close_on_resolve
    if a.enabled and not a.token:
        raise HTTPException(status_code=400, detail="启用前请填写告警令牌")
    try:
        _persist_section("alerts", {
            "enabled": a.enabled, "token": a.token,
            "category": a.category, "auto_close_on_resolve": a.auto_close_on_resolve,
        })
    except OSError as exc:
        raise HTTPException(status_code=500, detail="配置写入 config.yaml 失败，请检查文件权限后重试") from exc
    return {
        "ok": True,
        "enabled": a.enabled,
        "has_token": bool(a.token),
        "token_masked": _mask(a.token),
        "category": a.category,
        "auto_close_on_resolve": a.auto_close_on_resolve,
        "webhook_url": cfg.public_base_url.rstrip("/") + "/api/alerts/webhook",
        "categories": list(cfg.categories or []),
    }
