import { RefreshButton } from '@/components/mgmt-bits'
/**
 * PromptsPage — 提示词模板列表内容组件（原型 prompt-templates.html）。
 * R6 起嵌入独立页 /prompts（提示词管理，见 PromptsManagePage），无页头受控形态。
 * 模糊搜索 + 类型下拉（契约 ListPromptsParams 无 q/type，过滤在当前页内做；
 * 类型全集对齐后端 TEMPLATE_TYPE_CHOICES 1-20 + TEMPLATE_TYPE_SPECS 22）+
 * 分页服务端（每页可选 10/20/50/100/200，默认 10）+ 类型胶囊 + 启停 switch；PromptEditor 系统/用户双段始终展示 +
 * 变量提取/速插 + 批量删除/启停（useBatchPrompts）。
 */
import '@/features/model-management/model-mgmt.css'
import { Braces, CircleHelp, FileText, MessageSquareText, Pencil, Plus, Save, Search, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useBatchPrompts,
  useCreatePrompt,
  useCreatePromptOptimization,
  useDeletePrompt,
  useListLlmTasks,
  useListPrompts,
  useSetPromptStatus,
  useUpdatePrompt,
} from '@/api/generated/model-management/model-management'
import { Wand2 } from 'lucide-react'
import type { PromptView } from '@/api/generated/model'
import { formatDate } from '@/lib/format'
import {
  extractTemplateVars,
  nextVersion,
  promptLanguageLabel,
  promptTypeMeta,
  PROMPT_TYPES,
  slugifyTemplateCode,
} from '../lib/promptTypes'
import { ModelMgmtDrawer, ModelMgmtDialog } from '../components/ModelMgmtOverlay'
import { FormCard, Pill } from '@/components/form-kit'
import { ConfirmDialog as SharedConfirmDialog } from '@/features/workbench/components/ConfirmDialog'
import { ModelMgmtPager } from '../components/ModelMgmtPager'
import { ModelMgmtPromptTypePill } from '../components/ModelMgmtPills'

