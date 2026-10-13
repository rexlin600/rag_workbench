// R2-D: 下拉轮子已迁移 shadcn 标准件
import { useState } from 'react'
import { keepPreviousData } from '@tanstack/react-query'
import { AlertTriangle, ChevronDown, ChevronLeft, ChevronRight, Clock, Filter, Info, XCircle } from 'lucide-react'
import {
  useListSystemEvents,
} from '@/api/generated/system/system'
import type { ListSystemEventsParams, SystemEvent } from '@/api/generated/model'
import { formatDate } from '@/lib/format'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

/** 事件级别 → 时间线点/文案配色（原型 system.html 口径）。 */
const LEVEL_COLOR: Record<SystemEvent['level'], string> = {
  info: 'var(--info)',
  warn: 'var(--warn)',
  error: 'var(--destructive)',
}

type LevelFilter = ListSystemEventsParams['level'] | undefined

const LEVEL_LABELS: { value: LevelFilter; label: string; icon?: typeof Info }[] = [
  { value: undefined, label: '全部级别' },
  { value: 'info', label: '信息', icon: Info },
  { value: 'warn', label: '警告', icon: AlertTriangle },
  { value: 'error', label: '错误', icon: XCircle },
]

const PAGE_SIZE = 20

function clockTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('zh-CN', { hour12: false })
}

function EventRow({ event }: { event: SystemEvent }) {
  return (
    <div className="tl-row">
      <span className="num tl-t" title={formatDate(event.created_at)}>
        {clockTime(event.created_at)}
      </span>
      <span className="tl-dot" style={{ background: LEVEL_COLOR[event.level] ?? 'var(--info)' }} />
      <span className={`tl-msg${event.level === 'error' ? ' err-c' : ''}`}>{event.message}</span>
      <span className="mono tl-svc">{event.source}</span>
    </div>
  )
}

/** 事件流（10s 轮询，出错退避至 30s；级别过滤 + 分页）。 */
export function EventLog() {
  const [level, setLevel] = useState<LevelFilter>(undefined)
  const [page, setPage] = useState(1)

  const query = useListSystemEvents(
    { page, size: PAGE_SIZE, level, sort: '-created_at' },
    {
      query: {
        placeholderData: keepPreviousData,
        // 轮询退避：请求出错时把 10s 间隔放宽到 30s
        refetchInterval: (q) => (q.state.error ? 30_000 : 10_000),
      },
    },
  )
  const resp = query.data?.data
  // 分页信封 allOf 收窄后 items 交叠为 unknown[]，此处按 SystemEvent[] 断言（契约实例类型）
  const items = (resp?.items ?? []) as SystemEvent[]
  const total = resp?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const latestDate = items[0]?.created_at ? formatDate(items[0].created_at).split(' ')[0] : null

  const pickLevel = (next: LevelFilter) => {
    setLevel(next)
    setPage(1)
    setMenuOpen(false)
  }

  return (
    <div className="card">
      <div className="card-h">
        <Clock className="ic muted" aria-hidden />
        <h3>近期事件</h3>
        {latestDate && (
          <span className="muted" style={{ fontSize: 11.5 }}>
            {latestDate}
          </span>
        )}
        <span className="spacer" />
        {/* R2-D: 下拉轮子换 shadcn DropdownMenu */}
        <DropdownMenu>
          <DropdownMenuTrigger className="btn ghost sm inline-flex">
            <Filter className="ic ic-sm" aria-hidden />
            {LEVEL_LABELS.find((l) => l.value === level)?.label ?? '全部级别'}
            <ChevronDown className="ic ic-sm" aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="menu min-w-[9rem]">
            {LEVEL_LABELS.map(({ value, label, icon: Icon }) => (
              <DropdownMenuItem className="item cursor-pointer" key={label} onSelect={() => pickLevel(value)}>
                {Icon ? <Icon className="ic ic-sm" aria-hidden /> : <span style={{ width: 14 }} />}
                {label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <div className="card-b">
        {query.isLoading ? (
          <div>
            {Array.from({ length: 4 }, (_, i) => (
              <div className="skeleton" key={i} style={{ height: 28, marginBottom: 8 }} />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="empty">
            <div className="e-ic">
              <Clock className="ic" aria-hidden />
            </div>
            <div className="e-t">暂无事件</div>
            <p>当前过滤条件下没有系统事件；事件由任务状态 / 目录同步 / 迁移步骤产生。</p>
          </div>
        ) : (
          <>
            {items.map((event) => (
              <EventRow key={event.id} event={event} />
            ))}
            <div className="pager">
              <span className="info">
                第 {page} / {pages} 页 · 共 {total} 条
              </span>
              <button disabled={page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))} aria-label="上一页">
                <ChevronLeft className="ic ic-sm" aria-hidden />
              </button>
              <button className="on">{page}</button>
              <button disabled={page >= pages} onClick={() => setPage((p) => Math.min(pages, p + 1))} aria-label="下一页">
                <ChevronRight className="ic ic-sm" aria-hidden />
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
