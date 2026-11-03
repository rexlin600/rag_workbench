/**
 * 任务模型（系统配置 → 任务模型）—— DB 驱动的动态任务类型管理。
 *
 * 类型列表来自 ai_llm_tasks 行（每 task_type 一条记录）：
 * - 内建三类（提示词优化 / 评测 LLM / 抽取 LLM）开箱即用（默认描述 + 默认参数）；
 * - 「新增任务类型」抽屉只提供内建类型（不支持自定义 key），已配置类型禁选（重复 → 409 兜底）。
 * 废除旧版「页面预设三类角色」的硬编码实现。
 */
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'
import { Bot, Boxes, FileText, Plus, RefreshCw } from 'lucide-react'
import type { LlmTaskView } from '@/api/generated/model'
import {
  getListLlmTasksQueryKey,
  useCreateLlmTask,
  useDeleteLlmTask,
  useListLlmConfigs,
  useListLlmTasks,
  useListPrompts,
  useUpdateLlmTask,
} from '@/api/generated/model-management/model-management'
import { LlmTaskDrawer } from '@/features/system/components/LlmRoleDrawer'
import {
  TASK_TYPE_CATALOG,
  bindingFromTask,
  taskTypeLabel,
  taskTypeMeta,
} from '@/features/system/llmRoles'
import type { TaskPayload } from '@/features/system/llmRoles'
import '@/features/system/styles.css'

/** 类型 → 图标（内建专用；历史自定义任务共用 Boxes） */
const TYPE_ICONS = new Map<string, typeof TASK_TYPE_CATALOG[number]['icon']>(TASK_TYPE_CATALOG.map((m) => [m.taskType, m.icon]))

/** llm_parameters → 卡片参数摘要 chips（仅展示已设置的键） */
const paramChips = (params: Record<string, unknown>): Array<{ key: string; text: string }> => {
  const chips: Array<{ key: string; text: string }> = []
  if (typeof params.temperature === 'number') chips.push({ key: 'temp', text: `temp ${params.temperature}` })
  if (typeof params.max_tokens === 'number') chips.push({ key: 'max', text: `max ${params.max_tokens}` })
  if (typeof params.timeout === 'number') chips.push({ key: 'timeout', text: `超时 ${params.timeout}s` })
  if (typeof params.max_retries === 'number') chips.push({ key: 'retry', text: `重试 ${params.max_retries}` })
  return chips
}

interface DrawerState {
  mode: 'create' | 'edit'
  task: LlmTaskView | null
  initialType?: string
}

