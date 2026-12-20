// 展示用格式化：各页面原先各写一份 fmtTime / 内联 toLocaleString / 优先级中文映射，统一到这里。

/** 后端时间 → 本地时间展示；空值返回 dash（默认 '-'） */
export function formatDateTime(value?: string | number | Date | null, dash = '-'): string {
  if (!value) return dash
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

/** 工单优先级 → 中文；键与后端 Ticket.priority 的取值一致 */
export const PRIORITY_LABELS: Record<string, string> = { low: '低', medium: '中', high: '高', urgent: '紧急' }

export function priorityLabel(p?: string | null): string {
  return (p && PRIORITY_LABELS[p]) || p || '-'
}
