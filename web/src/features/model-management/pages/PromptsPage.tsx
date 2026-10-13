/**
 * PromptsPage — /models/prompts（原型 prompt-templates.html）。
 * 模糊搜索 + 类型下拉（契约 ListPromptsParams 无 q/type，过滤在当前页内做）+
 * 分页 20/页（服务端）+ 10 类型胶囊；PromptEditor 系统/用户双段 + 变量提取/速插 +
 * 试运行（契约无运行端点 → 置灰提示）+ 批量删除/启停（useBatchPrompts）。
 */
import '@/features/model-management/model-mgmt.css'
import { CircleHelp, Pencil, Play, Plus, Save, Search, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useBatchPrompts,
  useCreatePrompt,
  useDeletePrompt,
  useListPrompts,
  useSetPromptStatus,
  useUpdatePrompt,
} from '@/api/generated/model-management/model-management'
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
import { ModelMgmtDrawer } from '../components/ModelMgmtOverlay'
import { ModelMgmtPager } from '../components/ModelMgmtPager'
import { ModelMgmtPromptTypePill } from '../components/ModelMgmtPills'

const PAGE_SIZE = 20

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
  if (!open) return null
  return (
    <>
      <div className="mask" />
      <div className="dialog" data-open="" role="dialog" aria-label={title}>
        <div className="dialog-h">
          <Trash2 className="ic-lg" style={{ color: 'var(--destructive)' }} />
          <h3>{title}</h3>
        </div>
        <div className="dialog-b">{message}</div>
        <div className="dialog-f">
          <button type="button" className="btn" onClick={onCancel}>
            取消
          </button>
          <button type="button" className="btn danger" disabled={busy} onClick={onConfirm}>
            {confirmText}
          </button>
        </div>
      </div>
    </>
  )
}

