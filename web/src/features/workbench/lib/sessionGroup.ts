import type { Session } from '@/api/generated/model'

export type SessionGroupKey = 'pinned' | 'today' | 'yesterday' | 'earlier'

export interface SessionGroup {
  key: SessionGroupKey
  label: string
  items: Session[]
}

const GROUP_LABELS: Record<SessionGroupKey, string> = {
  pinned: '已置顶',
  today: '今天',
  yesterday: '昨天',
  earlier: '更早',
}

function startOfDay(date: Date): number {
  const d = new Date(date)
  d.setHours(0, 0, 0, 0)
  return d.getTime()
}

/** 左栏分组：已置顶 / 今天 / 昨天 / 更早（组内按活跃时间倒序）。 */
export function groupSessions(sessions: Session[]): SessionGroup[] {
  const sorted = [...sessions].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at) || b.id - a.id)
  const today0 = startOfDay(new Date())
  const yesterday0 = today0 - 86_400_000
  const groups: Record<SessionGroupKey, Session[]> = { pinned: [], today: [], yesterday: [], earlier: [] }
  for (const s of sorted) {
    if (s.pinned) {
      groups.pinned.push(s)
      continue
    }
    const day = startOfDay(new Date(s.updated_at))
    if (day >= today0) groups.today.push(s)
    else if (day >= yesterday0) groups.yesterday.push(s)
    else groups.earlier.push(s)
  }
  return (Object.keys(groups) as SessionGroupKey[])
    .filter((k) => groups[k].length > 0)
    .map((k) => ({ key: k, label: GROUP_LABELS[k], items: groups[k] }))
}

/** 会话行时间戳：今天 HH:mm · 今年 MM-DD · 跨年 YYYY-MM-DD（本地时区）。 */
export function formatSessionStamp(input: string): string {
  const d = new Date(input)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  const now = new Date()
  if (startOfDay(d) === startOfDay(now)) return `${pad(d.getHours())}:${pad(d.getMinutes())}`
  if (d.getFullYear() === now.getFullYear()) return `${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 消息时间 HH:mm。 */
export function formatClock(input: string): string {
  const d = new Date(input)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}
