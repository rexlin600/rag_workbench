// R2-D: 已迁移 shadcn 标准件
import { FileText } from 'lucide-react'
import type { Citation } from '@/api/generated/model'
import { FormCard } from '@/components/form-kit'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { citeNo } from '../lib/markdown'

export interface ChunkViewerProps {
  citation: { citation: Citation; order: number } | null
  onClose: () => void
}

/**
 * 引用分块查看抽屉（原型 #cite-dialog：来源名 + 相关度 + 分块元信息 + 原文引述）。
 * 全站详情/查看统一右滑抽屉。引用仅携带原文片段指针（doc/chunk 均为检索侧标识，
 * 文档详情已统一收敛到知识库工作台抽屉，且 Citation 不含库 ID 无法深链），
 * 故不提供「打开来源」跳转——原文即本抽屉所示片段。
 */
export function ChunkViewerDialog({ citation, onClose }: ChunkViewerProps) {
  const c: Citation | undefined = citation?.citation
  const no = citation && c ? citeNo(c, citation.order) : 0

  if (!c) return null
  const quote = c.snippet || c.preview
  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label={`引用 ${no}`}
        className="flex w-[min(560px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(560px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5">
          <span className="cite-ref">{no}</span>
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">引用 {no}</SheetTitle>
          </div>
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto">
          <FormCard icon={FileText} title={c.document_name || c.doc_id} collapsible={false} meta={c.score != null ? <span className="badge ok">相关度 {c.score.toFixed(2)}</span> : <span className="badge neutral">无检索分</span>}>
            <div className="muted mono" style={{ fontSize: 11 }}>
              {c.chunk_id ? `分块 ${c.chunk_id}` : '图证据（无分块）'} · 阶段 {c.stage}
            </div>
            {quote ? (
              <blockquote
                style={{
                  margin: '10px 0 0',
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
              <p className="muted" style={{ marginTop: 10, fontSize: 12.5 }}>
                该引用未携带正文片段，仅保留引用指针。
              </p>
            )}
          </FormCard>
        </div>
        <div className="drawer-f">
          <span className="spacer" />
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
