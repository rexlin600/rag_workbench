/**
 * 任务模型（系统配置 → 任务模型）—— DB 驱动的动态任务类型管理。
 *
 * 类型列表来自 ai_llm_tasks 行（每 task_type 一条记录）：
 * - 内建三类（提示词优化 / 评测 LLM / 抽取 LLM）未配置时展示引导卡（默认描述）；
 * - 「新增任务类型」抽屉支持自定义 key（同类型唯一，重复 → 409 提示编辑既有任务）。
 * 废除旧版「页面预设三类角色」的硬编码实现。
 */
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'
import { Plus, RefreshCw } from 'lucide-react'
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
import { cn } from '@/lib/utils'
import { LlmTaskDrawer } from '@/features/system/components/LlmRoleDrawer'
import {
  TASK_TYPE_CATALOG,
  bindingFromTask,
  taskTypeLabel,
} from '@/features/system/llmRoles'
import type { TaskPayload } from '@/features/system/llmRoles'
import '@/features/system/styles.css'

/** 类型 → 图标（内建专用；自定义任务共用 Boxes 观感由任务信息节承担） */
const TYPE_ICONS = new Map<string, typeof TASK_TYPE_CATALOG[number]['icon']>(TASK_TYPE_CATALOG.map((m) => [m.taskType, m.icon]))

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
  const occupiedTypes = useMemo(() => tasks.map((task) => task.task_type), [tasks])
  const enabledCount = tasks.filter((task) => task.enabled !== false).length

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
    const Icon = TYPE_ICONS.get(task.task_type)
    const llm = llmById.get(binding.llmConfigId ?? -1)
    const prompt = promptById.get(binding.promptTemplateId ?? -1)
    return (
      <div className="card" key={task.id}>
        <div className="card-b" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="spread" style={{ minWidth: 0 }}>
            <h3 className="truncate" style={{ fontSize: 14 }}>{label}</h3>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={task.enabled !== false}
              onChange={() => void onToggle(task)}
              aria-label={`启用 ${label}`}
            />
          </div>
          <code className="mono cell-sub" style={{ marginTop: -6 }}>{task.task_type}</code>
          <p style={{ fontSize: 12.5, color: 'var(--muted-fg)', margin: 0 }}>
            {task.description || `自定义任务类型（${task.task_type}），暂无描述。`}
          </p>
          <div className="row wrap" style={{ gap: 6 }}>
            <span className="pill">
              {llm ? `${llm.provider} · ${llm.model_display_name || llm.model_name}` : '未绑定 LLM'}
            </span>
            <span className="pill">{prompt ? prompt.template_name : '未绑定提示词'}</span>
          </div>
        </div>
        <div className="kb-foot">
          <button className="btn sm" onClick={() => setDrawer({ mode: 'edit', task })}>
            编辑
          </button>
          <button
            className="btn sm"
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
              后台支撑任务的模型绑定：内建三类开箱即用（带默认描述），也可新增自定义任务类型（同类型仅一条）；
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
          <div className="grid g3">{tasks.map(renderTaskCard)}</div>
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

