import { useEffect, useRef } from 'react'
import { Network } from 'lucide-react'
import type { Citation } from '@/api/generated/model'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { citeNo } from '../lib/markdown'

export interface CitationPanelProps {
  citations: Citation[]
  activeNo: number | null
  onSelect: (no: number) => void
}

interface CitationDialogProps extends CitationPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** 点击回答引用后展示的证据抽屉（全站详情统一右滑）；不占用问答页面的常驻布局。 */
export function CitationDialog({ open, onOpenChange, ...panelProps }: CitationDialogProps) {
  if (!open) return null
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        showCloseButton
        aria-label="回答引用"
        className="flex w-[min(680px,94vw)] flex-col gap-0 overflow-hidden border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(680px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <SheetTitle className="text-[15px]">回答引用</SheetTitle>
        </SheetHeader>
        <div className="flex-1 min-h-0 overflow-y-auto">
          <CitationPanel {...panelProps} embedded />
        </div>
      </SheetContent>
    </Sheet>
  )
}

/**
 * 右栏：引用面板（当前回答的引用列表；与正文 [doc:N] 角标双向联动高亮）。
 * 底部 GraphThumbnail —— 仅当本次回答含图谱证据时展示（命中子图缩略入口，详图在图谱探索页）；
 * 纯向量/混合检索（知识库未启用图谱）不渲染，避免无意义的图谱关联入口。
 */
export function CitationPanel(props: CitationPanelProps & { embedded?: boolean }) {
  const listRef = useRef<HTMLDivElement>(null)
  const activeRef = useRef<HTMLDivElement>(null)

  // 图谱证据口径与后端 D6 对齐：stage=graph（图检索出身）或 chunk_id=null（图证据无对应切块）
  const hasGraphEvidence = props.citations.some((c) => c.stage === 'graph' || c.chunk_id == null)

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: 'nearest' })
  }, [props.activeNo])

  const content = (
    <>
      <div
        className="row"
        style={{ padding: '2px 2px 10px', borderBottom: '1px solid var(--border)', marginBottom: 10, flex: 'none' }}
      >
        <span style={{ fontSize: 13, fontWeight: 600 }}>引用</span>
        <span className="cnt num muted" style={{ fontSize: 11 }}>
          {props.citations.length}
        </span>
        <span className="flex1" />
        <span className="muted" style={{ fontSize: 10.5 }}>
          选择引用查看详情
        </span>
      </div>

      <div ref={listRef} className="flex1" style={{ minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
        {props.citations.length === 0 ? (
          <div className="empty" style={{ padding: '36px 8px' }}>
            <div className="e-ic">
              <Network className="ic-lg" />
            </div>
            <div className="e-t">暂无引用</div>
            <p>提问后，此处将展示回答引用的知识库分块与图谱证据。</p>
          </div>
        ) : (
          props.citations.map((c, i) => {
            const no = citeNo(c, i)
            const active = props.activeNo === no
            return (
              <div
                key={`${c.doc_id}-${c.chunk_id ?? 'graph'}-${i}`}
                ref={active ? activeRef : undefined}
                className={'cite-item' + (active ? ' on' : '')}
                role="button"
                tabIndex={0}
                onClick={() => props.onSelect(no)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    props.onSelect(no)
                  }
                }}
              >
                <div className="spread" style={{ alignItems: 'flex-start', gap: 8 }}>
                  <div className="row" style={{ gap: 7, minWidth: 0 }}>
                    <span className="cite-ref" aria-hidden="true">
                      {no}
                    </span>
                    <span className="truncate mono" style={{ fontSize: 12, fontWeight: 600 }} title={c.document_name || c.doc_id}>
                      {c.document_name || c.doc_id}
                    </span>
                  </div>
                  {c.score != null ? (
                    <span className="score num">{c.score.toFixed(2)}</span>
                  ) : (
                    <span className="muted num" style={{ fontSize: 11 }}>
                      —
                    </span>
                  )}
                </div>
                <div className="row wrap" style={{ gap: 5, marginTop: 6 }}>
                  <span className="badge neutral">{stageLabel(c.stage)}</span>
                  <span className="muted num" style={{ fontSize: 10.5 }}>
                    {c.chunk_id ? `分块 ${c.chunk_id}` : '图谱证据'}
                  </span>
                </div>
                {(c.preview || c.snippet) && (
                  <p className="muted break-anywhere" style={{ fontSize: 11.5, lineHeight: 1.6, margin: '6px 0 0' }}>
                    {(c.preview || c.snippet) as string}
                  </p>
                )}
              </div>
            )
          })
        )}
      </div>

      {hasGraphEvidence && <GraphThumbnail />}
    </>
  )

  if (props.embedded) {
    return <div style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden', padding: 16, maxHeight: 'calc(76vh - 64px)' }}>{content}</div>
  }
  return <aside className="pane pane-pad" style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }} aria-label="引用面板">{content}</aside>
}

function stageLabel(stage: Citation['stage']): string {
  const map: Record<Citation['stage'], string> = {
    hybrid: '混合检索',
    vector: '向量检索',
    local: '本地检索',
    global: '全局检索',
    graph: '图谱扩展',
  }
  return map[stage] ?? stage
}

/** 图谱缩略（右栏底部）：静态命中子图示意 + 入口跳转图谱探索页。 */
function GraphThumbnail() {
  return (
    <div
      className="card"
      style={{ marginTop: 12, flex: 'none', padding: 0, background: 'color-mix(in oklab, var(--muted) 35%, var(--card))' }}
    >
      <div className="row" style={{ padding: '9px 12px 0', gap: 7 }}>
        <Network className="ic-sm ic" style={{ color: 'var(--primary)' }} />
        <span style={{ fontSize: 12, fontWeight: 600 }}>图谱关联</span>
        <span className="flex1" />
        <a href="/graph/explore" style={{ fontSize: 11 }}>
          打开探索 →
        </a>
      </div>
      <a href="/graph/explore" aria-label="打开图谱探索" style={{ display: 'block', textDecoration: 'none' }}>
        <svg viewBox="0 0 280 96" style={{ display: 'block', width: '100%', height: 96 }} aria-hidden="true">
          <g className="gedge">
            <line x1="52" y1="30" x2="120" y2="20" />
            <line x1="52" y1="30" x2="112" y2="66" />
            <line x1="120" y1="20" x2="196" y2="38" />
            <line x1="112" y1="66" x2="196" y2="38" />
            <line x1="196" y1="38" x2="238" y2="72" />
            <line x1="112" y1="66" x2="170" y2="84" />
          </g>
          <g className="gnode">
            <circle cx="52" cy="30" r="9" />
            <text x="52" y="52">实体</text>
          </g>
          <g className="gnode">
            <circle cx="120" cy="20" r="7" />
            <text x="120" y="40">文档</text>
          </g>
          <g className="gnode">
            <circle cx="112" cy="66" r="11" />
            <text x="112" y="90">社区</text>
          </g>
          <g className="gnode">
            <circle cx="196" cy="38" r="8" />
            <text x="196" y="58">实体</text>
          </g>
          <g className="gnode dim">
            <circle cx="238" cy="72" r="6" />
          </g>
          <g className="gnode dim">
            <circle cx="170" cy="84" r="5" />
          </g>
        </svg>
      </a>
    </div>
  )
}
