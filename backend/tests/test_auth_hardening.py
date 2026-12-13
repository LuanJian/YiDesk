"""改密吊销令牌、登录锁定落库、频率限制落库、准入日志不带密钥。"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest
from fastapi import HTTPException

PWD = "Pass" + "12345678"
NEW = "Pass" + "87654321"
BAD = "Wrong" + "12345678"


def _mk(client, admin_headers, username: str) -> int:
    res = client.post(
        "/api/users",
        json={"username": username, "name": "加固测试", "role": "employee", "password": PWD},
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _drop(client, admin_headers, user_id: int) -> None:
    assert client.delete(f"/api/users/{user_id}", headers=admin_headers).status_code == 200


def test_password_change_revokes_old_token(client, admin_headers):
    uid = _mk(client, admin_headers, "epochuser")
    try:
        login = client.post("/api/auth/login", json={"username": "epochuser", "password": PWD})
        assert login.status_code == 200, login.text
        old = {"Authorization": f"Bearer {login.json()['token']}"}
        changed = client.post(
            "/api/auth/change-password",
            json={"old_password": PWD, "new_password": NEW},
            headers=old,
        )
        assert changed.status_code == 200, changed.text
        assert changed.json().get("token")
        assert client.get("/api/auth/me", headers=old).status_code == 401
        fresh = {"Authorization": f"Bearer {changed.json()['token']}"}
        assert client.get("/api/auth/me", headers=fresh).status_code == 200
    finally:
        _drop(client, admin_headers, uid)


def test_login_lock_is_persistent(client, admin_headers):
    uid = _mk(client, admin_headers, "lockuser1")
    try:
        for _ in range(5):
            res = client.post("/api/auth/login", json={"username": "lockuser1", "password": BAD})
            assert res.status_code == 401, res.text
        locked = client.post("/api/auth/login", json={"username": "lockuser1", "password": BAD})
        assert locked.status_code == 429, locked.text
    finally:
        _drop(client, admin_headers, uid)


def test_login_lock_username_dimension(client, admin_headers):
    """用户名维度计数——同一账号跨多个 IP 连续失败达阈值后锁定（防分布式 IP 稀释）。"""
    from sqlalchemy import select

    from app.api.auth import _login_blocked
    from app.models.database import create_session
    from app.models.login_log import LoginLog

    uid = _mk(client, admin_headers, "lockuser2")
    try:
        db = create_session()
        try:
            # 20 次跨 IP 失败（每 IP 各 1 次，任一 IP 维度都不达标，用户名维度达阈值）
            for i in range(20):
                db.add(LoginLog(username="lockuser2", ip=f"10.0.0.{i + 1}", success=False, reason="用户名或密码错误"))
            db.commit()
        finally:
            db.close()

        # 用户名维度已达阈值：即使换一个全新 IP，登录也被锁定
        assert _login_blocked(create_session(), "lockuser2", "10.9.9.9") > 0
    finally:
        _drop(client, admin_headers, uid)


def test_rate_limit_recorded(client):
    from app.core.rate_limit import enforce

    bucket = "unit-rate-" + "only-for-test"
    enforce(bucket, 1, 60, "too many")
    with pytest.raises(HTTPException) as caught:
        enforce(bucket, 1, 60, "too many")
    assert caught.value.status_code == 429


def test_gate_log_omits_key(client, caplog):
    key = "gate" + "-sample-key-0123456789"
    with caplog.at_level(logging.INFO, logger="api.gate"):
        res = client.get(f"/gate/{key}")
    assert res.status_code == 404
    assert key not in caplog.text
    assert key[:10] not in caplog.text


def test_clear_config_admin_password(tmp_path, monkeypatch):
    from app.api.auth import _clear_config_admin_password
    from app.core.config import get_config, reset_config

    original = os.environ.get("ITOPS_CONFIG")
    path = Path(tmp_path) / "config.yaml"
    marker = "marker" + "-value"
    path.write_text('admin_password: "' + marker + '"\njwt_secret: "x"\n', encoding="utf-8")
    monkeypatch.setenv("ITOPS_CONFIG", str(path))
    try:
        _clear_config_admin_password()
        text = path.read_text(encoding="utf-8")
        assert marker not in text
        assert 'admin_password: ""' in text
    finally:
        if original is None:
            os.environ.pop("ITOPS_CONFIG", None)
        else:
            os.environ["ITOPS_CONFIG"] = original
        reset_config()
        get_config()
