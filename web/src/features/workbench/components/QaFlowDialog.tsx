/**
 * 问答流程弹窗：当前生效/指定预设的链路拓扑（配置态只读）。
 *
 * 数据来自 GET /qa/flow（步骤注册表 + flow_layout 布局引擎，与 SSE pipeline_plan
 * 同源）：nodes 携带蛇形网格坐标 / 模型与参数徽标 / 灰显原因，groups 为 S1~S6
 * 分组背景。本组件只做渲染：@xyflow/react（VueFlow 同构数据）+ 右侧详情面板
 * （点击节点查看模型 / 提示词全文 / 参数明细）。
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Workflow } from 'lucide-react'
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useGetQaFlow } from '@/api/generated/qa/qa'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'

/** 与 flow_layout.build_flow_data 的 node data 结构对齐 */
interface FlowNodeDetails {
  model?: string | null
  model_provider?: string | null
  prompt_name?: string | null
  prompt_content?: { system_prompt?: string | null; user_prompt_template?: string | null } | null
  params?: Record<string, unknown> | null
}

interface FlowNodeData extends Record<string, unknown> {
  kind: string
  label: string
  subtitle?: string | null
  status?: 'active' | 'disabled'
  disabled_reason?: string | null
  details?: FlowNodeDetails | null
}

interface FlowGroupData extends Record<string, unknown> {
  label: string
  fill?: string
  stroke?: string
  color?: string
}

/** 节点 kind → 主题色（分组配色同源的轻量版；与后端 kind 闭集对齐） */
const KIND_COLORS: Record<string, string> = {
  start: '#5f7f9f',
  config: '#64748b',
  intent: '#8068a8',
  early: '#b47a3c',
  preload: '#0e7490',
  rewrite: '#b47a3c',
  graph: '#7c5cc4',
  vector: '#398a82',
  bm25: '#3d7a9c',
  merge: '#4f8a5b',
  rerank: '#c2673e',
  topk: '#8a6d3b',
  inject: '#0e7490',
  websearch: '#a8534f',
  generate: '#c2673e',
  summary: '#8b5cf6',
  memextract: '#8b5cf6',
  end: '#5f7f9f',
}

const NODE_W = 256
const NODE_H = 92

/** 每节点四边各渲染一对 source/target Handle（id 与后端 HANDLE_DEFS 对齐） */
const HANDLES: Array<{ id: string; type: 'source' | 'target'; position: Position }> = [
  { id: 's-right', type: 'source', position: Position.Right },
  { id: 's-left', type: 'source', position: Position.Left },
  { id: 's-top', type: 'source', position: Position.Top },
  { id: 's-bottom', type: 'source', position: Position.Bottom },
  { id: 't-left', type: 'target', position: Position.Left },
  { id: 't-right', type: 'target', position: Position.Right },
  { id: 't-top', type: 'target', position: Position.Top },
  { id: 't-bottom', type: 'target', position: Position.Bottom },
]

function RagFlowNode({ data }: NodeProps<Node<FlowNodeData>>) {
  const disabled = data.status === 'disabled'
  const color = KIND_COLORS[data.kind] ?? 'var(--primary)'
  return (
    <div
      className={
        'flex h-full w-full flex-col justify-center gap-0.5 rounded-lg border px-3 text-left transition-shadow' +
        (disabled ? ' opacity-55 border-dashed' : ' shadow-sm')
      }
      style={{
        borderColor: disabled ? 'var(--border)' : `color-mix(in oklab, ${color} 45%, var(--border))`,
        background: disabled
          ? 'var(--muted)'
          : `color-mix(in oklab, ${color} 8%, var(--card))`,
      }}
    >
      <div className="flex items-center gap-1.5 truncate" style={{ color: disabled ? 'var(--muted-fg)' : color }}>
        <span className="inline-block h-2 w-2 flex-none rounded-full" style={{ background: color }} />
        <span className="truncate text-[13px] font-semibold">{data.label}</span>
      </div>
      {data.subtitle ? (
        <div className="truncate text-[10.5px] leading-tight text-muted-foreground" title={data.subtitle}>
          {data.subtitle}
        </div>
      ) : null}
      {disabled && data.disabled_reason ? (
        <div className="truncate text-[10px] leading-tight text-amber-700 dark:text-amber-400">
          {data.disabled_reason}
        </div>
      ) : null}
      {HANDLES.map((h) => (
        <Handle
          key={h.id}
          id={h.id}
          type={h.type}
          position={h.position}
          className="!h-1.5 !w-1.5 !border-0 !bg-transparent"
          isConnectable={false}
        />
      ))}
    </div>
  )
}

