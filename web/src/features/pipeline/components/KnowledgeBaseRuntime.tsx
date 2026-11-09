/**
 * 知识库配置面板 + 轻量创建对话框。
 *
 * 运行时端点已随 RuntimeProfile 三表下线：面板按 GET /knowledge-bases/{id}/config
 * 展示直配合同摘要（模型绑定/向量库/切块/图谱）；轻量创建只建立知识库
 * 业务边界，完整配置由后续「设置侧栏」（PUT config）承担。
 */
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Plus } from 'lucide-react'
import { FormCard } from '@/components/form-kit'

import {
  getListKnowledgeBasesQueryKey,
  useCreateKnowledgeBase,
  useGetKnowledgeBaseConfig,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { PipelineDialog } from '@/features/pipeline/components/PipelineShell'

type KBConfig = {
  status?: string
  model_bindings?: Array<{ role: string; config_id?: number | null }>
  index?: { vector_database_id?: number; distance_metric?: string; hybrid_enabled?: boolean }
  graph?: { enabled?: boolean; graph_store_id?: number | null; namespace?: string }
  processing?: { chunk_strategy_code?: string }
}

export function KnowledgeBaseLightCreateDialog({ open, onOpenChange, onCreated }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  onCreated?: (knowledgeBaseId: number) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [kbType, setKbType] = useState<'rag'>('rag')
  const create = useCreateKnowledgeBase()

  useEffect(() => {
    if (open) {
      setName('')
      setDescription('')
      setKbType('rag')
    }
  }, [open])

  const submit = () => {
    if (!name.trim()) {
      toast.error('请填写知识库名称')
      return
    }
    create.mutate(
      { data: { name: name.trim(), description: description.trim() || null, kb_type: kbType } },
      {
        onSuccess: (resp) => {
          void queryClient.invalidateQueries({ queryKey: getListKnowledgeBasesQueryKey() })
          onOpenChange(false)
          onCreated?.(resp.data.id)
        },
        onError: (err) => toast.error(apiErrorMessage(err)),
      },
    )
  }

  return (
    <PipelineDialog
      open={open}
      onClose={() => onOpenChange(false)}
      title="新建知识库"
      cards
      footer={
        <>
          <button type="button" className="btn" onClick={() => onOpenChange(false)}>取消</button>
          <button type="button" className="btn primary" disabled={create.isPending} onClick={submit}>
            <Plus className="ic ic-sm" />
            创建知识库
          </button>
        </>
      }
    >
      <FormCard icon={Plus} title="基础信息">
        <p className="help" style={{ marginTop: 0 }}>
          创建后可在工作台的「管理知识库配置」中按需绑定模型、向量库、解析和图谱资源。
        </p>
        <div className="field">
          <label className="label" htmlFor="knowledge-base-name">名称 *</label>
          <input id="knowledge-base-name" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="如：产品技术文档库" />
        </div>
        <div className="field">
          <label className="label" htmlFor="knowledge-base-description">描述</label>
          <textarea id="knowledge-base-description" className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div className="field">
          <label className="label" htmlFor="knowledge-base-type">知识库类型 *</label>
          <select
            id="knowledge-base-type"
            className="select"
            value={kbType}
            onChange={(event) => setKbType(event.target.value as 'rag')}
          >
            <option value="rag">文档知识库（RAG）</option>
            <option disabled>Wiki 知识库（即将推出）</option>
          </select>
          <p className="hint">RAG 类型支持文档解析、向量检索与可选的知识图谱富化。</p>
        </div>
      </FormCard>
    </PipelineDialog>
  )
}
