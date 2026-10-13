import { MessageSquareText } from 'lucide-react'
import { useState } from 'react'
import type { DocumentStatus, PipelineRecord } from '@/api/generated/model'
import { useGetPipelineRecordContent, useListPipelineRecords } from '@/api/generated/pipeline/pipeline'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'

/** 单条加工记录的内容（懒加载，超长截断）。 */
export function PipelineRecordBody({
  stage,
  record,
  maxChars = 480,
}: {
  stage: 'load' | 'chunk' | 'embed'
  record: PipelineRecord
  maxChars?: number
}) {
  const { data, isLoading } = useGetPipelineRecordContent(stage, record.id)
  if (isLoading) return <p className="muted">内容加载中…</p>
  const content = data?.data
  const items = typeof content === 'string' ? [content] : (content?.items ?? [])
  const text = items.map((item) => recordItemShort(item)).join(' ').trim()
  if (!text) return <p className="muted">—</p>
  return <p>{text.length > maxChars ? `${text.slice(0, maxChars)}……` : text}</p>
}

function recordItemShort(item: unknown): string {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object') {
    const rec = item as Record<string, unknown>
    for (const key of ['text', 'content', 'message', 'markdown', 'page_content']) {
      const v = rec[key]
      if (typeof v === 'string' && v) return v
      if (typeof v === 'number') return String(v)
    }
    return JSON.stringify(item)
  }
  return String(item ?? '')
}

/** 分块列表 tab（原型 document-detail #tab-chunks）：useListPipelineRecords(stage=chunk)
 * 按 file_name 检索分页，块内容经 useGetPipelineRecordContent 懒加载。 */
export function PipelineChunkList({
  doc,
  vectorized = false,
  pageSize = 3,
}: {
  doc: DocumentStatus
  vectorized?: boolean
  pageSize?: number
}) {
  const [page, setPage] = useState(1)
  const { data, isLoading } = useListPipelineRecords('chunk', {
    search: doc.file_name,
    page,
    size: pageSize,
  })
  const records = data?.data?.items ?? []
  const total = data?.data?.total ?? 0
  const start = (page - 1) * pageSize + 1

  if (!isLoading && records.length === 0) {
    return (
      <div className="empty">
        <div className="e-t">暂无切块记录</div>
        <p>该文档尚未到达切块阶段，或切块记录未以「{doc.file_name}」登记</p>
      </div>
    )
  }

  return (
    <>
      <div className="toolbar" style={{ marginBottom: 12 }}>
        <span className="chip on mono" title="当前切块策略">
          切块记录 · {doc.chunk_count} 块
        </span>
        <span className="spacer" />
        <span className="muted" style={{ fontSize: 12 }}>
          <MessageSquareText className="ic-sm ic" />
          引用此文档的会话 (—)
        </span>
        <span className="num muted">
          第 {start}–{start + records.length - 1} 块 · 共 {total} 块
        </span>
      </div>

      {records.map((record) => (
        <article className="card chunk" key={record.id}>
          <div className="c-h">
            <b>#{record.id.slice(0, 8)}</b>
            <span>· {record.content_count ?? '—'} 项内容</span>
            {vectorized && (
              <span className="badge ok">
                <span className="dot" />
                已向量化
              </span>
            )}
            <span className="spacer" />
            <span className="src">来源 {record.file_name ?? doc.file_name}</span>
          </div>
          <PipelineRecordBody stage="chunk" record={record} />
        </article>
      ))}

      <PipelinePager
        page={page}
        size={pageSize}
        total={total}
        onPage={setPage}
        info={`每页 ${pageSize} 块 · 共 ${total} 块`}
      />
      <p className="muted" style={{ fontSize: 12, textAlign: 'center', marginTop: 6 }}>
        分块列表：每页 {pageSize} 块 · 「调整策略」= 自切块起重跑，将级联覆盖嵌入 / 索引 / 图谱的既有产出
      </p>
    </>
  )
}

/** 原文 tab：解析还原结果（load 阶段记录内容 → 段落卡片 + 分页）。 */
export function PipelineRawPreview({ doc, pageSize = 3 }: { doc: DocumentStatus; pageSize?: number }) {
  const [page, setPage] = useState(1)
  const { data, isLoading } = useListPipelineRecords('load', {
    search: doc.file_name,
    page: 1,
    size: 5,
  })
  const record = data?.data?.items?.[0]
  const contentQuery = useGetPipelineRecordContent('load', record?.id ?? '', {
    query: { enabled: record != null },
  })
  const content = contentQuery.data?.data
  const paragraphs =
    typeof content === 'string'
      ? content.split(/\n{2,}/).filter((p) => p.trim())
      : (content?.items ?? []).map((item) => recordItemShort(item)).filter(Boolean)

  const total = paragraphs.length
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const current = Math.min(page, pages)
  const slice = paragraphs.slice((current - 1) * pageSize, current * pageSize)

  if (isLoading || (record != null && contentQuery.isLoading)) {
    return <p className="muted">解析内容加载中…</p>
  }
  if (!record) {
    return (
      <div className="empty">
        <div className="e-t">暂无解析记录</div>
        <p>该文档尚未完成解析，原文预览不可用</p>
      </div>
    )
  }

  return (
    <>
      <div className="toolbar" style={{ marginBottom: 12 }}>
        <span className="chip on mono" title="解析还原结果">
          版面还原
        </span>
        <span className="spacer" />
        <span className="num muted">共 {total} 段 · 仅预览</span>
      </div>
      {slice.map((text, i) => (
        <article className="card chunk" key={i}>
          <div className="c-h">
            <b>¶ {(current - 1) * pageSize + i + 1}</b>
            <span>· {text.length} 字</span>
          </div>
          <p>{text}</p>
        </article>
      ))}
      <PipelinePager
        page={current}
        size={pageSize}
        total={total}
        onPage={setPage}
        info={`每页 ${pageSize} 段 · 共 ${total} 段`}
      />
      <p className="muted" style={{ fontSize: 12, textAlign: 'center', marginTop: 6 }}>
        原文 tab：解析还原结果 · 完整原文可从头卡操作菜单获取
      </p>
    </>
  )
}
