"""设备在线探活测试：资产批量/单点探活持久化、权限与过滤规则。

探活目标 IP 统一用 127.0.0.1，探活端口指向用例独占的「已绑定但不监听」端口
（conftest 的 closed_loopback_port）——连接一定被拒绝，结果确定为「离线」，
不依赖主机上开着哪些服务，也不依赖外网。
"""
from __future__ import annotations


def _mk_asset(client, headers, tag: str, ip: str = "", status: str = "在用") -> int:
    r = client.post(
        "/api/assets",
        # 品牌/型号必填（名称字段已从设备管理移除）
        json={"asset_tag": tag, "vendor": "联想", "model": "M720", "category": "电脑", "status": status, "ip_address": ip},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_detect_all_persists_online(client, admin_headers, employee_headers, monkeypatch, closed_loopback_port):
    from app.services import ledger_service

    monkeypatch.setattr(ledger_service, "ASSET_PROBE_PORTS", [closed_loopback_port])

    a_ip = _mk_asset(client, admin_headers, "PROBE-A1", ip="127.0.0.1")
    a_noip = _mk_asset(client, admin_headers, "PROBE-A2", ip="")
    a_scrap = _mk_asset(client, admin_headers, "PROBE-A3", ip="127.0.0.1", status="报废")

    # 员工无 assets.write 权限
    assert client.post("/api/assets/detect-all", headers=employee_headers).status_code == 403

    r = client.post("/api/assets/detect-all", headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    # 只有 A1 符合条件（A2 未登记 IP、A3 报废——均被排除）；探活端口无人监听 → 确定离线
    assert d["checked"] >= 1 and d["online"] + d["offline"] == d["checked"]

    # online / last_checked_at 持久化；报废与无 IP 资产不参与
    listed = client.get("/api/assets", headers=admin_headers).json()["items"]
    by_id = {x["id"]: x for x in listed}
    assert by_id[a_ip]["online"] is False and by_id[a_ip]["last_checked_at"]
    assert by_id[a_noip]["online"] is None
    assert by_id[a_scrap]["online"] is None

    # 单点探活：无 IP 拒绝；带 IP 持久化同样结果
    assert client.post(f"/api/assets/{a_noip}/detect", headers=admin_headers).status_code == 400
    r2 = client.post(f"/api/assets/{a_ip}/detect", headers=admin_headers)
    assert r2.status_code == 200 and r2.json()["online"] is False

    # 清理
    for aid in (a_ip, a_noip, a_scrap):
        assert client.delete(f"/api/assets/{aid}", headers=admin_headers).status_code == 200
