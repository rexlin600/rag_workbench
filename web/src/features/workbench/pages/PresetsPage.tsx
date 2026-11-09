import { RefreshButton } from '@/components/mgmt-bits'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useQueries } from '@tanstack/react-query'
import { ArrowDownUp, Copy, Layers, MessageSquareText, MoreHorizontal, Plus, Route, SlidersHorizontal, Sparkles, Target, Trash2, Wrench, Workflow } from 'lucide-react'
import type { Preset } from '@/api/generated/model'
import {
  getListPresetsQueryKey,
  useCreatePreset,
  useDeletePreset,
  useListPresets,
  usePatchPreset,
  useUpdatePreset,
} from '@/api/generated/qa/qa'
import { useListLlmConfigs, useListPrompts, useListRerankConfigs, useListVectorStores } from '@/api/generated/model-management/model-management'
import { getListVectorCollectionsQueryOptions } from '@/api/generated/pipeline/pipeline'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { QaFlowDialog } from '../components/QaFlowDialog'
import {
  PresetDrawer,
  retrievalModeLabel,
  type KbOption,
  type PresetFormValues,
} from '../components/PresetDrawer'
import '@/features/system/styles.css'

const CARD_ICONS = [Sparkles, Target, Wrench, SlidersHorizontal, Layers]

/**
 * 系统预设判定（契约 R2：出参 is_system=true 不可编辑/删除，PUT/PATCH/DELETE → 409
 * code=system_preset_readonly）。生成类型暂未携带该字段，向后兼容直读。
 */
export function presetIsSystem(p: Preset): boolean {
  return Boolean((p as { is_system?: boolean }).is_system)
}

/** 问答预设：将在线问答的意图、规划和检索策略封装为可复用方案。 */
export function Component() {
  const queryClient = useQueryClient()

  const presetsQuery = useListPresets()
  const presets = presetsQuery.data?.data ?? []

  // 知识库选项：向量库 stores → 各 store 的 collections（embedding / 维度来自 collection 元数据）
  const storesQuery = useListVectorStores({ page: 1, size: 50 })
  const stores = storesQuery.data?.data.items ?? []
  const collectionQueries = useQueries({
    queries: stores
      .filter((s) => s.provider && s.vector_db_name)
      .map((s) => getListVectorCollectionsQueryOptions(s.provider, s.vector_db_name, { page: 1, size: 100 })),
  })
  const kbOptions: KbOption[] = useMemo(
    () =>
      collectionQueries.flatMap((q) => {
        const items = (q.data?.data?.items ?? []) as unknown as Array<Record<string, unknown>>
        const meta = q.data?.data as unknown as { provider?: string; db?: string }
        return items.map((c) => {
          const name = String(c.name ?? '')
          const id = typeof c.id === 'number' ? c.id : undefined
          const embedding = String(c.embedding_model ?? c.embedding_provider ?? '—')
          const dimension = typeof c.dimension === 'number' ? c.dimension : null
          return {
            id,
            key: `${meta.provider ?? ''}/${meta.db ?? ''}/${name}`,
            name,
            embedding,
            dimension,
            provider: meta.provider ?? '',
            db: meta.db ?? '',
          }
        })
      }),
    [collectionQueries],
  )

  const rerankQuery = useListRerankConfigs({ page: 1, size: 100 })
  const rerankModels = useMemo(() => (rerankQuery.data?.data.items ?? [])
    .filter((c) => c.is_enabled !== false)
    .map((c) => ({ id: c.id, label: c.model_display_name || c.model_name, provider: c.provider })), [rerankQuery.data])
  const llmQuery = useListLlmConfigs({ page: 1, size: 200 })
  const llmOptions = useMemo(() => (llmQuery.data?.data.items ?? [])
    .filter((item) => item.is_enabled !== false)
    .map((item) => ({ id: item.id, label: item.model_display_name || item.model_name, provider: item.provider })), [llmQuery.data])
  const promptQuery = useListPrompts({ page: 1, size: 200 })
  const promptOptions = useMemo(() => (promptQuery.data?.data.items ?? [])
    .filter((item) => item.is_enabled !== false)
    .map((item) => ({ id: item.id, label: item.template_name, templateType: item.template_type })), [promptQuery.data])

  // ── 抽屉 / 弹窗状态 ──
  const [drawer, setDrawer] = useState<{ mode: 'create' | 'edit'; preset: Preset | null } | null>(null)
  const [flowView, setFlowView] = useState<{ presetId: number | null } | null>(null)
  const [deleting, setDeleting] = useState<Preset | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [menuFor, setMenuFor] = useState<number | null>(null)

  useEffect(() => {
    if (menuFor == null) return
    const close = () => setMenuFor(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuFor])

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: getListPresetsQueryKey() })
  }

  const createPreset = useCreatePreset()
  const updatePreset = useUpdatePreset()
  const patchPreset = usePatchPreset()
  const deletePreset = useDeletePreset()

  const submitDrawer = (values: PresetFormValues) => {
    if (drawer?.mode === 'edit' && drawer.preset) {
      const id = drawer.preset.id
      updatePreset.mutate(
        {
          id,
          data: {
            name: values.name,
            description: values.description || null,
            enabled: values.enabled,
            intent_config: values.intent_config,
            planner_config: values.planner_config,
            retrieval_config: values.retrieval_config,
            context_config: values.context_config,
            answer_config: values.answer_config,
            kb_filter: values.kb_filter as import('@/api/generated/model').PresetKBFilter | null,
          },
        },
        {
          onSuccess: () => {
            invalidate()
            setDrawer(null)
          },
        },
      )
      return
    }
    createPreset.mutate(
      {
        data: {
          name: values.name,
          description: values.description || undefined,
          enabled: values.enabled,
          intent_config: values.intent_config,
          planner_config: values.planner_config,
          retrieval_config: values.retrieval_config,
          context_config: values.context_config,
          answer_config: values.answer_config,
          kb_filter: values.kb_filter as import('@/api/generated/model').PresetKBFilter | null,
        },
      },
      {
        onSuccess: () => {
          invalidate()
          setDrawer(null)
        },
      },
    )
  }

  const copyPreset = (p: Preset) => {
    if (!p.answer_config) {
      // 历史迁移行可能缺应答节：创建（含复制）必填，先编辑补全再复制
      return
    }
    createPreset.mutate(
      {
        data: {
          name: `${p.name} 副本`,
          description: p.description ?? undefined,
          enabled: true,
          intent_config: p.intent_config,
          planner_config: p.planner_config,
          retrieval_config: p.retrieval_config,
          context_config: p.context_config,
          answer_config: p.answer_config,
          kb_filter: p.kb_filter,
        },
      },
      {
        onSuccess: () => {
          invalidate()
        },
      },
    )
  }

  /** 唯一启用开关：启用即接管问答生效位（后端同事务停用其余预设），停用则问答回落系统默认 */
  const toggleEnabled = (p: Preset, enabled: boolean) => {
    patchPreset.mutate(
      { id: p.id, data: { enabled } },
      { onSuccess: () => {
        invalidate()
      } },
    )
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    try {
      await deletePreset.mutateAsync({ id: deleting.id })
      invalidate()
      setDeleting(null)
    } catch {
      /* 全局 onError toast 兜底 */
    } finally {
      setDeleteBusy(false)
    }
  }

  // 生效判定与后端 resolve_effective_preset / 问答页同口径：is_current && enabled
  const isEffective = (p: Preset) => Boolean(p.is_current && p.enabled)
  const activePreset = presets.find(isEffective)

  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