/** 任务模型管理（DB 驱动）：已有任务卡片 + 内建未配置引导卡 + 新增任务抽屉。 */
export function Component() {
  const queryClient = useQueryClient()
  const tasksQuery = useListLlmTasks({ size: 100 })
  const llmQuery = useListLlmConfigs({ size: 200 })
  const promptQuery = useListPrompts({ size: 200 })
  const createMutation = useCreateLlmTask()
  const updateMutation = useUpdateLlmTask()
  const deleteMutation = useDeleteLlmTask()
  const [drawer, setDrawer] = useState<DrawerState | null>(null)

  const llms = useMemo(() => llmQuery.data?.data.items ?? [], [llmQuery.data])
  const prompts = useMemo(() => promptQuery.data?.data.items ?? [], [promptQuery.data])
  const llmById = useMemo(() => new Map(llms.map((item) => [item.id, item])), [llms])
  const promptById = useMemo(() => new Map(prompts.map((item) => [item.id, item])), [prompts])
  const tasks = useMemo(() => tasksQuery.data?.data.items ?? [], [tasksQuery.data])
  const taskByType = useMemo(
    () => new Map<string, LlmTaskView>(tasks.map((task) => [task.task_type, task])),
    [tasks],
  )
  const saving =
    createMutation.isPending || updateMutation.isPending || deleteMutation.isPending
  const refresh = () => queryClient.invalidateQueries({ queryKey: getListLlmTasksQueryKey() })
  const occupiedTypes = useMemo<string[]>(() => tasks.map((task) => String(task.task_type)), [tasks])
  const enabledCount = tasks.filter((task) => task.enabled !== false).length
  // 内建类型全部已配置时关闭新建入口（同类型仅一条；历史自定义类型行仍可编辑）
  const allBuiltinConfigured = TASK_TYPE_CATALOG.every((m) => occupiedTypes.includes(m.taskType))

  const describeError = (error: unknown): string | null => {
    const status = (error as AxiosError)?.response?.status
    if (status === 409) return '该任务类型已有配置，请刷新后直接编辑既有任务'
    const message = (error as AxiosError<{ message?: string }>)?.response?.data?.message
    return message ?? null
  }

  const onSubmit = async (payload: TaskPayload) => {
    try {
      if (drawer?.mode === 'edit' && drawer.task) {
        await updateMutation.mutateAsync({
          id: drawer.task.id,
          data: {
            name: payload.name,
            description: payload.description ?? undefined,
            llm_config_id: payload.llmConfigId,
            prompt_template_id: payload.promptTemplateId,
            llm_parameters: payload.params,
            enabled: payload.enabled,
          },
        })
        toast.success(`已保存：${payload.name}`)
      } else {
        await createMutation.mutateAsync({
          data: {
            task_type: payload.taskType as never,
            name: payload.name,
            description: payload.description ?? undefined,
            llm_config_id: payload.llmConfigId,
            prompt_template_id: payload.promptTemplateId,
            llm_parameters: payload.params,
            enabled: payload.enabled,
          },
        })
        toast.success(`已创建任务类型：${payload.taskType}`)
      }
      setDrawer(null)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
      await refresh()
    }
  }

  const onToggle = async (task: LlmTaskView) => {
    const next = task.enabled === false
    try {
      await updateMutation.mutateAsync({
        id: task.id,
        data: {
          name: task.name,
          description: task.description ?? undefined,
          llm_config_id: task.llm_config_id,
          prompt_template_id: task.prompt_template_id,
          llm_parameters: task.llm_parameters ?? {},
          enabled: next,
        },
      })
      toast.success(next ? `已启用：${taskTypeLabel(task.task_type)}` : `已停用：${taskTypeLabel(task.task_type)}（消费方按未配置回退）`)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
      await refresh()
    }
  }

  const onRemove = async (task: LlmTaskView) => {
    if (!window.confirm(`删除「${taskTypeLabel(task.task_type)}」任务配置？删除后消费方按未配置回退，任务类型可重新创建。`)) return
    try {
      await deleteMutation.mutateAsync({ id: task.id })
      toast.success(`已删除：${taskTypeLabel(task.task_type)}`)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
    }
  }

  const renderTaskCard = (task: LlmTaskView) => {
    const label = taskTypeLabel(task.task_type)
    const binding = bindingFromTask(task)
    const Icon = TYPE_ICONS.get(task.task_type) ?? Boxes
    const llm = llmById.get(binding.llmConfigId ?? -1)
    const prompt = promptById.get(binding.promptTemplateId ?? -1)
    const enabled = task.enabled !== false
    const chips = paramChips(binding.params)
    return (
      <div className={'card mg-card' + (enabled ? '' : ' off')} key={task.id}>
        <div className="mg-h">
          <span className="mg-ic">
            <Icon className="ic-lg" aria-hidden />
          </span>
          <div className="mg-t">
            <div className="row wrap" style={{ gap: 6 }}>
              <h3 className="truncate">{label}</h3>
              {!taskTypeMeta(task.task_type) && <span className="badge gray">自定义</span>}
            </div>
            <span className="mg-code">{task.task_type}</span>
          </div>
          <input
            type="checkbox"
            role="switch"
            className="switch"
            checked={enabled}
            onChange={() => void onToggle(task)}
            aria-label={`启用 ${label}`}
          />
        </div>
        <div className="mg-b">
          <p>{task.description || `自定义任务类型（${task.task_type}），暂无描述。`}</p>
          <div className={'mg-bind' + (llm ? '' : ' none')}>
            <span className="b-ic"><Bot aria-hidden /></span>
            <span className="b-k">LLM</span>
            <span className="b-v">{llm ? `${llm.provider} · ${llm.model_display_name || llm.model_name}` : '未绑定 LLM'}</span>
          </div>
          <div className={'mg-bind' + (prompt ? '' : ' none')}>
            <span className="b-ic"><FileText aria-hidden /></span>
            <span className="b-k">提示词</span>
            <span className="b-v">{prompt ? prompt.template_name : '未绑定提示词'}</span>
          </div>
          {chips.length > 0 && (
            <div className="mg-chips">
              {chips.map((chip) => (
                <span className="mg-chip dim" key={chip.key}>
                  <span className="num">{chip.text}</span>
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="mg-foot">
          <span className={'mg-state ' + (enabled ? 'on' : 'off')}>
            <span className="dot" aria-hidden />
            {enabled ? '已启用' : '已停用'}
          </span>
          <span className="hint" style={{ textAlign: 'right' }}>
            {llm && prompt ? '点击编辑调整绑定与参数' : '绑定不完整 · 点击编辑补全'}
          </span>
          <button className="btn sm" onClick={() => setDrawer({ mode: 'edit', task })}>
            编辑
          </button>
          <button
            className="btn sm ghost"
            style={{ color: 'var(--destructive)' }}
            onClick={() => void onRemove(task)}
          >
            删除
          </button>
        </div>
      </div>
    )
  }


  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <h1>任务模型</h1>
            <p className="sub">
              后台支撑任务的模型绑定：内建三类开箱即用（带默认描述与参数），同类型仅一条配置；
              任务所需的提示词模板在{' '}
              <Link to="/models/prompts">模板库</Link>{' '}
              维护，未创建的类型可参考{' '}
              <Link to="/system/qa-presets">问答预设</Link>{' '}
              的分类。
            </p>
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn"
              onClick={refresh}
              disabled={tasksQuery.isFetching}
            >
              <RefreshCw className={`ic ic-sm${tasksQuery.isFetching ? ' ic-spin' : ''}`} />
              刷新
            </button>
            <button
              type="button"
              className="btn primary"
              onClick={() => setDrawer({ mode: 'create', task: null })}
              disabled={allBuiltinConfigured}
              title={allBuiltinConfigured ? '内建任务类型均已配置，如需调整请直接编辑对应卡片' : undefined}
            >
              <Plus className="ic ic-sm" />
              新增任务类型
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <div className="toolbar">
          <span className="muted">
            共 <b className="num">{tasks.length}</b> 个任务 ·{' '}
            <b className="num">{enabledCount}</b> 个启用
          </span>
        </div>

        {tasksQuery.isLoading ? (
          <div className="empty">
            <div className="skeleton" style={{ width: 220, height: 24 }} />
          </div>
        ) : tasks.length === 0 ? (
          <div className="empty">
            <div className="e-t">暂无任务模型</div>
            <p>
              点击右上角「新增任务类型」：选择任务类型（内建类型自动带出默认描述），
              完成 LLM 与提示词模板绑定并保存后，任务卡片会出现在这里。
            </p>
          </div>
        ) : (
          <div className="grid g3f">{tasks.map(renderTaskCard)}</div>
        )}

        {tasksQuery.isError ? (
          <div className="empty" style={{ marginTop: 16 }}>
            <div className="e-t">任务模型加载失败</div>
            <button className="btn sm" onClick={() => void tasksQuery.refetch()}>
              重试
            </button>
          </div>
        ) : null}
      </main>

      {drawer ? (
        <LlmTaskDrawer
          mode={drawer.mode}
          task={drawer.task}
          initialType={drawer.initialType}
          occupiedTypes={occupiedTypes}
          llms={llms}
          prompts={prompts}
          saving={saving}
          open
          onClose={() => setDrawer(null)}
          onSubmit={(payload) => void onSubmit(payload)}
        />
      ) : null}
    </div>
  )
}

