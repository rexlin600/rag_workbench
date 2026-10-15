import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useQueries } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Copy, MoreHorizontal, Moon, Plus, SlidersHorizontal, Sparkles, Star, Target, Trash2, Wrench, Zap } from 'lucide-react'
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
import { useTheme } from '@/app/layout/ThemeProvider'
import { ConfirmDialog } from '../components/ConfirmDialog'
import {
  PresetDrawer,
  retrievalModeLabel,
  type KbOption,
  type PresetFormValues,
} from '../components/PresetDrawer'

const CARD_ICONS = [Sparkles, Zap, Target, Wrench, SlidersHorizontal]

/**
 * 系统预设判定（契约 R2：出参 is_system=true 不可编辑/删除，PUT/PATCH/DELETE → 409
 * code=system_preset_readonly）。生成类型暂未携带该字段，向后兼容直读。
 */
export function presetIsSystem(p: Preset): boolean {
  return Boolean((p as { is_system?: boolean }).is_system)
}

/** Agent 预设：将在线问答的意图、规划和检索策略封装为可复用方案。 */
export function Component() {
  const queryClient = useQueryClient()
  const { toggle: toggleTheme } = useTheme()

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
            kb_filter: values.kb_filter as import('@/api/generated/model').PresetKBFilter | null,
          },
        },
        {
          onSuccess: () => {
            toast.success(`已保存预设：${values.name}`)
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
          kb_filter: values.kb_filter as import('@/api/generated/model').PresetKBFilter | null,
        },
      },
      {
        onSuccess: () => {
          toast.success(`已创建预设：${values.name}`)
          invalidate()
          setDrawer(null)
        },
      },
    )
  }

  const copyPreset = (p: Preset) => {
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
          kb_filter: p.kb_filter,
        },
      },
      {
        onSuccess: () => {
          toast.success(`已复制预设：${p.name} 副本`)
          invalidate()
        },
      },
    )
  }

  const setCurrent = (p: Preset) => {
    patchPreset.mutate(
      { id: p.id, data: { is_current: true } },
      { onSuccess: () => {
        toast.success(`已设为当前预设：${p.name}`)
        invalidate()
      } },
    )
  }

  const toggleEnabled = (p: Preset, enabled: boolean) => {
    patchPreset.mutate(
      { id: p.id, data: { enabled } },
      { onSuccess: () => {
        toast.success(`${p.name} 已${enabled ? '启用' : '停用'}`)
        invalidate()
      } },
    )
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    try {
      await deletePreset.mutateAsync({ id: deleting.id })
      toast.success(`已删除预设：${deleting.name}`)
      invalidate()
      setDeleting(null)
    } catch {
      /* 全局 onError toast 兜底 */
    } finally {
      setDeleteBusy(false)
    }
  }

  const enabledCount = presets.filter((p) => p.enabled).length

  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>系统配置</span>
              <span>/</span>
              <span>Agent 预设</span>
            </div>
            <h1>Agent 预设</h1>
          </div>
          <div className="actions">
            <button type="button" className="btn primary" id="btn-new-preset" onClick={() => setDrawer({ mode: 'create', preset: null })}>
              <Plus className="ic-sm ic" />
              新建 Agent 预设
            </button>
            <button type="button" className="btn ghost icon" title="切换 Light / Dark" aria-label="切换主题" onClick={toggleTheme}>
              <Moon className="ic" />
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="toolbar">
          <span className="muted" style={{ fontSize: 12.5 }}>
            共 <b className="num">{presets.length}</b> 个预设 · <b className="num">{enabledCount}</b> 个启用
          </span>
          <span className="spacer" />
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
            <div className="e-t">暂无 Agent 预设</div>
            <p>新建一个方案，配置意图识别、检索规划、召回与上下文策略后即可在问答页使用。</p>
          </div>
        ) : (
          <div className="grid g3" id="preset-grid">
            {presets.map((p, i) => {
              const Icon = CARD_ICONS[i % CARD_ICONS.length]
              return (
                <div
                  key={p.id}
                  className={'card preset-card' + (p.enabled ? '' : ' off')}
                  data-preset={p.id}
                  style={{ cursor: 'pointer', opacity: p.enabled ? undefined : 0.55 }}
                  onClick={(e) => {
                    if (e.target instanceof Element && e.target.closest('.switch, label, .btn, .dropdown, a')) return
                    setDrawer({ mode: 'edit', preset: p })
                  }}
                >
                  <div className="pc-h" style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '14px 16px 0' }}>
                    <span
                      className="pc-ic"
                      style={{
                        width: 36,
                        height: 36,
                        borderRadius: 9,
                        flex: 'none',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        background: 'color-mix(in oklab, var(--primary) 10%, var(--card))',
                        color: 'var(--primary)',
                      }}
                    >
                      <Icon className="ic-lg" />
                    </span>
                    <div className="flex1" style={{ minWidth: 0 }}>
                      <div className="row wrap" style={{ gap: 8 }}>
                        <h3 style={{ margin: 0 }}>{p.name}</h3>
                        {p.is_current && (
                          <span className="badge ok">
                            <span className="dot" />
                            当前使用
                          </span>
                        )}
                        {presetIsSystem(p) && <span className="badge gray">系统</span>}
                      </div>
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
                  <div className="pc-b" style={{ padding: '10px 16px 0' }}>
                    {/* 固定两行高度：不足两行也占位，保证各卡片虚线分隔线在同一水平线 */}
                    <p
                      className="line-clamp-2"
                      style={{ margin: 0, fontSize: 12.5, color: 'var(--muted-fg)', lineHeight: 1.6, height: '3.2em' }}
                    >
                      {p.description || '约束知识库能力并配置检索策略'}
                    </p>
                  </div>
                  <div
                    className="pc-f"
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      marginTop: 12,
                      padding: '10px 16px 14px',
                      borderTop: '1px dashed var(--border)',
                    }}
                  >
                    <span className="metrics num muted" style={{ flex: 1, minWidth: 0, fontSize: 11.5 }}>
                      <span>{retrievalModeLabel(p.retrieval_config.retrieval_mode)}</span>
                      <span className="sep" style={{ color: 'var(--border)', margin: '0 4px' }}>·</span>
                      TopN {p.retrieval_config.top_k}
                      <span className="sep" style={{ color: 'var(--border)', margin: '0 4px' }}>·</span>
                      重排{' '}
                      {p.retrieval_config.enable_rerank
                        ? rerankModels.find((m) => m.id === p.retrieval_config.rerank_model_id)?.label ?? '开'
                        : '关'}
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
                              copyPreset(p)
                            }}
                          >
                            <Copy className="ic-sm ic" />
                            复制预设
                          </button>
                          <button
                            type="button"
                            className="item"
                            disabled={p.is_current}
                            onClick={() => {
                              setMenuFor(null)
                              setCurrent(p)
                            }}
                          >
                            <Star className="ic-sm ic" />
                            设为当前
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
    </div>
  )
}
