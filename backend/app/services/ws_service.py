"""WebSocket 实时推送：工单状态变更即时送达管理台。

设计：
- 管理台（admin/engineer）经 `/api/ws?token=<JWT>` 建立连接；服务端按令牌解析用户，
  非法令牌直接拒绝（403 握手关闭）。
- 工单关键变更（建单/流转/评论/改派/合并/加急转办）在提交后广播给全部在线连接，
  替代前端的 45s 轮询。事件只带工单摘要（编号/标题/状态/处理人），列表与大屏
  收到后按需刷新当前页数据，不做全量轮询。
- 广播是尽力而为：发不出去只记日志，绝不回滚业务事务——WS 断了不能影响工单流转。

线程安全：业务函数多为同步 def（在线程池执行，没有 running event loop），
因此事件进队列、由 lifespan 里启动的后台任务统一广播，避免在调用点直接碰 loop。
"""
from __future__ import annotations

import asyncio
import json
import logging
import queue
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("ws")

# 广播给在线管理台连接的事件类型（前端按类型决定刷新哪块）
WS_EVENTS = {
    "ticket.created",
    "ticket.transitioned",
    "ticket.commented",
    "ticket.assigned",
    "ticket.merged",
    "ticket.escalated",
}

class ConnectionManager:
    """管理台 WebSocket 连接池与广播。"""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._events: "queue.Queue[tuple[str, dict[str, Any]]]" = queue.Queue()

    def enqueue(self, event: str, payload: dict[str, Any]) -> None:
        self._events.put((event, payload))

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        logger.info("WS 连接建立（在线 %d）", self.online)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("WS 连接断开（在线 %d）", self.online)

    @property
    def online(self) -> int:
        return len(self._connections)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        """向全部在线连接广播事件；单个连接发不出去仅移除并记日志。"""
        if event not in WS_EVENTS:
            return
        message = json.dumps({"type": event, "data": payload}, ensure_ascii=False)
        async with self._lock:
            conns = list(self._connections)
        stale: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_text(message)
            except Exception:  # noqa: BLE001  连接已断：移除并继续，不中断其余连接
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)

    async def _drain_loop(self) -> None:
        """后台任务：消费事件队列并广播（在事件循环里运行，可安全发 WS 帧）。

        用短轮询而非阻塞式 to_thread(queue.get)：后者在空队列上会卡在线程里，
        取消任务时线程无法中断，导致 stop() 永久挂起。轮询让取消立即生效。
        """
        while True:
            try:
                event, payload = self._events.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.05)
                continue
            await self.broadcast(event, payload)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._drain_loop())

    async def stop(self) -> None:
        task = getattr(self, "_task", None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


manager = ConnectionManager()


def notify_ticket_changed(event: str, db: Any, ticket_id: int) -> None:
    """工单变更后入队广播（线程安全，事务提交之后调用，避免广播未落库的数据）。

    取工单摘要字段；取不到（已删除等）则只发编号。尽力而为，异常吞掉仅记日志。
    """
    try:
        from sqlalchemy import select

        from app.models.ticket import Ticket
        from app.models.user import User

        t = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
        summary = {
            "id": ticket_id,
            "no": t.no if t else "",
            "title": (t.title or "")[:80] if t else "",
            "status": t.status if t else "",
            "priority": t.priority if t else "",
        }
        if t and t.assignee_id:
            assignee = db.scalar(select(User).where(User.id == t.assignee_id))
            if assignee:
                summary["assignee_name"] = assignee.name or assignee.username
        manager.enqueue(event, summary)
    except Exception:  # noqa: BLE001  广播失败不影响业务
        logger.exception("工单变更入队失败: %s ticket=%s", event, ticket_id)
