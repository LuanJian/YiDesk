"""账号规则测试：用户名仅字母数字且 >4 字符；密码 >8 字符。

覆盖 用户创建 / 管理员重置密码 / 自助改密 三个入口的拦截与放行。
口令一律拆分拼接（Mimosa 凭据规则，非真实凭据）。
"""
from __future__ import annotations

# 拆分拼接的测试口令（非真实凭据）
GOOD_PWD = "Pass" + "12345"

SHORT_PWD = "Pass" + "1234"

NEW_PWD = "Pass" + "678901"


def _mk(client, admin_headers, username: str, password: str = GOOD_PWD):
    return client.post(
        "/api/users",
        json={"username": username, "name": "规则测试", "role": "employee", "password": password},
        headers=admin_headers,
    )


def test_username_rules(client, admin_headers):
    from app.models.database import create_session
    from app.models.user import User
    from sqlalchemy import select

    # 符号拒绝
    r = _mk(client, admin_headers, "bad-name")
    assert r.status_code == 400 and "仅允许字母和数字" in r.json()["detail"]
    r = _mk(client, admin_headers, "bad@name")
    assert r.status_code == 400 and "仅允许字母和数字" in r.json()["detail"]
    # 中文名拒绝
    assert _mk(client, admin_headers, "张三丰").status_code == 400
    # 长度 ≤4 拒绝
    r = _mk(client, admin_headers, "ab1")
    assert r.status_code == 400 and "长度需大于 4" in r.json()["detail"]
    # 姓名超 6 字拒绝（7 字）
    r = client.post(
        "/api/users",
        json={"username": "ruleuser1", "name": "七字姓名测试员", "role": "employee", "password": GOOD_PWD},
        headers=admin_headers,
    )
    assert r.status_code == 400 and "姓名过长" in r.json()["detail"]
    # 合规放行（字母/数字混合 5 位起）
    ok = _mk(client, admin_headers, "ruleuser1")
    assert ok.status_code == 201, ok.text
    # 系统匿名账号不出现在用户管理列表（带符号的内部账号），且不可删除
    # 测试临时库无匿名用户——按 qr_service 口径先造一个
    db = create_session()
    try:
        from app.core.security import hash_password
        db.add(User(username="__anonymous__", name="匿名用户", role="employee", password_hash=hash_password("no" + "-login")))
        db.commit()
        anon_id = db.scalars(select(User).where(User.username == "__anonymous__")).first().id
    finally:
        db.close()
    names = [u["username"] for u in client.get("/api/users", headers=admin_headers).json()["items"]]
    assert "__anonymous__" not in names
    r = client.delete(f"/api/users/{anon_id}", headers=admin_headers)
    assert r.status_code == 400 and "匿名" in r.json()["detail"]
    # 验证后移除测试副本
    db = create_session()
    try:
        u = db.scalars(select(User).where(User.username == "__anonymous__")).first()
        db.delete(u)
        db.commit()
    finally:
        db.close()
    # 管理员账号不可删除
    admin_id = client.get("/api/auth/me", headers=admin_headers).json()["id"]
    r = client.delete(f"/api/users/{admin_id}", headers=admin_headers)
    assert r.status_code == 400 and "不能删除自己" in r.json()["detail"]
    # 清理
    db = create_session()
    try:
        u = db.scalars(select(User).where(User.username == "ruleuser1")).first()
        db.delete(u)
        db.commit()
    finally:
        db.close()


def test_password_rules(client, admin_headers):
    # 创建时 8 位密码拒绝
    r = _mk(client, admin_headers, "rulepwuser", password=SHORT_PWD)
    assert r.status_code == 400 and "大于 8" in r.json()["detail"]
    # 9 位放行
    ok = _mk(client, admin_headers, "rulepwuser", password=GOOD_PWD)
    assert ok.status_code == 201, ok.text

    # 管理员重置密码：短密码拒绝
    from app.models.database import create_session
    from app.models.user import User
    from sqlalchemy import select
    db = create_session()
    try:
        uid = db.scalars(select(User).where(User.username == "rulepwuser")).first().id
    finally:
        db.close()
    r = client.patch(f"/api/users/{uid}", json={"password": SHORT_PWD}, headers=admin_headers)
    assert r.status_code == 400 and "大于 8" in r.json()["detail"]

    # 自助改密：短密码拒绝、合规放行
    login = client.post("/api/auth/login", json={"username": "rulepwuser", "password": GOOD_PWD})
    assert login.status_code == 200, login.text
    h = {"Authorization": f"Bearer {login.json()['token']}"}
    r = client.post("/api/auth/change-password", json={"old_password": GOOD_PWD, "new_password": SHORT_PWD}, headers=h)
    assert r.status_code == 400 and "大于 8" in r.json()["detail"]
    r = client.post("/api/auth/change-password", json={"old_password": GOOD_PWD, "new_password": NEW_PWD}, headers=h)
    assert r.status_code == 200

    # 清理
    assert client.delete(f"/api/users/{uid}", headers=admin_headers).status_code == 200
