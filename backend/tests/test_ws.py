"""WebSocket 实时推送回归：连接鉴权、广播投递、尽力而为不回滚。

覆盖：
- 连接管理：建连/断开计数
- 广播投递：入队后后台任务把事件送达已连接的假连接
- 尽力而为：无在线连接、工单已删除等场景不抛异常
- 端点鉴权：/api/ws 非法令牌、员工角色被拒、admin/engineer 通过
"""
from __future__ import annotations

import asyncio
import json

import pytest

from app.api.ws import check_ws_auth
from app.services.ws_service import ConnectionManager, manager, notify_ticket_changed


class _FakeWebSocket:
    """模拟已 accept 的连接，记录发送内容，供后台广播任务投递。"""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self._accepted = False

    async def accept(self) -> None:
        self._accepted = True

    async def send_text(self, text: str) -> None:
        self.sent.append(text)

    def close(self) -> None:
        pass


def test_manager_connect_disconnect_count():
    fresh = ConnectionManager()
    assert fresh.online == 0

    async def scenario():
        ws = _FakeWebSocket()
        await fresh.connect(ws)
        assert fresh.online == 1
        fresh.disconnect(ws)
        assert fresh.online == 0

    asyncio.run(scenario())


def test_drain_loop_delivers_to_connected_socket():
    """后台任务消费队列并把事件送达已连接的连接。"""
    mgr = ConnectionManager()
    ws = _FakeWebSocket()

    async def scenario():
        await mgr.connect(ws)
        await mgr.start()
        mgr.enqueue("ticket.created", {"id": 1, "no": "GD-1"})
        # 等后台任务处理完队列
        await asyncio.sleep(0.05)
        await mgr.stop()

    asyncio.run(scenario())
    assert len(ws.sent) == 1
    msg = json.loads(ws.sent[0])
    assert msg["type"] == "ticket.created"
    assert msg["data"]["no"] == "GD-1"


def test_broadcast_with_no_listeners_is_safe():
    """无在线连接时广播只清空事件，不抛异常（尽力而为）。"""
    fresh = ConnectionManager()
    asyncio.run(fresh.broadcast("ticket.created", {"id": 1}))
    assert fresh.online == 0


def test_notify_ticket_changed_tolerates_missing_ticket():
    """工单已删除等场景入队不抛异常（只记日志）。"""

    class _Db:
        def scalar(self, *a, **kw):
            return None

    notify_ticket_changed("ticket.created", _Db(), 99999999)
    assert not manager._events.empty()


def test_check_ws_auth_rejects_missing_and_invalid():
    """无令牌 / 无效令牌一律拒绝。"""
    assert check_ws_auth(None, []) is None
    assert check_ws_auth("not-a-token", []) is None
    assert check_ws_auth("", []) is None


def test_check_ws_auth_accepts_admin_and_engineer(client, admin_headers, engineer_headers):
    """admin / engineer 令牌放行。"""
    admin_token = admin_headers["Authorization"].replace("Bearer ", "")
    engineer_token = engineer_headers["Authorization"].replace("Bearer ", "")
    assert check_ws_auth(admin_token, []) == "admin"
    assert check_ws_auth(engineer_token, []) == "engineer"


def test_check_ws_auth_rejects_employee(client, employee_headers):
    """员工角色不在管理台推送通道内。"""
    emp_token = employee_headers["Authorization"].replace("Bearer ", "")
    assert check_ws_auth(emp_token, []) is None


def test_check_ws_auth_accepts_token_via_header():
    """令牌从 Authorization 头传入也能解析。"""
    from app.core.security import create_access_token

    token = create_access_token(1, "admin")
    headers = [(b"authorization", f"Bearer {token}".encode("latin-1"))]
    assert check_ws_auth(None, headers) == "admin"
