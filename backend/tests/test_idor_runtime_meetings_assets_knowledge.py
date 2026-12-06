"""运行时越权复核：meetings / assets / knowledge 三文件的扫描候选逐条证实或排除。

静态扫描对这三处标出"资源标识来自请求，未观察到归属/权限约束"，
这里用员工/游客身份实际请求，验证是否真的越权。只断言拒绝码与数据未变，不保留探测数据。
"""
from __future__ import annotations


def _asset_body(tag: str) -> dict:
    return {"asset_tag": tag, "name": "越权复核资产", "category": "电脑", "status": "闲置"}


# ---------- meetings.py ----------

def test_employee_cannot_manage_meeting_rooms(client, admin_headers, employee_headers):
    room = client.post(
        "/api/meetings/rooms",
        json={"name": "越权复核会议室", "location": "3楼", "capacity": 10},
        headers=admin_headers,
    )
    assert room.status_code == 201, room.text
    rid = room.json()["id"]

    assert client.post(
        "/api/meetings/rooms", json={"name": "员工新建会议室"}, headers=employee_headers
    ).status_code == 403
    assert client.patch(
        f"/api/meetings/rooms/{rid}",
        json={"name": "员工改会议室", "location": "3楼", "capacity": 20},
        headers=employee_headers,
    ).status_code == 403
    assert client.delete(f"/api/meetings/rooms/{rid}", headers=employee_headers).status_code == 403
    assert client.post(
        f"/api/meetings/rooms/{rid}/inspections", json={"results": {}, "note": "员工填报"}, headers=employee_headers
    ).status_code == 403
    assert client.get(f"/api/meetings/rooms/{rid}/inspections", headers=employee_headers).status_code == 403
    assert client.post(
        f"/api/meetings/rooms/{rid}/inspect",
        json={"inspect_type": "定期巡检", "note": "员工巡检"}, headers=employee_headers,
    ).status_code == 403
    assert client.get("/api/meetings/stats", headers=employee_headers).status_code == 403
    assert client.get("/api/meetings/rooms").status_code == 401
    assert client.get("/api/meetings/stats").status_code == 401

    still = client.get("/api/meetings/rooms", headers=admin_headers).json()["items"]
    assert still[0]["name"] == "越权复核会议室"
    client.delete(f"/api/meetings/rooms/{rid}", headers=admin_headers)


def test_employee_cannot_touch_other_user_booking(client, admin_headers, employee_headers):
    """取消/结束/签到按 booker_id 归属校验，非本人非管理员一律拒绝。"""
    room = client.post(
        "/api/meetings/rooms", json={"name": "预约归属复核", "location": "3楼", "capacity": 10},
        headers=admin_headers,
    )
    assert room.status_code == 201, room.text
    rid = room.json()["id"]
    from datetime import date, timedelta
    # 未来预约：测取消（取消不校验时段）
    d = (date.today() + timedelta(days=1)).isoformat()
    other = client.post(
        "/api/meetings/bookings",
        json={"room_id": rid, "date": d, "start_time": "09:00", "end_time": "10:00", "title": "管理员的预约"},
        headers=admin_headers,
    )
    assert other.status_code == 201, other.text
    bid = other.json()["id"]

    assert client.delete(f"/api/meetings/bookings/{bid}", headers=employee_headers).status_code == 403
    # 当天进行中的预约：测提前结束/签到。归属校验先于时段校验，员工先撞 403。
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    now_local = datetime.now(ZoneInfo("Asia/Shanghai"))
    start_hm = (now_local + timedelta(minutes=3)).strftime("%H:%M")
    end_hm = (now_local + timedelta(hours=2)).strftime("%H:%M")
    today = date.today().isoformat()
    now_booking = client.post(
        "/api/meetings/bookings",
        json={"room_id": rid, "date": today, "start_time": start_hm, "end_time": end_hm, "title": "管理员当天预约"},
        headers=admin_headers,
    )
    assert now_booking.status_code == 201, now_booking.text
    nid = now_booking.json()["id"]
    assert client.post(f"/api/meetings/bookings/{nid}/end", headers=employee_headers).status_code == 403
    assert client.post(f"/api/meetings/bookings/{nid}/checkin", headers=employee_headers).status_code == 403

    # 管理员仍可正常操作
    assert client.delete(f"/api/meetings/bookings/{bid}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/meetings/bookings/{nid}", headers=admin_headers).status_code == 200

    # 管理员删会议室前先清掉自身预约（本测试无未开始预约，可直接删）
    assert client.delete(f"/api/meetings/rooms/{rid}", headers=admin_headers).status_code == 200


