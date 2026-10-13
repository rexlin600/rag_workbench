import { Database, HardDrive } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { MiddlewareStatus } from '@/api/generated/model'
import { formatNumber } from '@/lib/format'

/** 中间件展示元数据（图标 + 名称）；未收录组件（MinIO 等实现侧扩展）走兜底。 */
const MW_META: Record<string, { name: string; icon: LucideIcon }> = {
  postgresql: { name: 'PostgreSQL', icon: Database },
  milvus: { name: 'Milvus', icon: Database },
  neo4j: { name: 'Neo4j', icon: Database },
  redis: { name: 'Redis', icon: HardDrive },
  minio: { name: 'MinIO', icon: HardDrive },
}

/** 常见探测指标键的中文标签；其余键原样展示（mono）。 */
const METRIC_LABELS: Record<string, string> = {
  connections: '连接',
  connections_total: '连接',
  slow_queries: '慢查询（5min）',
  collections: '集合',
  vectors: '向量',
  entities: '实体',
  relations: '关系',
  hit_rate: '缓存命中',
  keys: '键数量',
}

const STATUS_BADGE: Record<MiddlewareStatus['status'], { cls: string; text: string }> = {
  up: { cls: 'ok', text: '正常' },
  degraded: { cls: 'warn', text: '降级' },
  down: { cls: 'err', text: '不可用' },
}

function metricText(value: unknown): string {
  if (typeof value === 'number') return formatNumber(value, 2)
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'string') return value
  return '—'
}

/** 中间件迷你卡（原型 system.html .mw 直译）：状态点 + 延迟 + 版本 + 资源进度。 */
export function ServiceCard({ item }: { item: MiddlewareStatus }) {
  const meta = MW_META[item.component] ?? { name: item.component, icon: Database }
  const metrics = item.metrics ?? {}
  const version = typeof metrics.version === 'string' ? metrics.version : null
  const latency =
    typeof metrics.latency_ms === 'number' ? `${formatNumber(metrics.latency_ms, 1)}ms` : null
  const badge = STATUS_BADGE[item.status] ?? STATUS_BADGE.up
  const Icon = meta.icon

  // 资源进度：首个 0-100 的占比类指标（内存占用 / 连接池占用 / 配额…）
  const pctEntry = Object.entries(metrics).find(
    ([key, v]) =>
      key !== 'version' &&
      key !== 'latency_ms' &&
      typeof v === 'number' &&
      v >= 0 &&
      v <= 100 &&
      /percent|usage|occupancy|quota|ratio|utilization|mem|cpu|pool/i.test(key),
  )
  const pctWarn = item.status !== 'up' || (pctEntry && (pctEntry[1] as number) >= 70)
  // 除 延迟/版本/占比 之外的指标行（最多 2 行，保持迷你卡密度）
  const extra = Object.entries(metrics)
    .filter(
      ([key, v]) =>
        key !== 'version' &&
        key !== 'latency_ms' &&
        key !== pctEntry?.[0] &&
        (typeof v === 'number' || typeof v === 'boolean' || typeof v === 'string'),
    )
    .slice(0, 2)

  return (
    <div className="mw">
      <div className="spread" style={{ marginBottom: 6 }}>
        <h4>
          <Icon className="ic ic-sm muted" aria-hidden />
          {meta.name}
          {version ? ` ${version.replace(/^v/, '')}` : ''}
        </h4>
        <span className={`badge ${badge.cls}`}>
          <span className="dot" />
          {badge.text}
        </span>
      </div>
      {latency !== null && (
        <div className="kv">
          <span className="k">探测延迟</span>
          <span className="num">{latency}</span>
        </div>
      )}
      {extra.map(([key, value]) => (
        <div className="kv" key={key}>
          <span className="k">{METRIC_LABELS[key] ?? <span className="mono">{key}</span>}</span>
          <span className="num">{metricText(value)}</span>
        </div>
      ))}
      {pctEntry && (
        <div className="res">
          <div className="spread">
            <span>{METRIC_LABELS[pctEntry[0]] ?? pctEntry[0]}</span>
            <span className={`num${pctWarn ? ' warn-c' : ''}`}>{formatNumber(pctEntry[1] as number, 0)}%</span>
          </div>
          <div className={`progress thin${pctWarn ? ' warn' : ''}`}>
            <i style={{ width: `${Math.min(pctEntry[1] as number, 100)}%` }} />
          </div>
        </div>
      )}
    </div>
  )
}
