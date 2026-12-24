// 展示用格式化：各页面原先各写一份 fmtTime / 内联 toLocaleString / 优先级中文映射，统一到这里。

/** 后端时间 → 本地时间展示；空值返回 dash（默认 '-'） */
export function formatDateTime(value?: string | number | Date | null, dash = '-'): string {
  if (!value) return dash
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

/** 本地日期 YYYY-MM-DD。不要用 toISOString：那是 UTC，北京时间 08:00 前会得到前一天 */
export function localDate(d: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 后端 UTC 时间字符串 → 本地日期 YYYY-MM-DD；空值返回 dash */
export function formatDate(value?: string | number | Date | null, dash = '-'): string {
  if (!value) return dash
  return localDate(new Date(value))
}

/** 工单优先级 → 中文；键与后端 Ticket.priority 的取值一致。
 *  五档由高到低排列（P0 阻断 → P4 低）：界面用 v-for 遍历它渲染选项，顺序即展示顺序。 */
export const PRIORITY_LABELS: Record<string, string> = {
  critical: '阻断',
  urgent: '紧急',
  high: '高',
  medium: '中',
  low: '低',
}

/** 优先级 → P 级编号（P0 最高），与后端 PRIORITY_CODES 口径一致 */
export const PRIORITY_CODES: Record<string, string> = {
  critical: 'P0',
  urgent: 'P1',
  high: 'P2',
  medium: 'P3',
  low: 'P4',
}

export function priorityLabel(p?: string | null): string {
  return (p && PRIORITY_LABELS[p]) || p || '-'
}

/** 「P2 高」这样的组合标签，用于报表与分层考核 */
export function priorityFullLabel(p?: string | null): string {
  if (!p) return '-'
  const label = PRIORITY_LABELS[p]
  const code = PRIORITY_CODES[p]
  return label && code ? `${code} ${label}` : priorityLabel(p)
}
