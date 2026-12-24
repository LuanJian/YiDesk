"""部件级配置台账（asset_parts）：CRUD 与权限。

覆盖：列表/新增/修改/删除、部件类型校验、越权（员工无 assets.write 被拒）、
部件归属校验（跨资产操作被拒）。
"""
from __future__ import annotations


def _mk_asset(client, headers, tag: str) -> int:
    r = client.post(
        "/api/assets",
        # 品牌/型号必填（名称字段已从设备管理移除）
        json={"asset_tag": tag, "vendor": "联想", "model": "M720", "category": "电脑"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_parts_crud_flow(client, admin_headers, employee_headers):
    aid = _mk_asset(client, admin_headers, "BOM-PC-1")

    # 列表：空
    r = client.get(f"/api/assets/{aid}/parts", headers=admin_headers)
    assert r.status_code == 200 and r.json()["items"] == []

    # 新增
    r = client.post(
        f"/api/assets/{aid}/parts",
        json={"part_type": "CPU", "name": "Intel i5-12400", "sn": "SN-CPU-001", "sort_order": 1},
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    part = r.json()
    part_id = part["id"]
    assert part["part_type"] == "CPU" and part["name"] == "Intel i5-12400"

    # 类型校验
    r = client.post(
        f"/api/assets/{aid}/parts",
        json={"part_type": "不存在的类型", "name": "x"},
        headers=admin_headers,
    )
    assert r.status_code == 400

    # 修改
    r = client.patch(
        f"/api/assets/{aid}/parts/{part_id}",
        json={"part_type": "CPU", "name": "Intel i5-12400F", "sn": "SN-CPU-001b", "note": "无核显"},
        headers=admin_headers,
    )
    assert r.status_code == 200 and r.json()["name"] == "Intel i5-12400F"
    assert r.json()["note"] == "无核显"

    # 多条部件按顺序
    r = client.post(
        f"/api/assets/{aid}/parts",
        json={"part_type": "内存", "name": "16G DDR4", "sn": "", "sort_order": 2},
        headers=admin_headers,
    )
    assert r.status_code == 201

    r = client.get(f"/api/assets/{aid}/parts", headers=admin_headers)
    assert len(r.json()["items"]) == 2

    # 删除
    r = client.delete(f"/api/assets/{aid}/parts/{part_id}", headers=admin_headers)
    assert r.status_code == 200
    r = client.get(f"/api/assets/{aid}/parts", headers=admin_headers)
    assert len(r.json()["items"]) == 1


def test_parts_require_assets_write(client, admin_headers, employee_headers):
    """员工无 assets.write：新增/修改/删除被拒，读（assets.read）不开放给员工。"""
    aid = _mk_asset(client, admin_headers, "BOM-PC-2")
    r = client.post(
        f"/api/assets/{aid}/parts",
        json={"part_type": "CPU", "name": "x"},
        headers=employee_headers,
    )
    assert r.status_code == 403
    # 员工连资产读都无权限
    r = client.get(f"/api/assets/{aid}/parts", headers=employee_headers)
    assert r.status_code == 403


def test_parts_cross_asset_blocked(client, admin_headers):
    """部件归属校验：A 资产的部件不能改到 B 资产下。"""
    a1 = _mk_asset(client, admin_headers, "BOM-PC-3")
    a2 = _mk_asset(client, admin_headers, "BOM-PC-4")
    r = client.post(
        f"/api/assets/{a1}/parts",
        json={"part_type": "CPU", "name": "CPU-A"},
        headers=admin_headers,
    )
    part_id = r.json()["id"]
    # 用 a2 的路径改 a1 的部件 → 404
    r = client.patch(
        f"/api/assets/{a2}/parts/{part_id}",
        json={"part_type": "CPU", "name": "改错"},
        headers=admin_headers,
    )
    assert r.status_code == 404
    # 删除同理
    r = client.delete(f"/api/assets/{a2}/parts/{part_id}", headers=admin_headers)
    assert r.status_code == 404
    # 原部件未受影响
    r = client.get(f"/api/assets/{a1}/parts", headers=admin_headers)
    assert r.json()["items"][0]["name"] == "CPU-A"
