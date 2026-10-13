/**
 * 日期时间格式化统一出口。
 *
 * 收敛各页面就地重写的 formatTime / formatDate / formatRelativeTime
 * （此前 11 份 formatTime 存在 4 种互不一致的逻辑）。显示口径统一为：
 * 完整 `yyyy-MM-dd HH:mm:ss`、紧凑 `MM-DD HH:mm`、日期 `yyyy-MM-dd`。
 *
 * 后端存 UTC 但序列化通常不带 Z 后缀，parseBackendTime 强制按 UTC 解析。
 */

/** 解析后端时间字符串：无时区后缀（Z / ±hh:mm）的 ISO 串按 UTC 处理。 */
export function parseBackendTime(value: string): Date {
  if (!value) return new Date(0)
  const s = value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`
  return new Date(s)
}

function toDate(value: string | number): Date {
  return typeof value === 'number' ? new Date(value) : parseBackendTime(value)
}

function pad(n: number): string {
  return n.toString().padStart(2, '0')
}

/** `yyyy-MM-dd HH:mm:ss`；空值或无法解析返回 fallback（默认空串）。 */
export function formatDateTime(value?: string | number | null, fallback = ''): string {
  if (value === null || value === undefined || value === '') return fallback
  const d = toDate(value)
  if (isNaN(d.getTime())) return fallback
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** `MM-DD HH:mm`（列表里的紧凑时间）；空值或无法解析返回 fallback。 */
export function formatShortDateTime(value?: string | number | null, fallback = ''): string {
  if (value === null || value === undefined || value === '') return fallback
  const d = toDate(value)
  if (isNaN(d.getTime())) return fallback
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** `yyyy-MM-dd`；空值或无法解析返回 fallback。 */
export function formatDate(value?: string | number | null, fallback = ''): string {
  if (value === null || value === undefined || value === '') return fallback
  const d = toDate(value)
  if (isNaN(d.getTime())) return fallback
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 相对时间：刚刚 / N 分钟前 / N 小时前 / N 天前，≥7 天回落 `yyyy-MM-dd`。 */
export function formatRelativeTime(value?: string | number | null, fallback = '—'): string {
  if (value === null || value === undefined || value === '') return fallback
  const diff = Date.now() - toDate(value).getTime()
  const mins = Math.floor(diff / 60000)
  if (mins < 1) return '刚刚'
  if (mins < 60) return `${mins} 分钟前`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} 小时前`
  const days = Math.floor(hrs / 24)
  if (days < 7) return `${days} 天前`
  return formatDate(value, fallback)
}
