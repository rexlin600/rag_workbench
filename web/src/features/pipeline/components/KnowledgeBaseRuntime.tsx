/**
 * 知识库配置面板 + 轻量创建对话框（Weknora 直配口径）。
 *
 * 运行时端点已随 RuntimeProfile 三表下线：面板按 GET /knowledge-bases/{id}/config
 * 展示直配合同摘要（模型绑定/向量库/切块/图谱）；正式创建与完整配置由
 * 「设置侧栏」（POST /knowledge-bases/direct + PUT config）承担。
 */
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Plus } from 'lucide-react'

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

const ROLE_LABEL: Record<string, string> = {
  embedding: '嵌入模型',
  reranker: '重排模型',
  summary: '摘要 LLM',
  metadata: '标签 LLM',
  question_generation: '问题生成 LLM',
  graph_extract: '图谱抽取 LLM',
}

export function KnowledgeBaseRuntimePanel({ knowledgeBaseId }: { knowledgeBaseId: number }) {
  const config = useGetKnowledgeBaseConfig(knowledgeBaseId)
  const cfg: KBConfig | undefined = config.data?.data

  const rows: Array<[string, string]> = cfg
    ? [
        ['状态', cfg.status ?? '—'],
        [
          '模型绑定',
          (cfg.model_bindings ?? [])
            .map((b) => ROLE_LABEL[b.role] ?? b.role)
            .join(' · ') || '未配置',
        ],
        [
          '向量存储',
          cfg.index
            ? `实例 #${cfg.index.vector_database_id} · ${cfg.index.distance_metric ?? 'COSINE'}${cfg.index.hybrid_enabled ? ' · 混合检索' : ''}`
            : '未配置',
        ],
        ['切块策略', cfg.processing?.chunk_strategy_code ?? '—'],
        [
          '图谱',
          cfg.graph?.enabled
            ? `已启用 · 实例 #${cfg.graph.graph_store_id} · ${cfg.graph.namespace ?? ''}`
            : '未启用',
        ],
      ]
    : []

  return (
    <section className="card pad">
      <div className="split">
        <h2>配置合同</h2>
        <span className="hint">结构性变更经设置侧栏提交并进入索引迁移</span>
      </div>
      {config.isLoading ? (
        <p className="hint">加载配置中…</p>
      ) : config.isError ? (
        <p className="hint">该知识库尚无直配合同（存量库请经设置侧栏补全配置）</p>
      ) : (
        <div className="runtime-rows">
          {rows.map(([k, v]) => (
            <div key={k} className="runtime-row">
              <span className="runtime-label">{k}</span>
              <span className="runtime-value mono">{v}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

export function KnowledgeBaseLightCreateDialog({ open, onOpenChange }: {
  open: boolean
  onOpenChange: (v: boolean) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const create = useCreateKnowledgeBase()

  useEffect(() => {
    if (open) {
      setName('')
      setDescription('')
    }
  }, [open])

  const submit = () => {
    if (!name.trim()) {
      toast.error('请填写知识库名称')
      return
    }
    create.mutate(
      { data: { name: name.trim(), description: description.trim() || null } },
      {
        onSuccess: (resp) => {
          toast.success(`知识库「${resp.data.name}」已创建（draft）——请在设置侧栏完成资源直配`)
          void queryClient.invalidateQueries({ queryKey: getListKnowledgeBasesQueryKey() })
          onOpenChange(false)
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
      footer={
        <>
          <button type="button" className="btn" onClick={() => onOpenChange(false)}>取消</button>
          <button type="button" className="btn primary" disabled={create.isPending} onClick={submit}>
            <Plus className="ic ic-sm" />
            创建草稿
          </button>
        </>
      }
    >
      <p className="hint" style={{ marginBottom: 10 }}>
        轻量创建生成 draft 草稿；嵌入模型、向量库、解析与图谱等资源在创建后的「知识库设置」侧栏中直配。
      </p>
      <div className="field">
        <span className="label">名称 *</span>
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="如：产品技术文档库" />
      </div>
      <div className="field">
        <span className="label">描述</span>
        <textarea className="input" value={description} onChange={(e) => setDescription(e.target.value)} />
      </div>
    </PipelineDialog>
  )
}
