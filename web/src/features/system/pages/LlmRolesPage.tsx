import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'
import { Bot, Info } from 'lucide-react'
import type { LLMConfigView, PromptView } from '@/api/generated/model'
import {
  getListLlmTasksQueryKey,
  useCreateLlmTask,
  useDeleteLlmTask,
  useListLlmConfigs,
  useListLlmTasks,
  useListPrompts,
  useUpdateLlmTask,
} from '@/api/generated/model-management/model-management'
import { LlmRoleDrawer } from '@/features/system/components/LlmRoleDrawer'
import { RoleCard } from '@/features/system/components/RoleCard'
import { bindingFromTask, ROLES } from '@/features/system/llmRoles'
import type { RoleBindingInput, RoleDef } from '@/features/system/llmRoles'
import '@/features/system/styles.css'

const SUPPORT_ROLES = ROLES

/** 后台支撑任务（ai_llm_tasks）的模型绑定管理；每 task_type 一条记录，新建/编辑/启停/删除。 */
export function Component() {
  const queryClient = useQueryClient()
  const tasksQuery = useListLlmTasks({ size: 100 })
  const llmQuery = useListLlmConfigs({ size: 200 })
  const promptQuery = useListPrompts({ size: 200 })
  const createMutation = useCreateLlmTask()
  const updateMutation = useUpdateLlmTask()
  const deleteMutation = useDeleteLlmTask()
  const [drawerRole, setDrawerRole] = useState<RoleDef | null>(null)

  const llms = useMemo(() => llmQuery.data?.data.items ?? [], [llmQuery.data])
  const prompts = useMemo(() => promptQuery.data?.data.items ?? [], [promptQuery.data])
  const llmById = useMemo(() => new Map(llms.map((item) => [item.id, item])), [llms])
  const promptById = useMemo(() => new Map(prompts.map((item) => [item.id, item])), [prompts])
  const taskByType = useMemo(
    () => new Map((tasksQuery.data?.data.items ?? []).map((task) => [task.task_type, task])),
    [tasksQuery.data],
  )
  const bindings = useMemo(
    () =>
      SUPPORT_ROLES.map((def) => ({
        def,
        task: taskByType.get(def.taskType),
        binding: taskByType.has(def.taskType)
          ? bindingFromTask(taskByType.get(def.taskType)!)
          : null,
      })),
    [taskByType],
  )
  const enabledCount = bindings.filter((item) => item.binding?.enabled).length
  const saving =
    createMutation.isPending || updateMutation.isPending || deleteMutation.isPending
  const refresh = () => queryClient.invalidateQueries({ queryKey: getListLlmTasksQueryKey() })

  const describeError = (error: unknown): string | null => {
    const status = (error as AxiosError)?.response?.status
    if (status === 409) return '该任务类型已有配置，请刷新后直接编辑既有任务'
    const message = (error as AxiosError<{ message?: string }>)?.response?.data?.message
    return message ?? null
  }

  const onToggle = async (def: RoleDef, next: boolean) => {
    const task = taskByType.get(def.taskType)
    if (!task) return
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
      toast.success(next ? `已启用：${def.name}` : `已停用：${def.name}（消费方按未配置回退）`)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
      await refresh()
    }
  }

  const onRemove = async (def: RoleDef) => {
    const task = taskByType.get(def.taskType)
    if (!task) return
    if (!window.confirm(`删除「${def.name}」任务配置？删除后消费方按未配置回退。`)) return
    try {
      await deleteMutation.mutateAsync({ id: task.id })
      toast.success(`已删除：${def.name}`)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
    }
  }

  const onSave = async (def: RoleDef, input: RoleBindingInput) => {
    const task = taskByType.get(def.taskType)
    try {
      if (task) {
        await updateMutation.mutateAsync({
          id: task.id,
          data: {
            name: task.name,
            description: task.description ?? undefined,
            llm_config_id: input.llmConfigId as number,
            prompt_template_id: input.promptTemplateId as number,
            llm_parameters: input.params,
            enabled: task.enabled !== false,
          },
        })
        toast.success(`已保存：${def.name}`)
      } else {
        await createMutation.mutateAsync({
          data: {
            task_type: def.taskType,
            name: def.name,
            llm_config_id: input.llmConfigId as number,
            prompt_template_id: input.promptTemplateId as number,
            llm_parameters: input.params,
            enabled: true,
          },
        })
        toast.success(`已创建：${def.name}`)
      }
      setDrawerRole(null)
      await refresh()
    } catch (error) {
      const message = describeError(error)
      if (message) toast.error(message)
      await refresh()
    }
  }

  const drawerBinding = drawerRole
    ? bindings.find((item) => item.def.key === drawerRole.key)?.binding ??
      { enabled: false, llmConfigId: null, promptTemplateId: null, params: {} }
    : null

  return <div className="app-page">
    <header className="page-head"><div className="breadcrumb"><span>系统配置</span><span>/</span><span>任务模型</span></div><h1>任务模型</h1></header>
    <main className="content">
      <div className="callout info" style={{ marginBottom: 'var(--sp-4)' }}><Info className="ic" style={{ color: 'var(--info)', flex: 'none' }} /><div><b>任务模型</b>为提示词优化、离线评测和图谱构建提供默认模型、提示词与调用参数；每类任务一条记录，未创建或停用时消费方按未配置回退。在线问答的意图识别和检索规划请在 <Link to="/system/agent-presets">Agent 预设</Link> 中维护。</div></div>
      {tasksQuery.isLoading ? <div className="grid g3">{SUPPORT_ROLES.map((role) => <div className="skeleton" key={role.key} style={{ height: 168 }} />)}</div> : <>
        <div className="toolbar"><span className="muted">共 <b className="num">{bindings.length}</b> 类任务 · <b className="num">{enabledCount}</b> 个启用 · <b className="num">{bindings.filter((item) => item.binding).length}</b> 个已创建</span></div>
        <section className="role-group"><div className="role-group-head"><div><h2>支撑任务</h2><p>这些模型按需运行，不阻塞在线问答主链。</p></div><span className="badge neutral">{bindings.length} 类任务</span></div><div className="grid g3">{bindings.map(({ def, binding }) => <RoleCard key={def.key} def={def} binding={binding} llmById={llmById} promptById={promptById} saving={saving} onOpen={() => setDrawerRole(def)} onToggle={(next) => void onToggle(def, next)} onRemove={() => void onRemove(def)} />)}</div></section>
      </>}
    </main>
    {drawerRole && drawerBinding && <LlmRoleDrawer def={drawerRole} binding={drawerBinding} llms={llms} prompts={prompts} saving={saving} open onClose={() => setDrawerRole(null)} onSave={(input) => void onSave(drawerRole, input)} />}
  </div>
}

export type TaskModelMaps = { llmById: Map<number, LLMConfigView>; promptById: Map<number, PromptView> }
