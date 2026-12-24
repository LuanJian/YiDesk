"""监控告警转工单：Prometheus / Zabbix / 通用 JSON，指纹去重与恢复关单。"""
from __future__ import annotations

import pytest

TOKEN = "alert" + "-test-token-0001"


@pytest.fixture(autouse=True)
def _reset_alerts():
    yield
    from app.core.config import get_config
    get_config().alerts.enabled = False


@pytest.fixture(autouse=True)
def _no_auto_dispatch():
    """告警恢复自动关单只针对待受理单：关闭自动派单，避免建单即被指派。"""
    from app.core.config import get_config

    cfg = get_config().dispatch
    prev = (cfg.auto_assign, cfg.sticky_same_category)
    cfg.auto_assign = False
    cfg.sticky_same_category = False
    yield
    cfg.auto_assign, cfg.sticky_same_category = prev


def _enable():
    from app.core.config import get_config
    cfg = get_config().alerts
    cfg.enabled = True
    cfg.token = TOKEN
    cfg.category = "网络故障"
    cfg.auto_close_on_resolve = True
    return cfg


def _post(client, body, token=TOKEN, **kw):
    headers = {"X-Alert-Token": token} if token is not None else {}
    return client.post("/api/alerts/webhook", json=body, headers=headers, **kw)


def test_disabled_returns_404(client):
    from app.core.config import get_config
    get_config().alerts.enabled = False
    get_config().alerts.token = TOKEN
    r = _post(client, {"title": "x", "fingerprint": "x"})
    assert r.status_code == 404
    # 未启用时不得走限流文案，避免接口被探测
    for _ in range(61):
        r = _post(client, {"title": "x", "fingerprint": "x"})
    assert r.status_code == 404


def test_bad_token_401(client):
    _enable()
    r = _post(client, {"title": "x", "fingerprint": "x"}, token="wrong-token-xxxx")
    assert r.status_code == 401


def test_employee_cannot_configure(client, employee_headers, admin_headers):
    _enable()
    assert client.get("/api/admin/alerts-config", headers=employee_headers).status_code == 403
    r = client.get("/api/admin/alerts-config", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["webhook_url"].endswith("/api/alerts/webhook")
    put = client.put(
        "/api/admin/alerts-config",
        json={"enabled": True, "token": "", "category": "网络故障", "auto_close_on_resolve": True},
        headers=admin_headers,
    )
    assert put.status_code == 200 and put.json()["enabled"] is True
    assert TOKEN not in str(put.json().get("token_masked", ""))


def test_prometheus_firing_creates_and_dedups(client, admin_headers):
    _enable()
    payload = {
        "version": "4",
        "status": "firing",
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "InstanceDown", "instance": "10.9.9.9:9100", "severity": "critical"},
                "annotations": {"summary": "节点宕机", "description": "up == 0"},
                "fingerprint": "fp-prom-1",
            }
        ],
    }
    r = _post(client, payload)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1
    no = r.json()["items"][0]["ticket_no"]
    r2 = _post(client, payload)
    assert r2.status_code == 200
    assert r2.json()["created"] == 0 and r2.json()["updated"] == 1
    assert r2.json()["items"][0]["ticket_no"] == no
    lst = client.get("/api/tickets?tab=manage&q=" + no, headers=admin_headers)
    assert lst.status_code == 200
    items = lst.json().get("items") or lst.json().get("tickets") or []
    hit = next((t for t in items if t.get("no") == no), None)
    assert hit is not None
    assert hit["priority"] == "urgent"
    assert hit["channel"] == "alert"
    assert hit["category"] == "网络故障"


def test_prometheus_resolve_closes_pending(client, admin_headers):
    _enable()
    firing = {
        "version": "4",
        "alerts": [{
            "status": "firing",
            "labels": {"alertname": "DiskFull", "instance": "host-a"},
            "annotations": {"summary": "磁盘将满"},
            "fingerprint": "fp-prom-close",
        }],
    }
    r = _post(client, firing)
    assert r.json()["created"] == 1
    resolved = {
        "version": "4",
        "alerts": [{
            "status": "resolved",
            "labels": {"alertname": "DiskFull", "instance": "host-a"},
            "annotations": {"summary": "磁盘将满"},
            "fingerprint": "fp-prom-close",
        }],
    }
    r2 = _post(client, resolved)
    assert r2.status_code == 200
    assert r2.json()["closed"] == 1


def test_zabbix_and_asset_match(client, admin_headers):
    _enable()
    tag = "ALT-PC-001"
    created = client.post(
        "/api/assets",
        json={"asset_tag": tag, "vendor": "联想", "model": "M720", "category": "电脑", "status": "在用", "ip_address": "10.8.8.8"},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    aid = created.json()["id"]
    r = _post(client, {
        "source": "zabbix",
        "event_id": "778899",
        "status": "PROBLEM",
        "severity": "High",
        "host": "web-1",
        "ip": "10.8.8.8",
        "title": "Zabbix ICMP ping",
        "message": "ICMP ping 失败",
    })
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1
    assert r.json()["items"][0]["asset_id"] == aid
    r2 = _post(client, {
        "source": "zabbix",
        "event_id": "778899",
        "status": "OK",
        "title": "Zabbix ICMP ping",
        "ip": "10.8.8.8",
    })
    assert r2.json()["closed"] == 1


def test_generic_and_processing_not_auto_closed(client, admin_headers, engineer_headers):
    _enable()
    r = _post(client, {
        "fingerprint": "gen-keep-open",
        "title": "通用告警",
        "status": "firing",
        "severity": "warning",
        "message": "foo",
    })
    assert r.json()["created"] == 1
    tid = r.json()["items"][0]["ticket_id"]
    acc = client.post(f"/api/tickets/{tid}/transition", json={"action": "accept", "note": ""}, headers=engineer_headers)
    assert acc.status_code == 200, acc.text
    r2 = _post(client, {
        "fingerprint": "gen-keep-open",
        "title": "通用告警",
        "status": "resolved",
    })
    assert r2.status_code == 200
    assert r2.json()["closed"] == 0 and r2.json()["updated"] == 1
