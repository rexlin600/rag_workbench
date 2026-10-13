import { useEffect } from 'react'
import { FileText, ExternalLink, X } from 'lucide-react'
import type { Citation } from '@/api/generated/model'
import { citeNo } from '../lib/markdown'

export interface ChunkViewerProps {
  citation: { citation: Citation; order: number } | null
  onClose: () => void
}

/** 引用分块查看弹窗（原型 #cite-dialog：来源名 + 相关度 + 分块元信息 + 原文引述）。 */
export function ChunkViewerDialog({ citation, onClose }: ChunkViewerProps) {
  const c: Citation | undefined = citation?.citation
  const no = citation && c ? citeNo(c, citation.order) : 0

  useEffect(() => {
    if (!c) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [c, onClose])

  if (!c) return null
  const quote = c.snippet || c.preview
  return (
    <>
      <div className="mask" style={{ opacity: 1, pointerEvents: 'auto' }} onClick={onClose} aria-hidden="true" />
      <div
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="cite-dialog-title"
        data-open
        style={{ top: '18vh', width: 'min(620px, 92vw)' }}
      >
        <div className="dialog-h" style={{ paddingBottom: 12, borderBottom: '1px solid var(--border)' }}>
          <span className="cite-ref">{no}</span>
          <h3 id="cite-dialog-title">引用 {no}</h3>
          <span className="spacer flex1" />
          <button type="button" className="btn ghost icon sm" onClick={onClose} title="关闭引用" aria-label="关闭引用">
            <X className="ic" />
          </button>
        </div>
        <div className="dialog-b" style={{ padding: '16px 18px 8px', color: 'var(--foreground)' }}>
          <div
            className="cite-source"
            style={{
              padding: 14,
              border: '1px solid color-mix(in oklab, var(--primary) 24%, var(--border))',
              borderRadius: 8,
              background: 'var(--accent)',
            }}
          >
            <div className="spread">
              <div className="row" style={{ gap: 7 }}>
                <FileText className="ic-sm ic" />
                <span className="mono" style={{ fontWeight: 650, fontSize: 12 }}>
                  {c.document_name || c.doc_id}
                </span>
              </div>
              {c.score != null ? (
                <span className="badge ok">相关度 {c.score.toFixed(2)}</span>
              ) : (
                <span className="badge neutral">无检索分</span>
              )}
            </div>
            <div className="muted mono" style={{ marginTop: 4, fontSize: 11 }}>
              {c.chunk_id ? `分块 ${c.chunk_id}` : '图证据（无分块）'} · 阶段 {c.stage}
            </div>
            {quote ? (
              <blockquote
                style={{
                  margin: '12px 0 0',
                  paddingInlineStart: 12,
                  borderInlineStart: '2px solid var(--primary)',
                  color: 'var(--secondary-fg)',
                  fontSize: 13,
                  lineHeight: 1.75,
                }}
              >
                {quote}
              </blockquote>
            ) : (
              <p className="muted" style={{ marginTop: 12, fontSize: 12.5 }}>
                该引用未携带正文片段，可打开来源文档查看。
              </p>
            )}
          </div>
        </div>
        <div className="dialog-f">
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
          <a className="btn primary" href={`/pipeline/documents/${encodeURIComponent(c.doc_id)}`}>
            <ExternalLink className="ic-sm ic" />
            打开来源
          </a>
        </div>
      </div>
    </>
  )
}
