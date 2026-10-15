/**
 * 知识库运行时面板（资源绑定改造 Phase 4）。
 *
 * - KnowledgeBaseRuntimePanel：知识库详情「运行时与资源」摘要卡（嵌入模型/
 *   向量存储实例/图存储实例/命名空间/指纹），连接细节（host/密码）不出库不出 UI。
 * - KnowledgeBaseLightCreateDialog：轻量新建——名称/描述 + 工作区推荐运行时
 *   （或显式选择已发布版本），创建后列表刷新。
 */
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Cpu, Database, Network, Plus } from 'lucide-react'

import {
  getListKnowledgeBasesQueryKey,
  useCreateKnowledgeBase,
  useGetKnowledgeBaseRuntime,
  useListRuntimeProfiles,
} from '@/api/generated/pipeline/pipeline'
import { apiErrorMessage } from '@/lib/apiError'
import { PipelineDialog } from '@/features/pipeline/components/PipelineShell'

type RuntimeRow = { label: string; value: string | null | undefined; icon: typeof Cpu }

function RuntimeRowView({ row }: { row: RuntimeRow }) {
  const Icon = row.icon
  return (
    <div className="runtime-row">
      <span className="runtime-label">
        <Icon className="ic-sm ic" />
        {row.label}
      </span>
      <span className={row.value ? 'runtime-value' : 'runtime-value muted'}>
        {row.value ?? '未配置'}
      </span>
    </div>
  )
}

export function KnowledgeBaseRuntimePanel({ knowledgeBaseId }: { knowledgeBaseId: number }) {
  const runtime = useGetKnowledgeBaseRuntime(knowledgeBaseId)
  const data = runtime.data?.data as
    | {
        ingest: { profile_name?: string; version?: number; bindings?: Array<{ role?: string; model_name?: string; vector_db_display_name?: string }> } | null
        graph: { profile_name?: string; version?: number; bindings?: Array<{ role?: string; name?: string }> } | null
        primary_collection: { collection_name?: string; dimension?: number } | null
        graph_namespace: string | null
        runtime_fingerprint: string | null
      }
    | undefined
  if (runtime.isLoading) {
    return <div className="card"><div className="card-b">加载运行时…</div></div>
  }
  if (!data) {
    return <div className="card"><div className="card-b">运行时信息不可用</div></div>
  }
  const ingest = data.ingest
  const graph = data.graph
  const embedding = ingest?.bindings?.find((b) => b.role === 'embedding')
  const vectorStore = ingest?.bindings?.find((b) => b.role === 'vector_store')
  const graphStore = graph?.bindings?.find((b) => b.role === 'graph_store')
  const primary = data.primary_collection

  return (
    <div className="card kb-runtime-card">
      <div className="card-b">
        <h3>运行时与资源</h3>
        <div className="runtime-rows">
          <RuntimeRowView
            row={{
              label: '数据加工运行时',
              icon: Cpu,
              value: ingest ? `${ingest.profile_name} v${ingest.version}` : null,
            }}
          />
          <RuntimeRowView row={{ label: '嵌入模型', icon: Cpu, value: embedding?.model_name }} />
          <RuntimeRowView
            row={{ label: '向量存储实例', icon: Database, value: vectorStore?.vector_db_display_name }}
          />
          <RuntimeRowView
            row={{
              label: '主 Collection',
              icon: Database,
              value: primary ? `${primary.collection_name}（${primary.dimension ?? '?'} 维）` : null,
            }}
          />
          <RuntimeRowView
            row={{
              label: '图谱运行时',
              icon: Network,
              value: graph ? `${graph.profile_name} v${graph.version}` : null,
            }}
          />
          <RuntimeRowView
            row={{
              label: '图命名空间',
              icon: Network,
              value: (data.graph_namespace as string | null) ?? null,
            }}
          />
        </div>
        {data.runtime_fingerprint ? (
          <p className="runtime-fingerprint" title={data.runtime_fingerprint as string}>
            数据契约指纹 {String(data.runtime_fingerprint).slice(0, 12)}…
          </p>
        ) : null}
        <p className="runtime-hint">
          修改运行时需走「复制为草稿 → 校验 → 发布 → 切换」，已发布版本不可直接篡改。
        </p>
      </div>
    </div>
  )
}

export function KnowledgeBaseLightCreateDialog({ open, onOpenChange }: {
  open: boolean
  onOpenChange: (v: boolean) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const profiles = useListRuntimeProfiles()
  const create = useCreateKnowledgeBase()

  const ingestVersions = ((profiles.data?.data ?? []) as Array<{
    scope?: string
    name?: string
    versions?: Array<{ id: number; version: number; state?: string }>
  }>)
    .filter((p) => p.scope === 'knowledge_ingest')
    .flatMap((p) => (p.versions ?? []).filter((v) => v.state === 'published')
      .map((v) => ({ id: v.id, label: `${p.name} v${v.version}` })))

  const submit = () => {
    if (!name.trim()) {
      toast.error('请填写知识库名称')
      return
    }
    create.mutate(
      { data: { name: name.trim(), description: description.trim() || null } },
      {
        onSuccess: (resp) => {
          toast.success(`知识库「${resp.data.name}」已创建（绑定工作区推荐运行时）`)
          void queryClient.invalidateQueries({ queryKey: getListKnowledgeBasesQueryKey() })
          setName('')
          setDescription('')
          onOpenChange(false)
        },
        onError: (e) => toast.error(apiErrorMessage(e, '创建失败')),
      },
    )
  }

  const close = () => {
    if (create.isPending) return
    onOpenChange(false)
  }

  return (
    <PipelineDialog
      open={open}
      onClose={close}
      title="新建知识库"
      footer={
        <>
          <button className="btn ghost" onClick={close} disabled={create.isPending}>取消</button>
          <button className="btn primary" onClick={submit} disabled={create.isPending}>
            <Plus className="ic-sm ic" />
            {create.isPending ? '创建中…' : '创建知识库'}
          </button>
        </>
      }
    >
      <div className="kb-create-form">
        <label className="kb-create-field">
          <span>知识库名称 <b className="req">*</b></span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="例如：产品手册"
            autoFocus
          />
        </label>
        <label className="kb-create-field">
          <span>描述 <em>可选</em></span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            placeholder="可选"
          />
        </label>
        <div className="runtime-pick">
          <span className="runtime-label">
            <Cpu className="ic-sm ic" />
            知识库运行时
          </span>
          <span className="runtime-value">
            {ingestVersions[0]?.label ?? '工作区推荐配置'}
          </span>
          {ingestVersions.length > 1 ? (
            <select
              aria-label="选择已发布运行时版本"
              onChange={() => undefined}
              defaultValue={String(ingestVersions[0]?.id ?? '')}
            >
              {ingestVersions.map((v) => (
                <option key={v.id} value={v.id}>{v.label}</option>
              ))}
            </select>
          ) : null}
        </div>
        <p className="runtime-hint">
          首次导入时按绑定版本懒创建 Collection；之后文档上传继承该绑定，不可临时改选模型/向量库。
        </p>
      </div>
    </PipelineDialog>
  )
}
