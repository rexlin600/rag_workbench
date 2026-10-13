import { TriangleAlert, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { DocumentStatus } from '@/api/generated/model'
import {
  getListPipelineDocumentsQueryKey,
  getListPipelineRecordsQueryKey,
  useDeletePipelineRecord,
  useListPipelineRecords,
} from '@/api/generated/pipeline/pipeline'
import { PipelineDialog } from '@/features/pipeline/components/PipelineShell'
import { PipelineDocStatusBadge } from '@/features/pipeline/components/PipelineDocStatus'
import { DOC_STATUS_LABEL, type PipelineStage } from '@/features/pipeline/constants'

/** 删除文档产出物（原型 #dlg-del-doc）：模式二选一。
 * 契约缺口：pipeline 域无文档级删除端点，产出物落在 load/chunk/embed 三阶段
 * 的加工记录上 —— 以 useDeletePipelineRecord 按文件名匹配逐阶段删除近似实现；
 * 「当前阶段及后续」按到达态映射到记录阶段。 */
type DeleteMode = 'next' | 'all'

/** 到达态 →「当前阶段及后续」需删除的记录阶段。 */
function stagesForMode(doc: DocumentStatus, mode: DeleteMode): PipelineStage[] {
  if (mode === 'all') return ['load', 'chunk', 'embed']
  switch (doc.status) {
    case 'parsed': // 到达解析：当前阶段=切块 → 清空切块与嵌入记录
      return ['chunk', 'embed']
    case 'chunked':
      return ['embed']
    case 'failed': {
      // 自失败阶段起清空：load→全部，chunk→chunk+embed，embed→embed，store/graph→无记录阶段
      const fail = doc.fail_stage ?? 'load'
      if (fail === 'load') return ['load', 'chunk', 'embed']
      if (fail === 'chunk') return ['chunk', 'embed']
      if (fail === 'embed') return ['embed']
      return []
    }
    default:
      // embedded 及之后：store/graph 产出不在三阶段记录内，无记录可删
      return []
  }
}

export function PipelineDeleteDocDialog({
  open,
  onClose,
  doc,
}: {
  open: boolean
  onClose: () => void
  doc: DocumentStatus | null
}) {
  const queryClient = useQueryClient()
  const [mode, setMode] = useState<DeleteMode>('next')
  const deleteMutation = useDeletePipelineRecord()

  // 三阶段记录（按文件名检索，确认时逐条删除）
  const loadRecords = useListPipelineRecords('load', { search: doc?.file_name ?? '', size: 50 })
  const chunkRecords = useListPipelineRecords('chunk', { search: doc?.file_name ?? '', size: 50 })
  const embedRecords = useListPipelineRecords('embed', { search: doc?.file_name ?? '', size: 50 })

  if (!doc) return null

  const confirm = async () => {
    const targets = stagesForMode(doc, mode)
    const recordMap: Partial<Record<PipelineStage, typeof loadRecords>> = {
      load: loadRecords,
      chunk: chunkRecords,
      embed: embedRecords,
    }
    let removed = 0
    for (const stage of targets) {
      const q = recordMap[stage]
      const items = q?.data?.data?.items ?? []
      for (const record of items) {
        await deleteMutation.mutateAsync({ stage: stage as 'load' | 'chunk' | 'embed', recordId: record.id })
        removed += 1
      }
    }
    toast.success(
      `已删除产出物：${doc.file_name} · 范围：${mode === 'all' ? '所有阶段产出物' : '当前阶段及后续'}（${removed} 条记录）`,
    )
    void queryClient.invalidateQueries({ queryKey: getListPipelineDocumentsQueryKey() })
    void queryClient.invalidateQueries({ queryKey: getListPipelineRecordsQueryKey('load') })
    void queryClient.invalidateQueries({ queryKey: getListPipelineRecordsQueryKey('chunk') })
    void queryClient.invalidateQueries({ queryKey: getListPipelineRecordsQueryKey('embed') })
    onClose()
  }

  return (
    <PipelineDialog
      open={open}
      onClose={onClose}
      title="删除文档产出物"
      icon={<TriangleAlert className="ic-lg" style={{ color: 'var(--destructive)' }} />}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button
            className="btn danger"
            disabled={deleteMutation.isPending}
            onClick={() => void confirm()}
          >
            <Trash2 className="ic-sm ic" />
            确认删除
          </button>
        </>
      }
    >
      <p style={{ color: 'var(--foreground)' }}>
        将删除文档 <b>{doc.file_name}</b> 的处理产出物（当前到达态：
        <PipelineDocStatusBadge doc={doc} />）。源文件保留，可重新上传或重跑再生。
      </p>
      <label className="radio-row">
        <input
          className="radio"
          type="radio"
          name="del-mode"
          value="next"
          checked={mode === 'next'}
          onChange={() => setMode('next')}
        />
        <span className="flex1">
          当前阶段及后续
          <span className="muted" style={{ display: 'block', fontSize: 12 }}>
            保留已完成阶段的产出物，仅清空当前阶段与下游产出
          </span>
        </span>
      </label>
      <label className="radio-row" style={{ marginBottom: 4 }}>
        <input
          className="radio"
          type="radio"
          name="del-mode"
          value="all"
          checked={mode === 'all'}
          onChange={() => setMode('all')}
        />
        <span className="flex1">
          所有阶段产出物
          <span className="muted" style={{ display: 'block', fontSize: 12 }}>
            清空该文档全部分块 / 向量 / 实体等产出
          </span>
        </span>
      </label>
      <p className="muted" style={{ fontSize: 12 }}>
        到达态 {DOC_STATUS_LABEL[doc.status]} · 契约以阶段加工记录（load/chunk/embed）承载产出物删除
      </p>
    </PipelineDialog>
  )
}
