import { useState } from 'react'
import type { MouseEvent } from 'react'
import type { MiddlewareStatus, ServiceNode } from '@/api/generated/model'
import { formatDuration, formatNumber } from '@/lib/format'

/**
 * 服务拓扑（原型 system.html SVG 直译，几何按 ingest worker 节点微调）：
 * React SPA → core → model-gateway / doc-parsing / eval-runner / ingest（worker）
 * → 中间件总线 → PostgreSQL / Milvus / Neo4j / Redis。
 * 节点状态点与悬浮卡数据来自 /system/services 与 /system/middleware。
 */

type TopoHealth = 'ok' | 'warn' | 'err' | 'unknown'

const svcHealth = (h: ServiceNode['health'] | undefined): TopoHealth =>
  h === 'running' ? 'ok' : h === 'stale' ? 'warn' : h === 'stopped' ? 'err' : 'unknown'

const mwHealth = (s: MiddlewareStatus['status'] | undefined): TopoHealth =>
  s === 'up' ? 'ok' : s === 'degraded' ? 'warn' : s === 'down' ? 'err' : 'unknown'

const HEALTH_COLOR: Record<TopoHealth, string> = {
  ok: 'var(--ok)',
  warn: 'var(--warn)',
  err: 'var(--destructive)',
  unknown: 'var(--muted-fg)',
}

interface TopoNode {
  key: string
  label: string
  sub: string
  x: number
  y: number
  w: number
  h: number
  /** 服务名（/system/services.name） */
  svc?: string
  /** 中间件组件（/system/middleware.component） */
  mw?: string
}

// 右列服务节点（x=408，四行）
const SERVICE_NODES: TopoNode[] = [
  { key: 'gateway', label: 'model-gateway', sub: ':50051 · gRPC', x: 408, y: 24, w: 164, h: 46, svc: 'model-gateway' },
  { key: 'parsing', label: 'doc-parsing', sub: ':50052 · OCR/PDF', x: 408, y: 98, w: 164, h: 46, svc: 'doc-parsing' },
  { key: 'runner', label: 'eval-runner', sub: ':8082 · RAGAS', x: 408, y: 172, w: 164, h: 46, svc: 'eval-runner' },
  { key: 'ingest', label: 'ingest', sub: ':8081 · worker', x: 408, y: 246, w: 164, h: 46, svc: 'ingest' },
]

const CORE_NODE: TopoNode = { key: 'core', label: 'core 主服务', sub: ':8080 · REST', x: 176, y: 132, w: 152, h: 60, svc: 'core' }

const MW_NODES: TopoNode[] = [
  { key: 'postgres', label: 'PostgreSQL 16', sub: '元数据 · 配置', x: 182, y: 336, w: 140, h: 44, mw: 'postgresql' },
  { key: 'milvus', label: 'Milvus 2.4', sub: '向量 · ANN', x: 332, y: 336, w: 118, h: 44, mw: 'milvus' },
  { key: 'neo4j', label: 'Neo4j 5', sub: '图存储', x: 464, y: 336, w: 104, h: 44, mw: 'neo4j' },
  { key: 'redis', label: 'Redis 7', sub: '缓存 · 队列', x: 582, y: 336, w: 100, h: 44, mw: 'redis' },
]

const BADGE_CLS: Record<TopoHealth, string> = { ok: 'ok', warn: 'warn', err: 'err', unknown: 'neutral' }
const HEALTH_LABEL: Record<TopoHealth, string> = { ok: '健康', warn: '心跳过期', err: '已停止', unknown: '未知' }
const MW_STATUS_LABEL: Record<TopoHealth, string> = { ok: '正常', warn: '降级', err: '不可用', unknown: '未知' }

function Bar({ value, warn }: { value: number | null | undefined; warn?: boolean }) {
  if (value === null || value === undefined) return <span className="num">—</span>
  return (
    <span className="row" style={{ gap: 6 }}>
      <span className={`num${warn ? ' warn-c' : ''}`}>{formatNumber(value, 0)}%</span>
      <span className={`progress thin${warn ? ' warn' : ''}`} style={{ width: 54, display: 'inline-block' }}>
        <i style={{ width: `${Math.min(value, 100)}%` }} />
      </span>
    </span>
  )
}