function ConfirmDialog({
  open,
  title,
  message,
  busy,
  onCancel,
  onConfirm,
  confirmText = '确认删除',
}: {
  open: boolean
  title: string
  message: string
  busy?: boolean
  onCancel: () => void
  onConfirm: () => void
  confirmText?: string
}) {
  // 居中确认统一走共享 ConfirmDialog（打断式确认不进抽屉）
  return (
    <SharedConfirmDialog
      open={open}
      title={title}
      message={message}
      confirmLabel={confirmText}
      busy={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    />
  )
}

export function PromptsPage() {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  /* 提示词管理默认每页 10 条（档位仍为 10/20/50/100/200） */
  const [size, setSize] = useState<number>(10)
  const [q, setQ] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [selected, setSelected] = useState<number[]>([])
  const [editor, setEditor] = useState<{ editing: PromptView | null } | null>(null)
  const [deleting, setDeleting] = useState<PromptView | null>(null)
  const [batchConfirm, setBatchConfirm] = useState<null | 'delete' | 'enable' | 'disable'>(null)

  const list = useListPrompts({ page, size })
  const rows: PromptView[] = list.data?.data?.items ?? []
  const total = list.data?.data?.total ?? 0

  const create = useCreatePrompt()
  const update = useUpdatePrompt()
  const del = useDeletePrompt()
  const setStatus = useSetPromptStatus()
  const batch = useBatchPrompts()

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['/api/v1/prompts'] })

  /* 模糊搜索 + 类型下拉双条件 AND 过滤（当前页内，覆盖模板名/变量/类型/描述） */
  const filtered = rows.filter((r) => {
    if (typeFilter !== 'all' && promptTypeMeta(r.template_type).key !== typeFilter) return false
    if (q) {
      const needle = q.trim().toLowerCase()
      const hay = `${r.template_name} ${r.template_code} ${r.description ?? ''} ${Object.keys(r.variables ?? {}).join(' ')} ${promptTypeMeta(r.template_type).label}`.toLowerCase()
      if (!hay.includes(needle)) return false
    }
    return true
  })

  const toggleSelect = (id: number, on: boolean) =>
    setSelected((s) => (on ? Array.from(new Set([...s, id])) : s.filter((x) => x !== id)))

  const runBatch = (op: 'delete' | 'toggle', enabled?: boolean) => {
    batch.mutate(
      { data: { op, ids: selected, enabled } },
      {
        onSuccess: (resp) => {
          const result = resp.data
          setSelected([])
          setBatchConfirm(null)
          void invalidate()
        },
      },
    )
  }

  return (
    <>
      <div className="toolbar" style={{ marginBottom: 14 }}>
          <div className="search-wrap" style={{ width: 260 }}>
            <Search className="ic" />
            <input
              className="input with-ic"
              placeholder="搜索模板名 / 变量 / 类型…"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setPage(1)
              }}
            />
          </div>
          <select
            className="select"
            style={{ width: 150 }}
            aria-label="类型筛选"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
          >
            <option value="all">全部类型</option>
            {PROMPT_TYPES.map((t) => (
              <option key={t.key} value={t.key}>
                {t.label}
              </option>
            ))}
          </select>
          {selected.length > 0 ? (
            <>
              <span className="badge info">已选 {selected.length}</span>
              <button type="button" className="btn sm" onClick={() => setBatchConfirm('enable')}>
                批量启用
              </button>
              <button type="button" className="btn sm" onClick={() => setBatchConfirm('disable')}>
                批量停用
              </button>
              <button type="button" className="btn sm danger" onClick={() => setBatchConfirm('delete')}>
                批量删除
              </button>
              <button type="button" className="btn sm ghost" aria-label="清除选择" onClick={() => setSelected([])}>
                <X className="ic ic-sm" />
              </button>
            </>
          ) : null}
          <span className="spacer" />
          <RefreshButton queryKeys={['/api/v1/prompts']} />
          <span className="muted" style={{ fontSize: '12.5px' }}>
            共 {filtered.length} 个
          </span>
          <button type="button" className="btn primary" onClick={() => setEditor({ editing: null })}>
            <Plus className="ic ic-sm" />
            新建模板
          </button>
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th style={{ width: 34 }} aria-label="选择" />
                <th>模板名</th>
                <th>类型</th>
                <th>版本</th>
                <th>语言</th>
                <th>状态</th>
                <th className="sortable">更新时间</th>
                <th style={{ width: 150 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                return (
                  <tr key={r.id}>
                    <td>
                      <input
                        type="checkbox"
                        className="checkbox"
                        aria-label={`选择 ${r.template_name}`}
                        checked={selected.includes(r.id)}
                        onChange={(e) => toggleSelect(r.id, e.target.checked)}
                      />
                    </td>
                    <td>
                      <div className="cell-main">{r.template_name}</div>
                      <div className="cell-sub">{r.description || r.template_code}</div>
                    </td>
                    <td>
                      <ModelMgmtPromptTypePill code={r.template_type} />
                    </td>
                    <td>
                      <span className="badge neutral">{r.version || 'v1'}</span>
                    </td>
                    <td>{promptLanguageLabel(r.language)}</td>
                    <td>
                      <span className="row" style={{ gap: 8 }}>
                        <input
                          type="checkbox"
                          className="switch"
                          role="switch"
                          aria-label={`${r.is_enabled === false ? '启用' : '停用'} ${r.template_name}`}
                          checked={r.is_enabled !== false}
                          disabled={setStatus.isPending}
                          onChange={(e) => {
                            const enabled = e.target.checked
                            setStatus.mutate(
                              { id: r.id, data: { enabled } },
                              {
                                onSuccess: () => {
                                  void invalidate()
                                },
                              },
                            )
                          }}
                        />
                        <span className="muted" style={{ fontSize: 12.5 }}>
                          {r.is_enabled === false ? '已停用' : '启用中'}
                        </span>
                      </span>
                    </td>
                    <td className="num">{formatDate(r.updated_at ?? r.created_at ?? null)}</td>
                    <td>
                      <div className="row" style={{ gap: 8 }}>
                        <button type="button" className="op-link" title="编辑" onClick={() => setEditor({ editing: r })}>
                          <Pencil className="ic ic-sm" />
                          <span>编辑</span>
                        </button>
                        <button type="button" className="op-link danger" title="删除" onClick={() => setDeleting(r)}>
                          <Trash2 className="ic ic-sm" />
                          <span>删除</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {filtered.length === 0 ? (
            <div className="empty">
              <div className="e-ic">
                <CircleHelp className="ic" />
              </div>
              <div className="e-t">无匹配的模板</div>
              <p>可调整搜索关键词或切换类型筛选，也可新建一个模板。</p>
              <button type="button" className="btn primary sm" onClick={() => setEditor({ editing: null })}>
                <Plus className="ic ic-sm" />
                新建模板
              </button>
            </div>
          ) : null}
        </div>

        <ModelMgmtPager
          total={total}
          page={page}
          size={size}
          onPageChange={setPage}
          onSizeChange={(s) => { setSize(s); setPage(1) }}
        />

      {editor ? (
        <PromptEditor
          open
          editing={editor.editing}
          busy={create.isPending || update.isPending}
          onClose={() => setEditor(null)}
          onSubmit={async (body) => {
            if (editor.editing) {
              await update.mutateAsync({ id: editor.editing.id, data: body })
            } else {
              await create.mutateAsync({ data: body })
            }
            await invalidate()
            setEditor(null)
          }}
        />
      ) : null}

      <ConfirmDialog
        open={!!deleting}
        title="删除模板"
        message={`确认删除模板「${deleting?.template_name ?? ''}」？该操作不可恢复。`}
        busy={del.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) return
          del.mutate(
            { id: deleting.id },
            {
              onSuccess: () => {
                setDeleting(null)
                void invalidate()
              },
            },
          )
        }}
      />

      <ConfirmDialog
        open={batchConfirm === 'delete'}
        title="批量删除"
        message={`确认删除选中的 ${selected.length} 个模板？该操作不可恢复。`}
        busy={batch.isPending}
        onCancel={() => setBatchConfirm(null)}
        onConfirm={() => runBatch('delete')}
      />
      <ConfirmDialog
        open={batchConfirm === 'enable' || batchConfirm === 'disable'}
        title={batchConfirm === 'enable' ? '批量启用' : '批量停用'}
        message={`确认${batchConfirm === 'enable' ? '启用' : '停用'}选中的 ${selected.length} 个模板？`}
        busy={batch.isPending}
        onCancel={() => setBatchConfirm(null)}
        onConfirm={() => runBatch('toggle', batchConfirm === 'enable')}
        confirmText="确认"
      />
    </>
  )
}