<h1>问答预设</h1>
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn"
              id="btn-qa-flow"
              onClick={() => setFlowView({ presetId: null })}
            >
              <Workflow className="ic-sm ic" />
              问答流程
            </button>
            <button type="button" className="btn primary" id="btn-new-preset" onClick={() => setDrawer({ mode: 'create', preset: null })}>
              <Plus className="ic-sm ic" />
              新建问答预设
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="toolbar">
          <span className="muted" style={{ fontSize: 12.5 }}>
            共 <b className="num">{presets.length}</b> 个预设 · 全局仅一个启用 ·{' '}
            {activePreset ? (
              <>问答生效：<b style={{ color: 'var(--foreground)' }}>{activePreset.name}</b></>
            ) : (
              <>未启用任何预设，知识问答使用系统默认配置</>
            )}
          </span>
          <span className="spacer" />
          <RefreshButton queryKeys={['/api/v1/qa/presets']} />
        </div>

        {presetsQuery.isLoading ? (
          <div className="empty">
            <div className="e-t">加载预设中…</div>
          </div>
        ) : presets.length === 0 ? (
          <div className="empty">
            <div className="e-ic">
              <SlidersHorizontal className="ic-lg" />
            </div>
            <div className="e-t">暂无问答预设</div>
            <p>预设不再内置，请点击「新建问答预设」，手动配置意图识别、检索规划、召回与上下文策略后再使用。</p>
          </div>
        ) : (
          <div className="grid g3f" id="preset-grid">
            {presets.map((p, i) => {
              const Icon = CARD_ICONS[i % CARD_ICONS.length]
              const rerankLabel = p.retrieval_config.enable_rerank
                ? rerankModels.find((m) => m.id === p.retrieval_config.rerank_model_id)?.label ?? '开'
                : '关'
              return (
                <div
                  key={p.id}
                  className={'card mg-card' + (isEffective(p) ? ' is-current' : ' off')}
                  data-preset={p.id}
                  style={{ cursor: 'pointer' }}
                  onClick={(e) => {
                    if (e.target instanceof Element && e.target.closest('.switch, label, .btn, .dropdown, a')) return
                    setDrawer({ mode: 'edit', preset: p })
                  }}
                >
                  <div className="mg-h">
                    <span className="mg-ic">
                      <Icon className="ic-lg" aria-hidden />
                    </span>
                    <div className="mg-t">
                      <div className="row wrap" style={{ gap: 6 }}>
                        <h3 className="truncate">{p.name}</h3>
                        {isEffective(p) && (
                          <span className="badge ok">
                            <span className="dot" />
                            问答生效中
                          </span>
                        )}
                        {presetIsSystem(p) && <span className="badge gray">系统</span>}
                      </div>
                      <span className="mg-code">QA Preset · {retrievalModeLabel(p.retrieval_config.retrieval_mode)}</span>
                    </div>
                    <label title="启用 / 停用">
                      <input
                        type="checkbox"
                        role="switch"
                        className="switch"
                        checked={p.enabled}
                        aria-label={`启用 ${p.name}`}
                        onChange={(e) => toggleEnabled(p, e.target.checked)}
                      />
                    </label>
                  </div>
                  <div className="mg-b">
                    <p>{p.description || '约束知识库能力并配置检索策略'}</p>
                    <div className="mg-chips">
                      <span className="mg-chip tint">
                        <MessageSquareText aria-hidden />
                        应答 {promptOptions.find((t) => t.id === p.answer_config?.prompt_template_id)?.label ?? '默认话术'}
                      </span>
                      <span className="mg-chip tint">
                        <Route aria-hidden />
                        {retrievalModeLabel(p.retrieval_config.retrieval_mode)}
                      </span>
                      <span className="mg-chip">
                        <Layers aria-hidden />
                        TopN <span className="num">{p.retrieval_config.top_k}</span>
                      </span>
                      <span className={'mg-chip' + (p.retrieval_config.enable_rerank ? ' on' : ' dim')}>
                        <ArrowDownUp aria-hidden />
                        重排 {rerankLabel}
                      </span>
                    </div>
                  </div>
                  <div className="mg-foot">
                    <span className="hint">
                      {isEffective(p) ? '知识问答使用此配置 · 点击卡片编辑' : '点击开关启用为生效预设'}
                    </span>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => setDrawer({ mode: 'edit', preset: p })}
                    >
                      配置
                    </button>
                    <div className="dropdown" style={{ position: 'relative' }}>
                      <button
                        type="button"
                        className="btn icon sm ghost"
                        aria-label={`更多操作 ${p.name}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          setMenuFor(menuFor === p.id ? null : p.id)
                        }}
                      >
                        <MoreHorizontal className="ic" />
                      </button>
                      {menuFor === p.id && (
                        <div className="menu" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            className="item"
                            onClick={() => {
                              setMenuFor(null)
                              setFlowView({ presetId: p.id })
                            }}
                          >
                            <Workflow className="ic-sm ic" />
                            查看流程
                          </button>
                          <button
                            type="button"
                            className="item"
                            onClick={() => {
                              setMenuFor(null)
                              copyPreset(p)
                            }}
                          >
                            <Copy className="ic-sm ic" />
                            复制预设
                          </button>
                          <div className="sep" />
                          <button
                            type="button"
                            className="item danger"
                            disabled={presetIsSystem(p)}
                            title={presetIsSystem(p) ? '系统预设不可删除' : undefined}
                            onClick={() => {
                              setMenuFor(null)
                              setDeleting(p)
                            }}
                          >
                            <Trash2 className="ic-sm ic" />
                            删除预设
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </main>

      <PresetDrawer
        open={drawer != null}
        mode={drawer?.mode ?? 'create'}
        preset={drawer?.preset ?? null}
        kbOptions={kbOptions}
        llmOptions={llmOptions}
        promptOptions={promptOptions}
        rerankModels={rerankModels}
        saving={createPreset.isPending || updatePreset.isPending}
        onClose={() => setDrawer(null)}
        onSubmit={submitDrawer}
      />

      <ConfirmDialog
        open={deleting != null}
        title="删除预设"
        message={`将删除预设「${deleting?.name ?? ''}」；若为当前预设，删除后自动回退系统默认。`}
        confirmLabel="删除预设"
        busy={deleteBusy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
      />

      <QaFlowDialog
        open={flowView != null}
        presetId={flowView?.presetId ?? null}
        onOpenChange={(v) => { if (!v) setFlowView(null) }}
      />
    </div>
  )
}
