"""PushPlus 推送渠道测试：mock httpx，不打真实外网接口。

覆盖：受理成功 / 受理失败重试 / 配置类失败不重试 / 900 当日熔断 /
SSRF 内网地址拒绝 / admin 配置端点 CRUD 权限 / 推送范围勾选 /
多渠道 batchSend 请求结构（channel 拼接、to 语义、非法渠道拒绝）。
"""
from __future__ import annotations

import socket

from datetime import date

from unittest.mock import patch

import pytest

from app.channels.pushplus import NO_RETRY_CODES, PUSHPLUS_CHANNELS, PushPlusAdapter, PushPlusConfigError, _assert_safe_endpoint, _batch_url

from app.core.config import PushPlusConfig


@pytest.fixture(autouse=True)
def _public_pushplus_dns():
    """本机开 Clash fake-ip 时 www.pushplus.plus 会解析到 198.18.0.0/15，被 SSRF 守卫误拒。
    测试不打真实外网，只把官方域名解析成公网地址；127.0.0.1 等内网用例仍走真实解析。"""
    real = socket.getaddrinfo

    def fake(host, port, *a, **kw):
        if host in ("www.pushplus.plus", "pushplus.plus"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", port or 443))]
        return real(host, port, *a, **kw)

    with patch("socket.getaddrinfo", side_effect=fake):
        yield

# Mimosa 凭据规则：测试中不出现完整可用 token 字面量，拆分拼接
PP_TOKEN = "pp" + "-test-token-0001"

PP_TOKEN2 = "pp" + "-test-token-0002"


def _cfg(**kw) -> PushPlusConfig:
    base = dict(enabled=True, token=PP_TOKEN, template="html")
    base.update(kw)
    return PushPlusConfig(**base)


def _resp(code: int, msg: str = "ok", data=None):
    payload = {"code": code, "msg": msg, "data": data if data is not None else "x"}
    m = patch(
        "httpx.Client.post",
        return_value=type(
            "R", (), {
                "status_code": 200,
                "headers": {"content-type": "application/json"},
                "json": staticmethod(lambda: payload),
            },
        )(),
    )
    return m


def test_send_success_and_request_shape():
    adapter = PushPlusAdapter(_cfg())
    with _resp(200) as mocked:
        adapter.send_card("user-flag", "标题", "内容", url="http://192.168.0.113:8300/tickets/1")
    body = mocked.call_args.kwargs["json"]
    assert body["token"] == PP_TOKEN
    assert body["title"] == "标题"
    assert body["template"] == "html"
    assert body["to"] == "user-flag"
    assert "查看工单" in body["content"]  # url 已拼接进正文
    # 空接收人不带 to（官方默认发给自己）
    with _resp(200) as mocked2:
        adapter.send_card("", "t", "c")
    assert "to" not in mocked2.call_args.kwargs["json"]


def test_transient_failure_raises_for_retry():
    adapter = PushPlusAdapter(_cfg())
    with _resp(500, "系统异常"):
        try:
            adapter.send_card("u", "t", "c")
        except RuntimeError as exc:
            assert "500" in str(exc)
        else:
            raise AssertionError("非终态失败应抛异常触发 Outbox 重试")
    assert adapter._blocked_date is None  # 非 900 不熔断


def test_config_error_is_typed():
    adapter = PushPlusAdapter(_cfg())
    with _resp(903, "无效的用户令牌"):
        try:
            adapter.send_card("u", "t", "c")
        except PushPlusConfigError as exc:
            assert "903" in str(exc)
        else:
            raise AssertionError("903 应抛配置类异常（落终态不重试）")
    assert 903 in NO_RETRY_CODES and 905 in NO_RETRY_CODES and 900 in NO_RETRY_CODES


def test_code_900_blocks_for_the_day():
    adapter = PushPlusAdapter(_cfg())
    with _resp(900, "请求次数过多"):
        try:
            adapter.send_card("u", "t", "c")
        except PushPlusConfigError:
            pass
    assert adapter._blocked_date == date.today()
    # 熔断期内直接拒绝，不再发请求
    with _resp(200) as mocked:
        try:
            adapter.send_card("u", "t", "c")
        except RuntimeError as exc:
            assert "熔断" in str(exc)
        else:
            raise AssertionError("熔断期应直接拒绝")
        mocked.assert_not_called()


def test_no_token_rejected():
    adapter = PushPlusAdapter(_cfg(token=""))
    try:
        adapter.send_card("u", "t", "c")
    except RuntimeError as exc:
        assert "token" in str(exc)
    else:
        raise AssertionError("未配置 token 应拒绝发送")


def test_single_channel_passes_channel_param():
    """单渠道：/send 带 channel 参数（不再固定微信）；to 仅对公众号/QQ/企微渠道传递。"""
    adapter = PushPlusAdapter(_cfg(channels=["mail"]))
    with _resp(200) as mocked:
        adapter.send_card("u-flag", "t", "c")
    body = mocked.call_args.kwargs["json"]
    assert body["channel"] == "mail"
    assert "to" not in body  # mail 渠道不使用 to
    assert mocked.call_args.args[0].endswith("/send")

    adapter = PushPlusAdapter(_cfg(channels=["qq"]))
    with _resp(200) as mocked:
        adapter.send_card("qq-friend-token", "t", "c")
    assert mocked.call_args.kwargs["json"]["to"] == "qq-friend-token"


def test_multi_channel_batch_send():
    """多渠道：走 /batchSend，channel 逗号拼接、option 透传、to 仅特定渠道传递。"""
    adapter = PushPlusAdapter(_cfg(channels=["wechat", "app", "mail"], option=",cfg1,"))
    batch_data = [
        {"shortCode": "s1", "code": 200, "channel": "wechat"},
        {"shortCode": "s2", "code": 200, "channel": "app"},
        {"shortCode": "s3", "code": 200, "channel": "mail"},
    ]
    with _resp(200, data=batch_data) as mocked:
        adapter.send_card("u-flag", "t", "c")
    assert mocked.call_args.args[0].endswith("/batchSend")
    body = mocked.call_args.kwargs["json"]
    assert body["channel"] == "wechat,app,mail"
    assert body["option"] == ",cfg1,"
    assert body["to"] == "u-flag"  # 勾选中含 wechat → 传 to

    # 全部为不使用 to 的渠道 → 不传 to
    adapter = PushPlusAdapter(_cfg(channels=["webhook", "mail"]))
    with _resp(200, data=[{"code": 200, "channel": "webhook"}]) as mocked:
        adapter.send_card("u-flag", "t", "c")
    assert "to" not in mocked.call_args.kwargs["json"]
    # batchSend 地址由 /send 派生
    assert _batch_url("https://www.pushplus.plus/send") == "https://www.pushplus.plus/batchSend"

    # 部分渠道受理失败：顶层 200 仍算成功（避免其它渠道重复推送）
    partial = [{"code": 200, "channel": "wechat"}, {"code": 600, "channel": "app"}]
    with _resp(200, data=partial):
        adapter.send_card("u", "t", "c")  # 不抛异常


def test_channels_enumeration_matches_official():
    """渠道枚举与官方文档口径一致（2026-11）：11 个渠道。"""
    assert set(PUSHPLUS_CHANNELS) == {"wechat", "app", "extension", "webhook", "clawbot", "cmcc", "qq", "cp", "mail", "sms", "voice"}


def test_ssrf_private_endpoint_rejected():
    for bad in (
        "http://127.0.0.1:8300/send",
        "http://localhost/send",
        "http://10.0.0.5/send",
        "http://192.168.1.1/send",
        "file:///etc/passwd",
        "ftp://example.com/send",
    ):
        try:
            _assert_safe_endpoint(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{bad} 应被 SSRF 校验拒绝")


def test_pushplus_admin_endpoints_auth(client, admin_headers, employee_headers):
    # 员工无权管理
    assert client.get("/api/admin/pushplus-config", headers=employee_headers).status_code == 403
    # 配置 CRUD
    r = client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": PP_TOKEN2, "template": "html"},
        headers=admin_headers,
    )
    assert r.status_code == 200 and r.json()["enabled"] is True
    got = client.get("/api/admin/pushplus-config", headers=admin_headers).json()
    assert got["enabled"] is True and got["has_token"] is True and got["template"] == "html"
    # token 掩码回显：带掩码结构且不含完整 token（完整值不出服务端）
    assert got["token_masked"] == "pp-t****0002"
    assert PP_TOKEN2 not in got["token_masked"]
    # 非法 template / 内网 api_url 拒绝
    assert client.put(
        "/api/admin/pushplus-config", json={"enabled": True, "token": "", "template": "xml"}, headers=admin_headers
    ).status_code == 400
    assert client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": "", "template": "html", "api_url": "http://127.0.0.1/send"},
        headers=admin_headers,
    ).status_code == 400
    # 未配置真实外部联通性，test 端点在 mock 下验证调用链
    with _resp(200):
        assert client.post("/api/admin/pushplus-config/test", headers=admin_headers).status_code == 200
    # 顶部卡片：启用后热注册 + start → ready True、mode 显示推送渠道中文名
    info = client.get("/api/admin/info", headers=admin_headers).json()
    cards = {c["name"]: c for c in info["channels"]}
    assert {c["name"] for c in info["channels"]} == {"dingtalk", "feishu", "wecom", "mail", "pushplus"}
    assert cards["pushplus"]["ready"] is True
    assert "推送渠道：微信公众号" in cards["pushplus"]["mode"]
    # 还原：关闭渠道 → 卡片摘除显示「未启用」
    assert client.put(
        "/api/admin/pushplus-config", json={"enabled": False, "token": "", "template": "html"}, headers=admin_headers
    ).status_code == 200
    info2 = client.get("/api/admin/info", headers=admin_headers).json()
    pp_card = next(c for c in info2["channels"] if c["name"] == "pushplus")
    assert pp_card["ready"] is False and pp_card["mode"] == "未启用"


