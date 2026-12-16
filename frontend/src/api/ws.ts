/** WebSocket 实时推送客户端。

管理台（admin/engineer）连接 /api/ws，服务端广播工单变更事件。
断线后自动重连（退避）；鉴权失败（401）时不重连，交由页面回退轮询。
按事件类型派发回调，页面收到后刷新对应数据，替代 45s 轮询。
*/

import { getToken } from './http'

export type WsEventType =
  | 'ticket.created'
  | 'ticket.transitioned'
  | 'ticket.commented'
  | 'ticket.assigned'
  | 'ticket.merged'
  | 'ticket.escalated'

export type WsHandler = (data: any) => void

const handlers: Record<WsEventType, WsHandler[]> = {
  'ticket.created': [],
  'ticket.transitioned': [],
  'ticket.commented': [],
  'ticket.assigned': [],
  'ticket.merged': [],
  'ticket.escalated': [],
}

let socket: WebSocket | null = null
let connected = false
let reconnectTimer: number | null = null
let closedByUser = false

export function wsConnected(): boolean {
  return connected
}

export function onWsEvent(type: WsEventType, handler: WsHandler): void {
  handlers[type].push(handler)
}

export function offWsEvent(type: WsEventType, handler: WsHandler): void {
  const list = handlers[type]
  const i = list.indexOf(handler)
  if (i >= 0) list.splice(i, 1)
}

function buildUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const token = getToken()
  return `${proto}//${location.host}/api/ws${token ? `?token=${encodeURIComponent(token)}` : ''}`
}

function scheduleReconnect(): void {
  if (closedByUser || reconnectTimer) return
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null
    connect()
  }, 3000)
}

export function connect(): void {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) return
  closedByUser = false
  const token = getToken()
  if (!token) return
  try {
    socket = new WebSocket(buildUrl())
  } catch {
    scheduleReconnect()
    return
  }
  socket.onopen = () => {
    connected = true
  }
  socket.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data)
      const handlersFor = handlers[msg.type as WsEventType]
      if (handlersFor) handlersFor.forEach((h) => {
        try {
          h(msg.data)
        } catch (e) {
          console.error('[ws] handler error', msg.type, e)
        }
      })
    } catch (e) {
      console.error('[ws] bad message', e)
    }
  }
  socket.onclose = (ev) => {
    connected = false
    socket = null
    // 401 表示令牌失效：交由页面处理，不自动重连刷屏
    if (ev.code === 401 || ev.code === 1008) return
    scheduleReconnect()
  }
  socket.onerror = () => {
    // onclose 会跟随触发，重连逻辑收敛在那里
  }
}

export function disconnect(): void {
  closedByUser = true
  if (reconnectTimer) {
    window.clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (socket) {
    socket.onclose = null
    socket.close()
    socket = null
  }
  connected = false
}
