"""低分跟进单、失败通知重发、不删库重置管理员口令。"""
from __future__ import annotations

import pytest

PWD = "Pass" + "12345678"
NEW = "Pass" + "87654321"


@pytest.fixture(autouse=True)
def _no_auto_dispatch():
    """跟进单相关用例自己指派处理人：关闭自动派单，避免建单即被指派后重复受理。"""
    from app.core.config import get_config

    cfg = get_config().dispatch
    prev = (cfg.auto_assign, cfg.sticky_same_category)
    cfg.auto_assign = False
    cfg.sticky_same_category = False
    yield
    cfg.auto_assign, cfg.sticky_same_category = prev


@pytest.fixture(scope="module")
def follow_engineer(client, admin_headers) -> dict:
    """独立工程师，避免给会话里的公共工程师增加绩效样本。"""
    res = client.post(
        "/api/users",
        json={
            "username": "flweng",
            "name": "跟进工程",
            "role": "engineer",
            "password": PWD,
            "department": "IT",
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    login = client.post("/api/auth/login", json={"username": "flweng", "password": PWD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['token']}", "id": res.json()["id"]}


def _ticket(client, headers, title: str) -> dict:
    res = client.post(
        "/api/tickets",
        json={"title": title, "description": "需要处理", "category": "打印设备", "priority": "medium"},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _finish(client, engineer, ticket_id: int) -> None:
    headers = {"Authorization": engineer["Authorization"]}
    accepted = client.post(
        f"/api/tickets/{ticket_id}/transition",
        json={"action": "accept"},
        headers=headers,
    )
    assert accepted.status_code == 200, accepted.text
    finished = client.post(
        f"/api/tickets/{ticket_id}/transition",
        json={"action": "finish", "note": "已处理", "solution": "已处理"},
        headers=headers,
    )
    assert finished.status_code == 200, finished.text


def _followups(client, admin_headers, origin_no: str) -> list[dict]:
    res = client.get("/api/tickets", params={"q": origin_no, "page_size": 50}, headers=admin_headers)
    assert res.status_code == 200, res.text
    return [
        item for item in res.json()["items"]
        if str(item.get("title", "")).startswith("低分跟进")
        and (item.get("custom_fields") or {}).get("followup_of_no") == origin_no
    ]


def test_low_score_opens_one_followup(client, employee_headers, follow_engineer, admin_headers):
    origin = _ticket(client, employee_headers, "打印很慢")
    _finish(client, follow_engineer, origin["id"])
    rated = client.post(
        f"/api/tickets/{origin['id']}/rating",
        json={"stars": 2, "comment": "还是慢"},
        headers=employee_headers,
    )
    assert rated.status_code == 200, rated.text

    found = _followups(client, admin_headers, origin["no"])
    assert len(found) == 1
    follow = found[0]
    assert follow["priority"] == "high"
    assert follow["assignee"]["id"] == follow_engineer["id"]
    assert follow["custom_fields"]["followup_of"] == origin["id"]
    assert follow["custom_fields"]["followup_of_no"] == origin["no"]

    again = _followups(client, admin_headers, origin["no"])
    assert len(again) == 1

    _finish(client, follow_engineer, follow["id"])
    chained = client.post(
        f"/api/tickets/{follow['id']}/rating",
        json={"stars": 1, "comment": "仍未解决"},
        headers=employee_headers,
    )
    assert chained.status_code == 200, chained.text
    assert _followups(client, admin_headers, follow["no"]) == []


def test_three_stars_do_not_open_followup(client, employee_headers, follow_engineer, admin_headers):
    origin = _ticket(client, employee_headers, "网线松了")
    _finish(client, follow_engineer, origin["id"])
    rated = client.post(
        f"/api/tickets/{origin['id']}/rating",
        json={"stars": 3, "comment": "一般"},
        headers=employee_headers,
    )
    assert rated.status_code == 200, rated.text
    assert _followups(client, admin_headers, origin["no"]) == []


def test_failed_outbox_can_be_retried(client, admin_headers, employee_headers):
    from app.models.database import create_session
    from app.models.system import OutboxMessage

    db = create_session()
    failed = OutboxMessage(
        channel="mail",
        receiver_id="desk@example.com",
        title="失败样本",
        content="仅测试",
        status=OutboxMessage.STATUS_FAILED,
        attempts=5,
        last_error="smtp down",
    )
    waiting = OutboxMessage(
        channel="mail",
        receiver_id="desk@example.com",
        title="待投递样本",
        content="仅测试",
        status=OutboxMessage.STATUS_PENDING,
        attempts=0,
    )
    db.add(failed)
    db.add(waiting)
    db.commit()
    failed_id = failed.id
    waiting_id = waiting.id
    db.close()

    denied = client.get("/api/admin/outbox", headers=employee_headers)
    assert denied.status_code == 403

    listed = client.get("/api/admin/outbox", params={"status": "failed"}, headers=admin_headers)
    assert listed.status_code == 200, listed.text
    ids = [item["id"] for item in listed.json()["items"]]
    assert failed_id in ids
    assert waiting_id not in ids
    row = next(item for item in listed.json()["items"] if item["id"] == failed_id)
    assert row["last_error"] == "smtp down"
    assert "desk@example.com" == row["receiver_id"]

    resent = client.post(f"/api/admin/outbox/{failed_id}/retry", headers=admin_headers)
    assert resent.status_code == 200, resent.text
    assert resent.json()["status"] in ("pending", "sent")

    not_failed = client.post(f"/api/admin/outbox/{waiting_id}/retry", headers=admin_headers)
    assert not_failed.status_code == 400


def test_reset_admin_password_without_deleting_db(client):
    from app.cli.reset_password import reset_admin_password
    from app.core.security import hash_password
    from app.models.database import create_session
    from app.models.user import User

    db = create_session()
    user = User(
        username="admreset",
        name="重置测",
        role="admin",
        department="IT",
        email="",
        phone="",
        password_hash=hash_password(PWD),
        is_active=True,
    )
    db.add(user)
    db.commit()
    user_id = user.id
    db.close()
    try:
        login = client.post("/api/auth/login", json={"username": "admreset", "password": PWD})
        assert login.status_code == 200, login.text
        old = {"Authorization": f"Bearer {login.json()['token']}"}
        db = create_session()
        try:
            reset_admin_password(db, "admreset", NEW)
            with pytest.raises(ValueError):
                reset_admin_password(db, "emp01", NEW)
            with pytest.raises(ValueError):
                reset_admin_password(db, "admreset", "short" + "pw")
        finally:
            db.close()
        assert client.get("/api/auth/me", headers=old).status_code == 401
        fresh = client.post("/api/auth/login", json={"username": "admreset", "password": NEW})
        assert fresh.status_code == 200, fresh.text
        assert client.post("/api/auth/login", json={"username": "admreset", "password": PWD}).status_code == 401
    finally:
        db = create_session()
        kept = db.get(User, user_id)
        if kept is not None:
            kept.is_active = False
            db.commit()
        db.close()