function Kv({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="kv2">
      <span>{k}</span>
      <span>{children}</span>
    </div>
  )
}

interface HoverState {
  node: TopoNode
  left: number
  top: number
}

export function TopologyDiagram({
  services,
  middlewares,
}: {
  services: ServiceNode[]
  middlewares: MiddlewareStatus[]
}) {
  const [hover, setHover] = useState<HoverState | null>(null)

  const svcByName = new Map<string, ServiceNode>(services.map((s) => [s.name, s]))
  const mwByComponent = new Map<string, MiddlewareStatus>(middlewares.map((m) => [m.component as string, m]))

  const healthOf = (node: TopoNode): TopoHealth =>
    node.svc
      ? svcHealth(svcByName.get(node.svc)?.health)
      : mwHealth(mwByComponent.get(node.mw as string)?.status)

  const showHover = (node: TopoNode, e: MouseEvent<SVGGElement>) => {
    const wrap = e.currentTarget.closest('.topo-wrap')
    if (!wrap) return
    const rect = wrap.getBoundingClientRect()
    setHover({ node, left: e.clientX - rect.left + 16, top: e.clientY - rect.top + 18 })
  }
  const moveHover = (node: TopoNode, e: MouseEvent<SVGGElement>) => {
    const wrap = e.currentTarget.closest('.topo-wrap')
    if (!wrap) return
    const rect = wrap.getBoundingClientRect()
    setHover((prev) =>
      prev && prev.node.key === node.key
        ? { ...prev, left: e.clientX - rect.left + 16, top: e.clientY - rect.top + 18 }
        : prev,
    )
  }

  const dot = (node: TopoNode) => (
    <circle
      className="sdot"
      cx={node.x + node.w - 12}
      cy={node.y + 12}
      r={3.5}
      style={{ fill: HEALTH_COLOR[healthOf(node)] }}
    />
  )

  const renderNode = (node: TopoNode, hi?: boolean) => (
    <g
      key={node.key}
      data-svc={node.key}
      onMouseOver={(e) => showHover(node, e)}
      onMouseMove={(e) => moveHover(node, e)}
      onMouseLeave={() => setHover(null)}
    >
      <rect className={`tnode${hi ? ' hi' : ''}`} x={node.x} y={node.y} width={node.w} height={node.h} rx={8} />
      <text className="tname" x={node.x + node.w / 2} y={node.y + 18}>
        {node.label}
      </text>
      <text className="tsub" x={node.x + node.w / 2} y={node.y + 34}>
        {node.sub}
      </text>
      {dot(node)}
    </g>
  )

  const hoverNode = hover?.node
  const hoverSvc = hoverNode?.svc ? svcByName.get(hoverNode.svc) : undefined
  const hoverMw = hoverNode?.mw ? mwByComponent.get(hoverNode.mw) : undefined
  const hoverMetrics = (hoverMw?.metrics ?? {}) as Record<string, unknown>

  return (
    <div className="topo-wrap" style={{ position: 'relative' }}>
      <svg
        className="topo"
        viewBox="0 0 980 388"
        width="100%"
        role="img"
        aria-label="服务拓扑：React SPA 经 core 主服务调用 model-gateway（对接厂商 LLM API）、doc-parsing、eval-runner、ingest worker，底层经中间件总线依赖 PostgreSQL、Milvus、Neo4j、Redis"
      >
        <defs>
          <marker id="arr" viewBox="0 0 10 10" refX={8.5} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" style={{ fill: 'var(--muted-fg)' }} />
          </marker>
        </defs>

        {/* 连线 */}
        <path className="tlink" d="M118 160 H172" markerEnd="url(#arr)" />
        <path className="tlink" d="M328 150 H366 V47 H404" markerEnd="url(#arr)" />
        <path className="tlink" d="M328 160 H372 V121 H404" markerEnd="url(#arr)" />
        <path className="tlink" d="M328 170 H372 V195 H404" markerEnd="url(#arr)" />
        <path className="tlink" d="M328 180 H372 V269 H404" markerEnd="url(#arr)" />
        <path className="tlink" d="M572 47 H676" markerEnd="url(#arr)" />
        <path className="tlink" d="M252 192 V288 H632" />
        <path className="tlink" d="M252 288 V332" markerEnd="url(#arr)" />
        <path className="tlink" d="M391 288 V332" markerEnd="url(#arr)" />
        <path className="tlink" d="M516 288 V332" markerEnd="url(#arr)" />
        <path className="tlink" d="M632 288 V332" markerEnd="url(#arr)" />
        <text className="tsub" x={442} y={282}>
          中间件总线
        </text>

        {/* React SPA（外部客户端，非受管服务） */}
        <rect className="tnode" x={14} y={136} width={104} height={48} rx={8} />
        <text className="tname" x={66} y={155}>
          React SPA
        </text>
        <text className="tsub" x={66} y={172}>
          Web UI
        </text>

        {renderNode(CORE_NODE, true)}
        {SERVICE_NODES.map((node) => renderNode(node))}

        {/* 厂商 API（外部依赖） */}
        <rect className="tnode" x={680} y={24} width={156} height={46} rx={8} />
        <text className="tname" x={758} y={43}>
          厂商 LLM API
        </text>
        <text className="tsub" x={758} y={60}>
          openai · deepseek · qwen
        </text>

        {MW_NODES.map((node) => renderNode(node))}
      </svg>

      <div
        className={`hovercard${hover ? ' show' : ''}`}
        style={hover ? { left: hover.left, top: hover.top } : undefined}
        aria-hidden={!hover}
      >
        {hoverNode && (
          <>
            <div className="h-t">{hoverNode.label}</div>
            {hoverNode.svc ? (
              <>
                <Kv k="健康状态">
                  <span className={`badge ${BADGE_CLS[svcHealth(hoverSvc?.health)]}`}>
                    <span className="dot" />
                    {HEALTH_LABEL[svcHealth(hoverSvc?.health)]}
                  </span>
                </Kv>
                <Kv k="端点">
                  <span className="mono">{hoverSvc?.endpoint ?? hoverNode.sub}</span>
                </Kv>
                <Kv k="版本">
                  <span className="mono">{hoverSvc?.version ?? '未上报'}</span>
                </Kv>
                <Kv k="CPU">
                  <Bar value={hoverSvc?.cpu_percent ?? null} warn={(hoverSvc?.cpu_percent ?? 0) >= 80} />
                </Kv>
                <Kv k="内存">
                  <Bar value={hoverSvc?.memory_percent ?? null} warn={(hoverSvc?.memory_percent ?? 0) >= 80} />
                </Kv>
                <Kv k="运行时间">
                  <span className="num">{hoverSvc?.uptime_seconds != null ? formatDuration(hoverSvc.uptime_seconds) : '—'}</span>
                </Kv>
              </>
            ) : (
              <>
                <Kv k="健康状态">
                  <span className={`badge ${BADGE_CLS[mwHealth(hoverMw?.status)]}`}>
                    <span className="dot" />
                    {MW_STATUS_LABEL[mwHealth(hoverMw?.status)]}
                  </span>
                </Kv>
                <Kv k="探测延迟">
                  <span className="num">
                    {typeof hoverMetrics.latency_ms === 'number' ? `${formatNumber(hoverMetrics.latency_ms, 1)}ms` : '—'}
                  </span>
                </Kv>
                <Kv k="版本">
                  <span className="mono">{typeof hoverMetrics.version === 'string' ? hoverMetrics.version : '未上报'}</span>
                </Kv>
                <Kv k="CPU">
                  <Bar value={typeof hoverMetrics.cpu_percent === 'number' ? hoverMetrics.cpu_percent : null} />
                </Kv>
                <Kv k="内存">
                  <Bar value={typeof hoverMetrics.memory_percent === 'number' ? hoverMetrics.memory_percent : null} />
                </Kv>
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}