/* ================= PromptEditor 抽屉 ================= */

interface EditorDraft {
  templateCode: string
  templateName: string
  templateType: number
  systemPrompt: string
  userPrompt: string
  description: string
}

function PromptEditor({
  open,
  editing,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean
  editing: PromptView | null
  busy?: boolean
  onClose: () => void
  onSubmit: (body: {
    template_code: string
    template_name: string
    template_type: number
    language: number
    version: string
    system_prompt: string | null
    user_prompt_template: string
    variables: Record<string, unknown>
    description: string | null
  }) => Promise<void>
}) {
  const editingId = editing?.id ?? null
  const [draft, setDraft] = useState<EditorDraft>(() => ({
    templateCode: editing?.template_code ?? '',
    templateName: editing?.template_name ?? '',
    templateType: editing?.template_type ?? 1,
    systemPrompt: editing?.system_prompt ?? '',
    userPrompt: editing?.user_prompt_template ?? '',
    description: editing?.description ?? '',
  }))
  const [seeded, setSeeded] = useState<number | null>(editingId)

  if (open && seeded !== editingId) {
    setSeeded(editingId)
    setDraft({
      templateCode: editing?.template_code ?? '',
      templateName: editing?.template_name ?? '',
      templateType: editing?.template_type ?? 1,
      systemPrompt: editing?.system_prompt ?? '',
      userPrompt: editing?.user_prompt_template ?? '{{question}}',
      description: editing?.description ?? '',
    })
  }

  const patch = (p: Partial<EditorDraft>) => setDraft((d) => ({ ...d, ...p }))

  /* 变量表：从系统 + 用户双段文本提取（保序去重） */
  const vars = extractTemplateVars(draft.systemPrompt, draft.userPrompt)
  const varUsage = (v: string): string =>
    draft.systemPrompt.includes(v) && draft.userPrompt.includes(v)
      ? '系统 + 用户提示词'
      : draft.systemPrompt.includes(v)
        ? '系统提示词'
        : draft.userPrompt.includes(v)
          ? '用户提示词'
          : '—'

  const varExample: Record<string, string> = {
    '{{context}}': '检索上下文 Top-8（向量 + 图谱合并去重）',
    '{{history}}': '最近 3 轮对话',
    '{{question}}': '用户本轮问题',
    '{{kb_scope}}': '知识库范围（kb id 清单）',
  }

  /** 在用户提示词光标处插入 {{var}}（变量速插 chips；变量契约在用户提示词侧，系统提示词须为静态文本） */
  const insertVar = (v: string) => {
    const ta = document.getElementById('mm-pt-user') as HTMLTextAreaElement | null
    if (!ta) return
    const s = ta.selectionStart ?? ta.value.length
    const e = ta.selectionEnd ?? ta.value.length
    const next = ta.value.slice(0, s) + v + ta.value.slice(e)
    patch({ userPrompt: next })
    requestAnimationFrame(() => {
      ta.focus()
      ta.selectionStart = ta.selectionEnd = s + v.length
    })
  }

  /* ===== 一键优化：调用「提示词优化」任务模型（POST /prompts/optimizations），弹窗对比后应用 ===== */
  const [optimizing, setOptimizing] = useState<null | 'system' | 'user'>(null)
  const [optResult, setOptResult] = useState<{ scope: 'system' | 'user'; original: string; optimized: string } | null>(null)
  const optimize = useCreatePromptOptimization()

  /* 「提示词优化」任务模型是否已配置并启用（未配置时优化入口不可用） */
  const llmTasks = useListLlmTasks()
  const optimizeTaskReady = (llmTasks.data?.data?.items ?? []).some((t) => t.task_type === 'prompt_optimize' && t.enabled !== false)

  const runOptimize = (scope: 'system' | 'user') => {
    const content = scope === 'system' ? draft.systemPrompt : draft.userPrompt
    if (!content.trim()) {
      toast.error(scope === 'system' ? '系统提示词为空，无法优化' : '用户提示词为空，无法优化')
      return
    }
    setOptimizing(scope)
    optimize.mutate(
      {
        data: {
          scope,
          content,
          template_type: draft.templateType,
          language: 1,
          description: draft.description || null,
          // 同模板另一侧提示词作为上下文，保持风格与占位符一致
          counterpart: scope === 'system' ? draft.userPrompt || null : draft.systemPrompt || null,
        },
      },
      {
        onSuccess: (resp) => {
          setOptimizing(null)
          setOptResult({
            scope,
            original: resp.data.original ?? content,
            optimized: resp.data.optimized ?? '',
          })
        },
        onError: () => {
          setOptimizing(null)
          toast.error('提示词优化失败，请确认「提示词优化」任务模型已配置并启用')
        },
      },
    )
  }

  const applyOptimized = () => {
    if (!optResult) return
    patch(optResult.scope === 'system' ? { systemPrompt: optResult.optimized } : { userPrompt: optResult.optimized })
    setOptResult(null)
    toast.success(`已应用优化后的${optResult.scope === 'system' ? '系统' : '用户'}提示词（保存后生成新版本）`)
  }

  const save = async () => {
    if (!draft.templateName.trim()) {
      toast.error('请填写模板名')
      return
    }
    if (!draft.userPrompt.trim() && !draft.systemPrompt.trim()) {
      toast.error('系统提示词与用户提示词至少填写一项')
      return
    }
    const version = editing ? nextVersion(editing.version) : 'v1.0'
    await onSubmit({
      template_code: (draft.templateCode.trim() || slugifyTemplateCode(draft.templateName)),
      template_name: draft.templateName.trim(),
      template_type: draft.templateType,
      language: 1,
      version,
      system_prompt: draft.systemPrompt || null,
      user_prompt_template: draft.userPrompt.trim() || '{{question}}',
      variables: Object.fromEntries(vars.map((v) => [v.replace(/[{}]/g, ''), varUsage(v)])),
      description: draft.description || null,
    })
  }

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      cards
      title="模板编辑"
      subtitle={
        editing
          ? `保存生成新版本（当前 ${editing.version || 'v1'} → ${nextVersion(editing.version)}）`
          : '新建模板 · 首版 v1.0'
      }
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="button" className="btn primary" disabled={busy} onClick={() => void save()}>
            <Save className="ic ic-sm" />
            保存
          </button>
        </>
      }
    >
      <FormCard icon={FileText} title="模板信息">
      <div className="form-grid c2">
        <div className="field">
          <label className="label" htmlFor="mm-pt-name">
            模板名 <span className="req">*</span>
          </label>
          <input
            id="mm-pt-name"
            className="input"
            value={draft.templateName}
            onChange={(e) => patch({ templateName: e.target.value })}
          />
        </div>
        <div className="field">
          <label className="label" htmlFor="mm-pt-type">
            类型
          </label>
          <select
            id="mm-pt-type"
            className="select"
            aria-label="模板类型"
            value={draft.templateType}
            onChange={(e) => patch({ templateType: Number.parseInt(e.target.value, 10) })}
          >
            {PROMPT_TYPES.map((t) => (
              <option key={t.code} value={t.code}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="field">
        <span className="label">标识码 template_code</span>
        <input
          className="input mono"
          placeholder="留空自动按模板名生成"
          value={draft.templateCode}
          onChange={(e) => patch({ templateCode: e.target.value })}
        />
        <span className="help">类型决定模板的使用位置与运行时变量契约。</span>
      </div>

      </FormCard>
      <FormCard icon={MessageSquareText} title="提示词内容">
      <div className="field">
        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
          <span className="label">系统提示词</span>
          <button
            type="button"
            className="btn sm ghost"
            title={optimizeTaskReady ? '调用「提示词优化」任务模型改写系统提示词' : '未配置「提示词优化」任务模型，请先在任务模型中配置'}
            disabled={!optimizeTaskReady || optimizing !== null || optimize.isPending}
            onClick={() => runOptimize('system')}
          >
            <Wand2 className="ic ic-sm" />
            {optimizing === 'system' ? '优化中…' : '一键优化'}
          </button>
        </div>
        <textarea
          id="mm-pt-system"
          className="textarea mono"
          rows={6}
          value={draft.systemPrompt}
          onChange={(e) => patch({ systemPrompt: e.target.value })}
        />
        <span className="help">系统提示词为静态背景说明，不能包含 {'{{var}}'} 变量（运行时契约校验）；留空则仅用用户提示词。</span>
      </div>

      <div className="field">
        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
          <span className="label">用户提示词</span>
          <button
            type="button"
            className="btn sm ghost"
            title={optimizeTaskReady ? '调用「提示词优化」任务模型改写用户提示词' : '未配置「提示词优化」任务模型，请先在任务模型中配置'}
            disabled={!optimizeTaskReady || optimizing !== null || optimize.isPending}
            onClick={() => runOptimize('user')}
          >
            <Wand2 className="ic ic-sm" />
            {optimizing === 'user' ? '优化中…' : '一键优化'}
          </button>
        </div>
        <textarea
          id="mm-pt-user"
          className="textarea mono"
          rows={3}
          aria-label="用户提示词"
          value={draft.userPrompt}
          onChange={(e) => patch({ userPrompt: e.target.value })}
        />
        <div className="row wrap var-chips" style={{ gap: 6, marginTop: 6 }}>
          <span className="cell-sub">点击插入变量：</span>
          {['{{context}}', '{{history}}', '{{question}}'].map((v) => (
            <code key={v} onClick={() => insertVar(v)}>
              {v}
            </code>
          ))}
        </div>
        <span className="help">变量使用 {'{{ }}'} 声明，运行时由检索和对话上下文自动填充；留空保存时回退为 {'{{question}}'}。</span>
      </div>

      </FormCard>
      <FormCard icon={Braces} title="变量契约" meta={<Pill>{vars.length} 个</Pill>}>
      <div className="field">
        <span className="label">变量</span>
        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>变量</th>
                <th>用于</th>
                <th>示例值</th>
              </tr>
            </thead>
            <tbody>
              {vars.length === 0 ? (
                <tr>
                  <td colSpan={3} className="muted">
                    暂无变量 — 在提示词中使用 {'{{var}}'} 声明
                  </td>
                </tr>
              ) : (
                vars.map((v) => (
                  <tr key={v}>
                    <td className="mono">{v}</td>
                    <td>{varUsage(v)}</td>
                    <td className="muted">{varExample[v] ?? '—'}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
      <div className="help" style={{ marginTop: 0 }}>
        提示词全局公用，不与具体模型绑定（渲染时由问答预设或任务模型配置决定模型）。
      </div>
      </FormCard>

      {/* 一键优化对比弹窗：左侧原文 / 右侧优化稿，确认后回填对应文本域 */}
      <ModelMgmtDialog
        open={!!optResult}
        onClose={() => setOptResult(null)}
        title="提示词优化对比"
        icon={<Wand2 className="ic" style={{ color: 'var(--primary, #4f46e5)' }} />}
        width={1200}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setOptResult(null)}>
              取消
            </button>
            <button type="button" className="btn primary" onClick={applyOptimized}>
              <Save className="ic ic-sm" />
              一键应用
            </button>
          </>
        }
      >
        {optResult ? (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <div>
              <div className="row" style={{ gap: 6, marginBottom: 6 }}>
                <span className="badge neutral">原文 · {optResult.scope === 'system' ? '系统提示词' : '用户提示词'}</span>
              </div>
              <textarea
                className="textarea mono"
                rows={24}
                readOnly
                aria-label="原提示词"
                value={optResult.original}
                style={{ width: '100%' }}
              />
            </div>
            <div>
              <div className="row" style={{ gap: 6, marginBottom: 6 }}>
                <span className="badge info">优化后 · {optResult.scope === 'system' ? '系统提示词' : '用户提示词'}</span>
              </div>
              <textarea
                className="textarea mono"
                rows={24}
                readOnly
                aria-label="优化后提示词"
                value={optResult.optimized}
                style={{ width: '100%' }}
              />
            </div>
          </div>
        ) : null}
      </ModelMgmtDialog>
    </ModelMgmtDrawer>
  )
}
