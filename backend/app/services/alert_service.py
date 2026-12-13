"""监控告警转工单：解析 Prometheus Alertmanager / Zabbix / 通用 JSON，按指纹去重聚合。"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_config
from app.models.knowledge import Asset
from app.models.ticket import PRIORITIES, STATUS_PENDING, Ticket
from app.models.user import User
from app.services import notify_service, ticket_service, v12_service

logger = logging.getLogger("services.alert")

_IP_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
_FP_SAFE = re.compile(r"[^A-Za-z0-9._:-]+")


@dataclass
class AlertDraft:
    source: str
    fingerprint: str
    title: str
    description: str
    priority: str
    status: str  # firing | resolved
    instance: str = ""
    host: str = ""
    ip: str = ""


def _fp_key(source: str, raw: str) -> str:
    cleaned = _FP_SAFE.sub("", (raw or "").strip())[:80]
    if not cleaned:
        cleaned = hashlib.sha256((source + raw).encode("utf-8", "replace")).hexdigest()[:16]
    return f"{source}:{cleaned}"[:128]


def _priority_from_severity(raw: str | int | None) -> str:
    s = str(raw or "").strip().lower()
    mapping = {
        "critical": "urgent", "disaster": "urgent", "urgent": "urgent", "p1": "urgent",
        "5": "urgent", "4": "urgent", "high": "high", "average": "high", "p2": "high",
        "warning": "high", "3": "high",
        "info": "medium", "notice": "medium", "p3": "medium", "2": "medium",
        "low": "low", "1": "low", "0": "low",
    }
    return mapping.get(s, "medium") if mapping.get(s) in PRIORITIES else "medium"


def extract_ip(*parts: str) -> str:
    for p in parts:
        m = _IP_RE.search(p or "")
        if m:
            return m.group(1)
    return ""


def parse_payload(body: dict) -> list[AlertDraft]:
    if not isinstance(body, dict):
        return []
    if isinstance(body.get("alerts"), list) and (
        "version" in body or any(isinstance(a, dict) and "labels" in a for a in body["alerts"])
    ):
        return _parse_prometheus(body)
    src = str(body.get("source") or "").lower()
    if src == "zabbix" or "event_id" in body or "eventid" in body or "EVENT.ID" in body:
        d = _parse_zabbix(body)
        return [d] if d else []
    d = _parse_generic(body)
    return [d] if d else []


def _parse_prometheus(body: dict) -> list[AlertDraft]:
    out: list[AlertDraft] = []
    for a in body.get("alerts") or []:
        if not isinstance(a, dict):
            continue
        labels = a.get("labels") if isinstance(a.get("labels"), dict) else {}
        ann = a.get("annotations") if isinstance(a.get("annotations"), dict) else {}
        name = str(labels.get("alertname") or "Prometheus 告警")
        instance = str(labels.get("instance") or "")
        host = str(labels.get("host") or labels.get("nodename") or "")
        fp = str(a.get("fingerprint") or labels.get("alertname") or instance or name)
        status = "resolved" if str(a.get("status") or "").lower() == "resolved" else "firing"
        title = str(ann.get("summary") or name)[:200]
        lines = [
            f"告警：{name}",
            f"实例：{instance}" if instance else "",
            f"主机：{host}" if host else "",
            str(ann.get("description") or ""),
        ]
        extra_labels = {k: v for k, v in labels.items() if k not in ("alertname", "instance")}
        if extra_labels:
            lines.append("标签：" + ", ".join(f"{k}={v}" for k, v in list(extra_labels.items())[:12]))
        desc = "\n".join(x for x in lines if x)[:4000]
        ip = extract_ip(instance, host, str(labels.get("ip") or ""))
        out.append(AlertDraft(
            source="prometheus",
            fingerprint=_fp_key("prometheus", fp),
            title=f"[告警] {title}"[:200],
            description=desc,
            priority=_priority_from_severity(labels.get("severity")),
            status=status,
            instance=instance,
            host=host,
            ip=ip,
        ))
    return out


def _is_resolved(value) -> bool:
    s = str(value or "").strip().lower()
    return s in ("0", "ok", "resolved", "resolve", "up", "normal")


def _parse_zabbix(body: dict) -> AlertDraft | None:
    event_id = str(body.get("event_id") or body.get("eventid") or body.get("EVENT.ID") or "")
    title = str(body.get("title") or body.get("event_name") or body.get("subject") or "Zabbix 告警")[:200]
    if not event_id and not title:
        return None
    host = str(body.get("host") or body.get("hostname") or body.get("HOST.NAME") or "")
    ip = str(body.get("ip") or body.get("HOST.IP") or "") or extract_ip(host)
    raw_status = body.get("status") or body.get("event_value") or body.get("value") or body.get("EVENT.VALUE")
    status = "resolved" if _is_resolved(raw_status) else "firing"
    sev = body.get("severity") or body.get("event_nseverity") or body.get("EVENT.NSEVERITY")
    msg = str(body.get("message") or body.get("opdata") or body.get("description") or "")
    lines = [f"来源：Zabbix", f"事件 ID：{event_id}" if event_id else "", f"主机：{host}" if host else "", f"IP：{ip}" if ip else "", msg]
    fp = event_id or title
    return AlertDraft(
        source="zabbix",
        fingerprint=_fp_key("zabbix", fp),
        title=f"[告警] {title}"[:200],
        description="\n".join(x for x in lines if x)[:4000],
        priority=_priority_from_severity(sev),
        status=status,
        instance=ip or host,
        host=host,
        ip=ip,
    )


def _parse_generic(body: dict) -> AlertDraft | None:
    title = str(body.get("title") or body.get("alertname") or body.get("summary") or "")
    fp = str(body.get("fingerprint") or body.get("id") or title)
    if not title and not fp:
        return None
    status = "resolved" if _is_resolved(body.get("status")) else "firing"
    instance = str(body.get("instance") or "")
    host = str(body.get("host") or body.get("hostname") or "")
    ip = str(body.get("ip") or "") or extract_ip(instance, host)
    desc = str(body.get("message") or body.get("description") or body.get("content") or title)[:4000]
    return AlertDraft(
        source=str(body.get("source") or "generic")[:16] or "generic",
        fingerprint=_fp_key(str(body.get("source") or "generic"), fp),
        title=f"[告警] {(title or fp)}"[:200],
        description=desc,
        priority=_priority_from_severity(body.get("severity") or body.get("priority")),
        status=status,
        instance=instance,
        host=host,
        ip=ip,
    )


def _system_actor(db: Session) -> User | None:
    return db.scalar(select(User).where(User.role == "admin", User.is_active.is_(True)).order_by(User.id))


def match_asset(db: Session, draft: AlertDraft) -> Asset | None:
    if draft.ip:
        hit = db.scalar(select(Asset).where(Asset.ip_address == draft.ip).order_by(Asset.id))
        if hit:
            return hit
    host = (draft.host or "").strip()
    if host:
        hit = db.scalar(
            select(Asset).where((Asset.name == host) | (Asset.asset_tag == host)).order_by(Asset.id)
        )
        if hit:
            return hit
    return None


def find_open(db: Session, fingerprint: str) -> Ticket | None:
    rows = db.scalars(
        select(Ticket)
        .where(
            Ticket.channel == "alert",
            Ticket.channel_chat_id == fingerprint,
            Ticket.merged_into_id.is_(None),
        )
        .order_by(Ticket.id.desc())
    ).all()
    for t in rows:
        if t.is_open:
            return t
    return None


def ingest(db: Session, body: dict) -> dict:
    cfg = get_config().alerts
    drafts = parse_payload(body)
    actor = _system_actor(db)
    if not actor:
        return {"received": len(drafts), "created": 0, "updated": 0, "closed": 0, "ignored": 0, "items": [], "error": "无可用管理员账号，无法建单"}
    category = cfg.category if cfg.category in (get_config().categories or []) else (get_config().categories[0] if get_config().categories else "其他问题")
    created = updated = closed = ignored = 0
    items: list[dict] = []
    for draft in drafts:
        existing = find_open(db, draft.fingerprint)
        if draft.status == "resolved":
            if not existing:
                ignored += 1
                items.append({"action": "ignored", "reason": "无对应未结工单", "fingerprint": draft.fingerprint})
                continue
            note = f"监控侧已恢复\n{draft.description}"[:1000]
            if cfg.auto_close_on_resolve and existing.status == STATUS_PENDING:
                ticket_service.add_comment(db, ticket=existing, actor=actor, content=note)
                ticket_service.apply_transition(db, ticket=existing, action="close", actor=actor, note="监控告警已恢复，自动关闭")
                notify_service.notify_transition(db, existing, "监控告警已恢复，自动关闭")
                closed += 1
                items.append({"action": "closed", "ticket_no": existing.no, "fingerprint": draft.fingerprint})
            else:
                ticket_service.add_comment(db, ticket=existing, actor=actor, content=note)
                notify_service.notify_transition(db, existing, "监控侧已恢复（工单处理中，未自动关单）")
                updated += 1
                items.append({"action": "updated", "ticket_no": existing.no, "fingerprint": draft.fingerprint, "reason": "处理中，仅留痕不关单"})
            continue
        if existing:
            cf = json.loads(existing.custom_fields or "{}")
            count = int(cf.get("alert_count") or 1) + 1
            cf["alert_count"] = count
            existing.custom_fields = json.dumps(cf, ensure_ascii=False)
            db.commit()
            ticket_service.add_comment(
                db, ticket=existing, actor=actor,
                content=f"告警再次触发（第 {count} 次）\n{draft.description}"[:1000],
            )
            updated += 1
            items.append({"action": "updated", "ticket_no": existing.no, "fingerprint": draft.fingerprint, "alert_count": count})
            continue
        asset = match_asset(db, draft)
        cf = {
            "alert_source": draft.source,
            "alert_fingerprint": draft.fingerprint,
            "alert_instance": draft.instance,
            "alert_host": draft.host,
            "alert_count": 1,
        }
        ticket = ticket_service.create_ticket(
            db,
            creator=actor,
            title=draft.title,
            description=draft.description,
            category=category,
            priority=draft.priority,
            asset_id=asset.id if asset else None,
            channel="alert",
            chat_id=draft.fingerprint,
            custom_fields=cf,
            validate_fields=False,
            skip_approval=True,
        )
        try:
            v12_service.auto_assign(db, ticket)
        except Exception:
            logger.exception("告警工单智能分派失败 %s", ticket.no)
        notify_service.notify_ticket_created(db, ticket, actor)
        created += 1
        items.append({
            "action": "created",
            "ticket_no": ticket.no,
            "ticket_id": ticket.id,
            "fingerprint": draft.fingerprint,
            "asset_id": ticket.asset_id,
        })
    try:
        notify_service.flush(db)
    except Exception:
        logger.exception("告警工单通知投递失败")
    return {
        "received": len(drafts),
        "created": created,
        "updated": updated,
        "closed": closed,
        "ignored": ignored,
        "items": items,
    }
