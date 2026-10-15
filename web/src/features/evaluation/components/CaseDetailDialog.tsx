/** CaseDetailDialog — 逐题评测详情弹窗（评测任务页 / 分析看板共用）。
 *  超宽版左右分栏：左 = 问题 / 期望答案 / 实际回答（markdown 正常渲染，不展示原文符号）；
 *  右 = 命中分块侧栏，默认折叠，展开时才经 getEvalRunItem 按需拉取分块正文（列表轻量化）。 */
import { useState } from 'react'
import { ChevronRight, Eye, Layers, LoaderCircle } from 'lucide-react'
import { useGetEvalRunItem } from '@/api/generated/eval/eval'
import type { EvalRunItemResp } from '@/api/generated/model'
import { formatScore } from '@/lib/format'
import { unwrap } from '../lib'
import { renderCaseHtml } from '../lib/caseMarkdown'
import { EvalDialog } from './EvalBits'

/** 字段块（标签 + markdown 正文；空值展示 —）。 */
function MarkdownField({ label, children }: { label: React.ReactNode; children: string | null | undefined }) {
  return (
    <div style={{ padding: '9px 0', borderTop: '1px solid var(--border)', minWidth: 0 }}>
      <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.05em', color: 'var(--muted-fg)', marginBottom: 3 }}>{label}</div>
      {children ? (
        <div className="case-md" style={{ color: 'var(--foreground)' }} dangerouslySetInnerHTML={{ __html: renderCaseHtml(children) }} />
      ) : (
        <div style={{ fontSize: 12.5, color: 'var(--muted-fg)' }}>—</div>
      )}
    </div>
  )
}

/** 命中分块侧栏：折叠态仅展示计数；展开时懒加载分块正文。 */
function HitChunksPanel({ runId, item }: { runId: number; item: EvalRunItemResp }) {
  const [open, setOpen] = useState(false)
  const count = item.retrieved_context_count
  const detailQuery = useGetEvalRunItem(runId, item.id, {
    query: { enabled: open },
  })
  const contexts = unwrap(detailQuery.data)?.retrieved_contexts ?? null

  return (
    <div
      style={{
        alignSelf: 'start',
        position: 'sticky',
        top: 0,
        border: '1px solid var(--border)',
        borderRadius: 'var(--radius-sm)',
        background: 'var(--card)',
        overflow: 'hidden',
      }}
    >
      <button
        type="button"
        aria-expanded={open}
        style={{
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          gap: 7,
          width: '100%',
          boxSizing: 'border-box',
          padding: '10px 12px',
          fontSize: 12.5,
          fontWeight: 600,
          color: 'var(--foreground)',
          background: 'none',
          border: 0,
          textAlign: 'left',
        }}
        onClick={() => setOpen((v) => !v)}
      >
        <Layers className="ic ic-sm" style={{ color: 'var(--muted-fg)', flex: 'none' }} />
        命中分块
        <span className="num" style={{ fontWeight: 500, color: 'var(--muted-fg)' }}>
          {count ?? '—'}
        </span>
        <ChevronRight
          className="ic ic-sm"
          style={{ marginLeft: 'auto', color: 'var(--muted-fg)', transform: open ? 'rotate(90deg)' : 'none', transition: 'transform .12s', flex: 'none' }}
        />
      </button>
      {open ? (
        <div style={{ borderTop: '1px solid var(--border)', maxHeight: 380, overflowY: 'auto', padding: '2px 12px 10px' }}>
          {count == null ? (
            <div className="muted" style={{ fontSize: 12, padding: '8px 0' }}>本题未产生检索结果</div>
          ) : detailQuery.isLoading ? (
            <div className="row muted" style={{ gap: 6, fontSize: 12, padding: '8px 0' }}>
              <LoaderCircle className="ic ic-sm ic-spin" />
              加载分块…
            </div>
          ) : detailQuery.isError ? (
            <div className="row" style={{ gap: 6, fontSize: 12, padding: '8px 0', color: 'var(--destructive)' }}>
              分块加载失败
              <button type="button" className="op-link" onClick={() => void detailQuery.refetch()}>重试</button>
            </div>
          ) : contexts?.length ? (
            contexts.map((c, i) => (
              <div key={i} style={{ borderBottom: '1px dashed var(--border)', padding: '7px 0' }}>
                <div className="mono muted" style={{ fontSize: 10.5, marginBottom: 2 }}>[{i + 1}]</div>
                <div className="mono" style={{ fontSize: 11.5, lineHeight: 1.6, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', color: 'var(--foreground)' }}>{c}</div>
              </div>
            ))
          ) : (
            <div className="muted" style={{ fontSize: 12, padding: '8px 0' }}>—</div>
          )}
        </div>
      ) : (
        <div className="muted" style={{ fontSize: 11, padding: '0 12px 9px' }}>展开按需加载分块原文</div>
      )}
    </div>
  )
}

export function CaseDetailDialog({
  open,
  onClose,
  runId,
  item,
}: {
  open: boolean
  onClose: () => void
  /** 所属评测任务 id（命中分块按需拉取的路径参数）。 */
  runId: number
  item: EvalRunItemResp | null
}) {
  return (
    <EvalDialog
      open={open}
      onClose={onClose}
      xwide
      title={item ? `case #${item.eval_set_item_id}` : 'case'}
      badge={item ? <span className="badge neutral mono">F {formatScore(item.faithfulness)}</span> : null}
      icon={<Eye className="ic" />}
      footer={<button type="button" className="btn" onClick={onClose}>关闭</button>}
    >
      {item ? (
        <>
          <div className="row wrap" style={{ gap: 10, padding: '2px 0 8px', fontSize: 12.5 }}>
            {([
              ['F', item.faithfulness],
              ['AR', item.answer_relevancy],
              ['CP', item.context_precision],
              ['CR', item.context_recall],
              ['RAGAS', item.ragas_score],
            ] as [string, number | null | undefined][]).map(([k, v]) => (
              <span key={k} className="row" style={{ gap: 4 }}>
                <span className="muted">{k}</span>
                <b className="num" style={{ color: 'var(--foreground)' }}>{formatScore(v)}</b>
              </span>
            ))}
            <span className="muted">
              命中 <span className="num">{item.retrieved_context_count ?? '—'}</span> 块
            </span>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 288px', gap: '0 18px', alignItems: 'start' }}>
            <div style={{ minWidth: 0 }}>
              <MarkdownField label="问题">{item.question}</MarkdownField>
              <MarkdownField label="期望答案">{item.ground_truth}</MarkdownField>
              <MarkdownField label="实际回答">{item.generated_answer}</MarkdownField>
              {item.error_message ? <div className="err-c" style={{ fontSize: 12, margin: '4px 0 8px' }}>⚠ {item.error_message}</div> : null}
            </div>
            <HitChunksPanel key={`${runId}-${item.id}`} runId={runId} item={item} />
          </div>
        </>
      ) : null}
    </EvalDialog>
  )
}