def test_booking_read_is_authenticated_but_open_to_staff(client, admin_headers, employee_headers):
    """预约列表/可用会议室仅要求登录（设计内：员工需查可约会议室），未登录 401。"""
    room = client.post(
        "/api/meetings/rooms", json={"name": "预约可见性复核", "location": "3楼", "capacity": 10},
        headers=admin_headers,
    )
    assert room.status_code == 201, room.text
    rid = room.json()["id"]
    from datetime import date, timedelta
    d = (date.today() + timedelta(days=2)).isoformat()
    assert client.get(f"/api/meetings/bookings?room_id={rid}", headers=employee_headers).status_code == 200
    assert client.get(
        f"/api/meetings/available?date={d}&start_time=09:00&end_time=10:00", headers=employee_headers
    ).status_code == 200
    assert client.get(f"/api/meetings/bookings?room_id={rid}").status_code == 401
    client.delete(f"/api/meetings/rooms/{rid}", headers=admin_headers)


# ---------- assets.py ----------

def test_employee_cannot_write_admin_asset(client, admin_headers, employee_headers):
    created = client.post("/api/assets", json=_asset_body("IDOR-ASSET-2"), headers=admin_headers)
    assert created.status_code == 201, created.text
    aid = created.json()["id"]

    assert client.post("/api/assets", json=_asset_body("员工新建资产"), headers=employee_headers).status_code == 403
    assert client.patch(
        f"/api/assets/{aid}",
        json={"asset_tag": "IDOR-ASSET-2", "name": "被篡改", "category": "电脑", "status": "报废",
              "owner_id": None, "note": ""}, headers=employee_headers,
    ).status_code == 403
    assert client.delete(f"/api/assets/{aid}", headers=employee_headers).status_code == 403
    assert client.post(
        f"/api/assets/{aid}/recover", json={"note": "x"}, headers=employee_headers
    ).status_code == 403
    assert client.post(
        f"/api/assets/{aid}/action", json={"action": "scrap"}, headers=employee_headers
    ).status_code == 403
    assert client.post("/api/assets/detect-all", headers=employee_headers).status_code == 403
    assert client.post(f"/api/assets/{aid}/detect", headers=employee_headers).status_code == 403

    still = client.get("/api/assets?q=IDOR-ASSET-2", headers=admin_headers).json()
    assert still["items"][0]["name"] == "越权复核资产"
    assert still["items"][0]["status"] == "闲置"
    client.delete(f"/api/assets/{aid}", headers=admin_headers)


def test_asset_read_and_events_open_to_all_logged_in(client, admin_headers, employee_headers):
    """资产列表与生命周期时间线是设计内的全员可读（建单参考设备状况），未登录 401。"""
    created = client.post("/api/assets", json=_asset_body("IDOR-ASSET-3"), headers=admin_headers)
    assert created.status_code == 201, created.text
    aid = created.json()["id"]
    assert client.get(f"/api/assets/{aid}/events", headers=employee_headers).status_code == 200
    assert client.get(f"/api/assets/{aid}/events").status_code == 401
    client.delete(f"/api/assets/{aid}", headers=admin_headers)


# ---------- knowledge.py ----------

def test_employee_cannot_write_knowledge_but_can_read(client, admin_headers, employee_headers):
    art = client.post(
        "/api/knowledge",
        json={"title": "越权复核文章", "content": "解决方法", "problem": "问题描述", "public_visible": True},
        headers=admin_headers,
    )
    assert art.status_code in (200, 201), art.text
    kid = art.json()["id"]

    assert client.post(
        "/api/knowledge", json={"title": "员工新文章"}, headers=employee_headers
    ).status_code == 403
    assert client.patch(
        f"/api/knowledge/{kid}", json={"title": "被员工改", "content": "x"}, headers=employee_headers
    ).status_code == 403
    assert client.delete(f"/api/knowledge/{kid}", headers=employee_headers).status_code == 403
    assert client.get(f"/api/knowledge/{kid}", headers=employee_headers).status_code == 200
    assert client.get("/api/knowledge").status_code == 401

    still = client.get(f"/api/knowledge/{kid}", headers=admin_headers).json()
    assert still["title"] == "越权复核文章"
    client.delete(f"/api/knowledge/{kid}", headers=admin_headers)