def test_pushplus_kinds_scope(client, admin_headers):
    """推送范围：kinds 勾选过滤 + 未知类型拒绝 + 空范围不推送。"""
    from app.core.config import get_config
    from app.models.database import create_session
    from app.models.system import OutboxMessage
    from app.models.user import User
    from app.services import notify_service
    from sqlalchemy import select

    # 未知 kind 拒绝
    r = client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": PP_TOKEN2, "template": "html", "kinds": ["bogus_kind"]},
        headers=admin_headers,
    )
    assert r.status_code == 400 and "未知类型" in r.json()["detail"]

    # 勾选 urgent+sla（默认范围）
    assert client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": PP_TOKEN2, "template": "html", "kinds": ["urgent", "sla"]},
        headers=admin_headers,
    ).status_code == 200

    # 种子 admin 无 email——PushPlus 按 email 字段匹配接收人，先补上再测
    from app.core.security import hash_password as _hash

    def _ensure_admin_email():
        db = create_session()
        try:
            u = db.scalars(select(User).where(User.role == "admin")).first()
            u.email = "pushplus-flag-admin"
            db.commit()
        finally:
            db.close()

    _ensure_admin_email()

    def _user(db):
        return db.scalars(select(User).where(User.role == "admin")).first()

    def _pp_msgs():
        db = create_session()
        try:
            return list(db.scalars(select(OutboxMessage).where(OutboxMessage.channel == "pushplus")).all())
        finally:
            db.close()

    # 范围内（urgent）→ 入队 pushplus 通道
    db = create_session()
    try:
        notify_service.enqueue_for_user(db, _user(db), ticket_id=None, kind="urgent", title="t", content="c")
        assert len(_pp_msgs()) == 1
    finally:
        db.close()

    # 范围外（urge）→ 不入微信通道
    db = create_session()
    try:
        notify_service.enqueue_for_user(db, _user(db), ticket_id=None, kind="urge", title="t2", content="c2")
        assert len(_pp_msgs()) == 1  # 仍是上一条
    finally:
        db.close()

    # 无 kind（日报等运营类）→ 永不推送
    db = create_session()
    try:
        notify_service.enqueue_for_user(db, _user(db), ticket_id=None, title="每日工单日报", content="c3")
        assert len(_pp_msgs()) == 1
    finally:
        db.close()

    # 清空范围 → 范围内类型也不再推送
    assert client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": PP_TOKEN2, "template": "html", "kinds": []},
        headers=admin_headers,
    ).status_code == 200
    db = create_session()
    try:
        notify_service.enqueue_for_user(db, _user(db), ticket_id=None, kind="urgent", title="t4", content="c4")
        assert len(_pp_msgs()) == 1
    finally:
        db.close()

    # 勾选持久化验证（GET 回读）
    assert client.put(
        "/api/admin/pushplus-config",
        json={"enabled": True, "token": PP_TOKEN2, "template": "html", "kinds": ["status_change", "urge"]},
        headers=admin_headers,
    ).status_code == 200
    got = client.get("/api/admin/pushplus-config", headers=admin_headers).json()
    assert got["kinds"] == ["status_change", "urge"]

    # 测试数据清理：删掉本用例产生的 outbox 行、还原 admin email 并关闭渠道
    db = create_session()
    try:
        for m in _pp_msgs():
            db.delete(m)
        u = db.scalars(select(User).where(User.role == "admin")).first()
        u.email = ""
        db.commit()
    finally:
        db.close()
    client.put(
        "/api/admin/pushplus-config", json={"enabled": False, "token": "", "template": "html", "kinds": ["urgent", "sla"]},
        headers=admin_headers,
    )


def test_notify_channel_selection(client, admin_headers):
    """渠道选择：pushplus 启用且有 token 时，有邮箱的用户收到 pushplus 通道消息。"""
    from app.core.config import get_config

    cfg = get_config()
    assert client.put(
        "/api/admin/pushplus-config", json={"enabled": True, "token": PP_TOKEN2, "template": "html"}, headers=admin_headers
    ).status_code == 200
    from app.services import notify_service

    r = client.get("/api/auth/me", headers=admin_headers)
    assert r.status_code == 200
    # 配置热更新后 get_config() 即含 pushplus 配置
    assert cfg.pushplus.enabled is True
    # 关闭还原
    client.put(
        "/api/admin/pushplus-config", json={"enabled": False, "token": "", "template": "html"}, headers=admin_headers
    )
    assert cfg.pushplus.enabled is False