export function Component() {
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [selected, setSelected] = useState<number[]>([])
  const [editor, setEditor] = useState<{ editing: PromptView | null } | null>(null)
  const [deleting, setDeleting] = useState<PromptView | null>(null)
  const [batchConfirm, setBatchConfirm] = useState<null | 'delete' | 'enable' | 'disable'>(null)

  const list = useListPrompts({ page, size: PAGE_SIZE })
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
          toast.success(`批量操作完成 · 影响 ${result.affected_count} 条`)
          setSelected([])
          setBatchConfirm(null)
          void invalidate()
        },
      },
    )
  }

  return (
    <div className="app-page mm">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>模型管理</span>
              <span>/</span>提示词模板
            </div>
            <h1>提示词模板</h1>
          </div>
          <div className="actions">
            <button type="button" className="btn primary" onClick={() => setEditor({ editing: null })}>
              <Plus className="ic ic-sm" />
              新建模板
            </button>
          </div>
        </div>
      </header>

      <main className="content">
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
          <span className="muted" style={{ fontSize: '12.5px' }}>
            共 {filtered.length} 个
          </span>
        </div>

        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th style={{ width: 34 }} aria-label="选择" />
                <th>模板名</th>
                <th>类型</th>
                <th>变量</th>
                <th>版本</th>
                <th>语言</th>
                <th>状态</th>
                <th className="sortable">更新时间</th>
                <th style={{ width: 150 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const rawVars = Object.keys(r.variables ?? {})
                const displayVars = (
                  rawVars.length ? rawVars : extractTemplateVars(r.system_prompt, r.user_prompt_template).map((v) => v.replace(/[{}]/g, ''))
                ).map((v) => (v.startsWith('{{') ? v : `{{${v}}}`))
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
                      <div className="mono truncate vars-cell">{displayVars.join(' ') || '—'}</div>
                    </td>
                    <td>
                      <span className="badge neutral">{r.version || 'v1'}</span>
                    </td>
                    <td>{promptLanguageLabel(r.language)}</td>
                    <td>
                      {r.is_enabled === false ? (
                        <button type="button" className="badge neutral" style={{ cursor: 'pointer' }} onClick={() =>
                          setStatus.mutate(
                            { id: r.id, data: { enabled: true } },
                            { onSuccess: () => { toast.success(`已启用：${r.template_name}`); void invalidate() } },
                          )
                        }>
                          已停用 · 点击启用
                        </button>
                      ) : (
                        <button type="button" className="badge ok" style={{ cursor: 'pointer' }} onClick={() =>
                          setStatus.mutate(
                            { id: r.id, data: { enabled: false } },
                            { onSuccess: () => { toast.success(`已停用：${r.template_name}`); void invalidate() } },
                          )
                        }>
                          <span className="dot" />
                          启用中 · 点击停用
                        </button>
                      )}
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

        <ModelMgmtPager total={total} page={page} onPageChange={setPage} />
      </main>

      {editor ? (
        <PromptEditor
          open
          editing={editor.editing}
          busy={create.isPending || update.isPending}
          onClose={() => setEditor(null)}
          onSubmit={async (body) => {
            if (editor.editing) {
              await update.mutateAsync({ id: editor.editing.id, data: body })
              toast.success(`模板已保存：${body.template_name} · 生成新版本 ${body.version ?? nextVersion(editor.editing.version)}`)
            } else {
              await create.mutateAsync({ data: body })
              toast.success(`模板已创建：${body.template_name}（${promptTypeMeta(body.template_type).label} · ${body.version || 'v1.0'}）`)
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
                toast.success(`已删除：${deleting.template_name}`)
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
    </div>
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

  const meta = promptTypeMeta(draft.templateType)
  const duo = meta.duo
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

  /** 在系统提示词光标处插入 {{var}}（变量速插 chips） */
  const insertVar = (v: string) => {
    const ta = document.getElementById('mm-pt-system') as HTMLTextAreaElement | null
    if (!ta) return
    const s = ta.selectionStart ?? ta.value.length
    const e = ta.selectionEnd ?? ta.value.length
    const next = ta.value.slice(0, s) + v + ta.value.slice(e)
    patch({ systemPrompt: next })
    requestAnimationFrame(() => {
      ta.focus()
      ta.selectionStart = ta.selectionEnd = s + v.length
    })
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
          {/* 契约未提供试运行端点（仅 prompts/optimize 优化），按钮置灰并提示 */}
          <button type="button" className="btn" disabled title="试运行端点待后端契约提供（当前仅提供 /prompts/optimize 优化）">
            <Play className="ic ic-sm" />
            试运行
          </button>
          <button type="button" className="btn primary" disabled={busy} onClick={() => void save()}>
            <Save className="ic ic-sm" />
            保存
          </button>
        </>
      }
    >
      <div className="grid" style={{ gridTemplateColumns: '2fr 1fr', gap: 12 }}>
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
        <span className="help">
          类型决定模板的使用位置；{PROMPT_TYPES.filter((t) => t.duo).map((t) => t.label).join(' / ')} 需同时维护用户提示词。
        </span>
      </div>

      <div className="field">
        <span className="label">系统提示词</span>
        <textarea
          id="mm-pt-system"
          className="textarea mono"
          rows={6}
          value={draft.systemPrompt}
          onChange={(e) => patch({ systemPrompt: e.target.value })}
        />
        <div className="row wrap var-chips" style={{ gap: 6, marginTop: 6 }}>
          <span className="muted" style={{ fontSize: 12 }}>
            点击插入变量：
          </span>
          {['{{context}}', '{{history}}', '{{question}}'].map((v) => (
            <code key={v} onClick={() => insertVar(v)}>
              {v}
            </code>
          ))}
        </div>
        <span className="help">变量使用 {'{{ }}'} 声明，运行时由检索和对话上下文自动填充。</span>
      </div>

      {duo ? (
        <div className="field">
          <span className="label">用户提示词</span>
          <textarea
            className="textarea mono"
            rows={3}
            aria-label="用户提示词"
            value={draft.userPrompt}
            onChange={(e) => patch({ userPrompt: e.target.value })}
          />
          <span className="help">仅类型为「{PROMPT_TYPES.filter((t) => t.duo).map((t) => t.label).join(' / ')}」时显示并填写；留空则直接透传用户输入</span>
        </div>
      ) : null}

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

      <div className="field" style={{ marginBottom: 0 }}>
        <span className="help" style={{ marginTop: 0 }}>
          提示词全局公用，不与具体模型绑定（渲染时由问答编排决定模型）。
        </span>
      </div>
    </ModelMgmtDrawer>
  )
}
