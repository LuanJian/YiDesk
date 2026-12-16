"""WebSocket 端点：管理台实时推送连接。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.security import decode_token
from app.services.ws_service import manager

logger = logging.getLogger("ws")
router = APIRouter()


def check_ws_auth(raw_token: str | None, headers: list[tuple[bytes, bytes]]) -> str | None:
    """从查询参数或 Authorization 头解析令牌，返回角色；无效/非管理台角色返回 None。"""
    raw = raw_token
    if not raw:
        for name, value in headers:
            if name.lower() == b"authorization":
                raw = value.decode("latin-1").removeprefix("Bearer ").strip() or None
                break
    payload = decode_token(raw) if raw else None
    if not payload:
        return None
    role = payload.get("role")
    return role if role in ("admin", "engineer") else None


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, token: str | None = None) -> None:
    """管理台实时推送通道。

    令牌从查询参数 `?token=` 或 Authorization 头传入；鉴权失败立即关闭（前端收到
    401 后回退到轮询刷新）。连接建立后由服务端广播工单变更事件，前端无需再轮询。
    """
    headers = websocket.scope.get("headers") or []
    role = check_ws_auth(token, headers)
    if role is None:
        await websocket.close(code=1008)
        return
    await manager.connect(websocket)
    try:
        # 连接建立后不再主动推数据；等待客户端的心跳 ping 维持连接
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