function QaFlowGroupNode({ data }: NodeProps<Node<FlowGroupData>>) {
  return (
    <div
      className="h-full w-full rounded-xl border"
      style={{
        borderColor: data.stroke ?? 'var(--border)',
        background: data.fill ?? 'var(--muted)',
      }}
    >
      <div
        className="px-3 pt-1.5 text-[11px] font-semibold tracking-wide"
        style={{ color: data.color ?? 'var(--muted-fg)' }}
      >
        {data.label}
      </div>
    </div>
  )
}

const NODE_TYPES = { ragNode: RagFlowNode, qaGroup: QaFlowGroupNode }

/** 流程画布：节点数据异步到达后手动 fitView（fitView prop 只在 init 时生效）。 */
function FlowCanvas({ rfNodes, rfEdges, onNodeClick, onPaneClick }: {
  rfNodes: Node[]
  rfEdges: Edge[]
  onNodeClick: (id: string) => void
  onPaneClick: () => void
}) {
  const reactFlow = useReactFlow()
  const fittedFor = useRef<string | null>(null)
  useEffect(() => {
    if (!rfNodes.length) return
    const graphKey = rfNodes.length > 0 ? `n${rfNodes.length}` : null
    if (graphKey === null || fittedFor.current === graphKey) return
    fittedFor.current = graphKey
    // 等一帧让节点完成测量后再适配视口
    const raf = requestAnimationFrame(() => {
      void reactFlow.fitView({ padding: 0.12, maxZoom: 1, duration: 200 })
    })
    return () => cancelAnimationFrame(raf)
  }, [rfNodes, reactFlow])

  return (
    <ReactFlow
      nodes={rfNodes}
      edges={rfEdges}
      nodeTypes={NODE_TYPES}
      onNodeClick={(_, node) => {
        if (node.type === 'ragNode') onNodeClick(node.id)
      }}
      onPaneClick={onPaneClick}
      fitView
      fitViewOptions={{ padding: 0.12, maxZoom: 1 }}
      minZoom={0.2}
      nodesConnectable={false}
      nodesDraggable={false}
      elementsSelectable
      proOptions={{ hideAttribution: true }}
    >
      <Background variant={BackgroundVariant.Dots} gap={18} size={1} />
      <Controls showInteractive={false} position="bottom-right" />
      <MiniMap
        pannable
        zoomable
        position="bottom-left"
        style={{ width: 168, height: 108 }}
        className="!bg-card"
      />
    </ReactFlow>
  )
}

function ParamsList({ params }: { params: Record<string, unknown> }) {
  const entries = Object.entries(params).filter(([, v]) => v !== null && v !== undefined)
  if (!entries.length) return null
  return (
    <div className="grid grid-cols-[minmax(90px,auto)_1fr] gap-x-3 gap-y-1 text-[12px]">
      {entries.map(([k, v]) => (
        <div key={k} className="contents">
          <span className="text-muted-foreground">{k}</span>
          <span className="break-all font-mono text-[11.5px]">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>
        </div>
      ))}
    </div>
  )
}

function PromptBlock({ title, body }: { title: string; body?: string | null }) {
  if (!body) return null
  return (
    <div className="min-w-0">
      <div className="mb-1 text-[11px] font-medium text-muted-foreground">{title}</div>
      <pre className="max-h-44 overflow-auto whitespace-pre-wrap rounded-md border bg-muted/40 p-2 font-mono text-[11px] leading-relaxed">
        {body}
      </pre>
    </div>
  )
}

function DetailPanel({ details, label, status, disabledReason }: {
  details: FlowNodeDetails | null | undefined
  label: string
  status?: string
  disabledReason?: string | null
}) {
  return (
    <div className="flex min-h-0 flex-col gap-3 overflow-y-auto p-3.5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[13.5px] font-semibold">{label}</h3>
        {status === 'disabled' ? (
          <span className="badge" style={{ color: 'var(--muted-fg)' }}>未启用</span>
        ) : (
          <span className="badge" style={{ color: 'var(--ok, #2e7d32)' }}>启用</span>
        )}
      </div>
      {disabledReason ? (
        <div className="rounded-md border border-dashed px-2.5 py-1.5 text-[12px] text-muted-foreground">
          {disabledReason}
        </div>
      ) : null}
      {details?.model ? (
        <div className="text-[12.5px]">
          <span className="text-muted-foreground">模型：</span>
          <b>{details.model}</b>
          {details.model_provider ? (
            <span className="ml-1.5 text-[11px] text-muted-foreground">{details.model_provider}</span>
          ) : null}
        </div>
      ) : null}
      {details?.prompt_name ? (
        <div className="text-[12.5px]">
          <span className="text-muted-foreground">提示词模板：</span>
          <b>{details.prompt_name}</b>
        </div>
      ) : null}
      {details?.prompt_content ? (
        <div className="flex flex-col gap-2">
          <PromptBlock title="System Prompt" body={details.prompt_content.system_prompt} />
          <PromptBlock title="User Prompt 模板" body={details.prompt_content.user_prompt_template} />
        </div>
      ) : null}
      {details?.params && Object.keys(details.params).length ? (
        <div className="min-w-0">
          <div className="mb-1 text-[11px] font-medium text-muted-foreground">参数</div>
          <ParamsList params={details.params} />
        </div>
      ) : null}
      {!details?.model && !details?.prompt_name && !hasAnyParam(details) ? (
        <p className="text-[12px] leading-relaxed text-muted-foreground">
          该节点无独立模型 / 提示词 / 参数配置。
        </p>
      ) : null}
    </div>
  )
}

