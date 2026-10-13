// R2-D: 已迁移 shadcn 标准件
import { FileText, ExternalLink } from 'lucide-react'
import type { Citation } from '@/api/generated/model'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { citeNo } from '../lib/markdown'

export interface ChunkViewerProps {
  citation: { citation: Citation; order: number } | null
  onClose: () => void
}

/** 引用分块查看弹窗（原型 #cite-dialog：来源名 + 相关度 + 分块元信息 + 原文引述；shadcn Dialog 承载）。 */
export function ChunkViewerDialog({ citation, onClose }: ChunkViewerProps) {
  const c: Citation | undefined = citation?.citation
  const no = citation && c ? citeNo(c, citation.order) : 0

  if (!c) return null
  const quote = c.snippet || c.preview
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        showCloseButton
        aria-label={`引用 ${no}`}
        style={{ top: '18vh', width: 'min(620px, 92vw)' }}
        className="top-[18vh] left-1/2 translate-x-[-50%] translate-y-0 rounded-[10px] border border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(620px,92vw)]"
      >
        <DialogHeader
          className="dialog-h flex items-center gap-2.5 px-[18px] pt-3.5 pr-12"
          style={{ paddingBottom: 12, borderBottom: '1px solid var(--border)' }}
        >
          <span className="cite-ref">{no}</span>
          <DialogTitle>引用 {no}</DialogTitle>
        </DialogHeader>
        <DialogDescription className="dialog-b px-[18px] pb-2 pt-4 text-[13px] text-foreground">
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
        </DialogDescription>
        <div className="dialog-f flex justify-end gap-2 px-[18px] py-3.5">
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
          <a className="btn primary" href={`/pipeline/documents/${encodeURIComponent(c.doc_id)}`}>
            <ExternalLink className="ic-sm ic" />
            打开来源
          </a>
        </div>
      </DialogContent>
    </Dialog>
  )
}