function hasAnyParam(details: FlowNodeDetails | null | undefined): boolean {
  return Boolean(details?.params && Object.keys(details.params).length > 0)
}

export interface QaFlowDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 定点预览预设；缺省 = 当前生效预设（无则回退全局编排默认） */
  presetId?: number | null
}

/** 「问答流程」全屏弹窗（问答预设页入口）。 */
export function QaFlowDialog({ open, onOpenChange, presetId }: QaFlowDialogProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const params = useMemo(() => (presetId != null ? { preset_id: presetId } : undefined), [presetId])
  const flowQuery = useGetQaFlow(params, { query: { enabled: open } })
  const flow = flowQuery.data?.data

  const { rfNodes, rfEdges } = useMemo(() => {
    if (!flow) return { rfNodes: [] as Node[], rfEdges: [] as Edge[] }
    const groupNodes: Node[] = (flow.groups ?? []).map((g) => {
      const size = (g as { size?: { width?: number; height?: number } }).size ?? {}
      const pos = (g as { position?: { x?: number; y?: number } }).position ?? { x: 0, y: 0 }
      const style = (g as { style?: Record<string, string> }).style ?? {}
      return {
        id: `group-${(g as { id?: string }).id ?? g}`,
        type: 'qaGroup',
        position: { x: pos.x ?? 0, y: pos.y ?? 0 },
        data: { label: (g as { label?: string }).label ?? '', fill: style.fill, stroke: style.stroke, color: style.color },
        style: { width: size.width ?? 300, height: size.height ?? 160 },
        selectable: false,
        draggable: false,
        zIndex: 0,
      }
    })
    const bizNodes: Node[] = (flow.nodes ?? []).map((raw) => {
      const n = raw as {
        id: string
        position?: { x?: number; y?: number }
        data?: FlowNodeData
      }
      return {
        id: n.id,
        type: 'ragNode',
        position: { x: n.position?.x ?? 0, y: n.position?.y ?? 0 },
        data: n.data ?? { kind: 'config', label: n.id },
        style: { width: NODE_W, height: NODE_H },
        zIndex: 2,
      }
    })
    const edges: Edge[] = (flow.edges ?? []).map((raw) => {
      const e = raw as {
        id: string
        source: string
        target: string
        sourceHandle?: string | null
        targetHandle?: string | null
        label?: string | null
        style?: Record<string, string>
      }
      const dashed = Boolean(e.style?.strokeDasharray)
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        sourceHandle: e.sourceHandle ?? undefined,
        targetHandle: e.targetHandle ?? undefined,
        type: 'smoothstep',
        label: e.label ?? undefined,
        labelShowBg: true,
        labelBgPadding: [4, 2] as [number, number],
        labelBgBorderRadius: 4,
        labelStyle: { fontSize: 10, fill: 'var(--muted-fg)' },
        labelBgStyle: { fill: 'var(--card)', fillOpacity: 0.92 },
        style: {
          stroke: 'var(--primary)',
          strokeWidth: 1.6,
          ...(dashed ? { strokeDasharray: '6 4' } : {}),
        },
        markerEnd: { type: MarkerType.ArrowClosed, width: 11, height: 11, color: 'var(--primary)' },
        zIndex: 1,
      }
    })
    return { rfNodes: [...groupNodes, ...bizNodes], rfEdges: edges }
  }, [flow])

  const selectedNode = useMemo(() => {
    if (!selectedId || !flow) return null
    return (flow.nodes ?? []).find((n) => (n as { id?: string }).id === selectedId) ?? null
  }, [selectedId, flow])

  const selectedData = ((selectedNode as { data?: FlowNodeData } | null)?.data ?? null) as
    | (FlowNodeData & { details?: FlowNodeDetails | null })
    | null

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) setSelectedId(null); onOpenChange(v) }}>
      <DialogContent
        showCloseButton
        aria-label="问答流程"
        className="flex h-[92vh] w-[96vw] max-w-none sm:max-w-none translate-x-[-50%] translate-y-[-50%] flex-col gap-0 overflow-hidden rounded-xl border border-border bg-card p-0 text-card-foreground shadow-pop"
      >
        <DialogHeader className="flex flex-row items-center justify-between gap-3 border-b py-2.5 pl-4 pr-12">
          <div className="flex min-w-0 items-center gap-2.5">
            <Workflow className="ic" style={{ color: 'var(--primary)' }} />
            <DialogTitle className="text-[15px]">问答流程</DialogTitle>
            {flow?.preset ? (
              <span className="badge mg-chip" title={flow.preset.description ?? ''}>
                问答生效：{flow.preset.name}
                {presetId != null && !flow.preset.is_current ? '（定点预览）' : ''}
              </span>
            ) : (
              <span className="badge mg-chip">全局编排默认（未启用预设）</span>
            )}
            {flow?.mode ? (
              <span className="badge mg-chip" title={flow.mode.shrink_reasons?.join('；')}>
                模式 {flow.mode.requested_mode}
                {flow.mode.effective_mode !== flow.mode.requested_mode ? ` → ${flow.mode.effective_mode}` : ''}
              </span>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="btn"
              title="重新拉取当前配置的流程"
              disabled={flowQuery.isFetching}
              onClick={() => void flowQuery.refetch()}
            >
              {flowQuery.isFetching ? '刷新中…' : '刷新'}
            </button>
          </div>
        </DialogHeader>

        <div className="flex min-h-0 flex-1">
          <div className="relative min-w-0 flex-1">
            {flowQuery.isLoading ? (
              <div className="flex h-full items-center justify-center text-[13px] text-muted-foreground">
                加载问答流程中…
              </div>
            ) : flowQuery.isError ? (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-[13px] text-muted-foreground">
                <span>问答流程加载失败（{(flowQuery.error as Error | undefined)?.message ?? '未知错误'}）</span>
                <button type="button" className="btn" onClick={() => void flowQuery.refetch()}>重试</button>
              </div>
            ) : (
              <ReactFlowProvider>
                <FlowCanvas
                  rfNodes={rfNodes}
                  rfEdges={rfEdges}
                  onNodeClick={(id) => setSelectedId(id)}
                  onPaneClick={() => setSelectedId(null)}
                />
              </ReactFlowProvider>
            )}
            <div className="pointer-events-none absolute left-3 top-2.5 flex gap-3 whitespace-nowrap text-[11px] text-muted-foreground">
              <span>实线 = 主链必经</span>
              <span>虚线 = 可选旁路</span>
              <span>灰显 = 未启用（原因见节点）</span>
            </div>
          </div>

          <aside className="flex w-[320px] flex-none flex-col overflow-hidden border-l bg-muted/20">
            {selectedData ? (
              <DetailPanel
                label={selectedData.label}
                status={selectedData.status}
                disabledReason={selectedData.disabled_reason}
                details={selectedData.details ?? null}
              />
            ) : (
              <div className="flex min-h-0 flex-col gap-3 overflow-y-auto p-3.5 text-[12.5px]">
                <h3 className="text-[13.5px] font-semibold">链路总览</h3>
                {flow?.mode ? (
                  <div className="flex flex-col gap-1.5">
                    <div>
                      <span className="text-muted-foreground">检索模式：</span>
                      {flow.mode.requested_mode}
                      {flow.mode.effective_mode !== flow.mode.requested_mode ? ` → 生效 ${flow.mode.effective_mode}` : ''}
                    </div>
                    <div>
                      <span className="text-muted-foreground">生效路径：</span>
                      <span className="font-mono text-[11.5px]">{flow.mode.mode_paths?.join(' / ')}</span>
                    </div>
                    {flow.mode.shrink_reasons?.length ? (
                      <div className="rounded-md border border-dashed px-2.5 py-1.5 text-[11.5px] text-amber-700 dark:text-amber-400">
                        {flow.mode.shrink_reasons.join('；')}
                      </div>
                    ) : null}
                    {flow.mode.note ? (
                      <div className="text-[11px] text-muted-foreground">{flow.mode.note}</div>
                    ) : null}
                  </div>
                ) : null}
                {flow?.plan?.length ? (
                  <div className="min-w-0">
                    <div className="mb-1 text-[11px] font-medium text-muted-foreground">
                      实际执行计划（{flow.plan.length} 步）
                    </div>
                    <ol className="flex flex-col gap-1">
                      {flow.plan.map((s, i) => (
                        <li key={(s as { id?: string }).id ?? i} className="flex items-center gap-2">
                          <span className="font-mono text-[10px] text-muted-foreground">{String(i + 1).padStart(2, '0')}</span>
                          <span>{(s as { label?: string }).label}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                ) : null}
                <p className="mt-auto text-[11px] leading-relaxed text-muted-foreground">
                  点击节点查看该环节的模型、提示词与参数明细。流程为配置态快照：改动配置后刷新即更新；执行时图路径可用性按知识库产物复核。
                </p>
              </div>
            )}
          </aside>
        </div>
      </DialogContent>
    </Dialog>
  )
}
