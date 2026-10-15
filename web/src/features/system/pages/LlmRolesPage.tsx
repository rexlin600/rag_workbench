import { useMemo, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'
import { Bot, Info } from 'lucide-react'
import type { LLMConfigView, PromptView, QaConfig, UpdateQAConfigRequest } from '@/api/generated/model'
import { getGetQaConfigQueryKey, useGetQaConfig, useUpdateQaConfig } from '@/api/generated/qa/qa'
import { useListLlmConfigs, useListPrompts } from '@/api/generated/model-management/model-management'
import { LlmRoleDrawer } from '@/features/system/components/LlmRoleDrawer'
import { RoleCard } from '@/features/system/components/RoleCard'
import { buildDisablePatch, buildRolePatch, readRoleBinding, ROLES } from '@/features/system/llmRoles'
import type { RoleBindingInput, RoleDef } from '@/features/system/llmRoles'
import '@/features/system/styles.css'

const SUPPORT_ROLES = ROLES.filter((role) => ['rewrite', 'judge', 'extract'].includes(role.key))

/** 后台支撑任务的默认模型绑定；在线问答意图与规划由 Agent 预设独立维护。 */
export function Component() {
  const queryClient = useQueryClient()
  const cfgQuery = useGetQaConfig()
  const llmQuery = useListLlmConfigs({ size: 200 })
  const promptQuery = useListPrompts({ size: 200 })
  const saveMutation = useUpdateQaConfig()
  const [drawerRole, setDrawerRole] = useState<RoleDef | null>(null)
  const stashRef = useRef<Partial<Record<string, RoleBindingInput>>>({})

  const config: QaConfig | undefined = cfgQuery.data?.data
  const llms = useMemo(() => llmQuery.data?.data.items ?? [], [llmQuery.data])
  const prompts = useMemo(() => promptQuery.data?.data.items ?? [], [promptQuery.data])
  const llmById = useMemo(() => new Map(llms.map((item) => [item.id, item])), [llms])
  const promptById = useMemo(() => new Map(prompts.map((item) => [item.id, item])), [prompts])
  const bindings = useMemo(() => SUPPORT_ROLES.map((def) => ({ def, binding: readRoleBinding(config, def) })), [config])
  const enabledCount = bindings.filter((item) => item.binding.enabled).length
  const refresh = () => queryClient.invalidateQueries({ queryKey: getGetQaConfigQueryKey() })

  const applyPatch = async (patch: UpdateQAConfigRequest, message: string) => {
    try {
      await saveMutation.mutateAsync({ data: patch })
      toast.success(message)
      await refresh()
      return true
    } catch (error) {
      if ((error as AxiosError)?.response?.status === 409) {
        toast.error('配置已被他人修改，请刷新后重试')
        await refresh()
      }
      return false
    }
  }
  const onToggle = async (def: RoleDef, next: boolean) => {
    if (def.required) return
    const binding = readRoleBinding(config, def)
    if (!next) {
      if (!window.confirm(`停用「${def.name}」？`)) return
      if (binding.llmConfigId != null) stashRef.current[def.key] = { llmConfigId: binding.llmConfigId, promptTemplateId: binding.promptTemplateId, params: binding.params }
      await applyPatch(buildDisablePatch(config, def), `已停用：${def.name}`)
      return
    }
    const stash = stashRef.current[def.key]
    if (stash?.llmConfigId) await applyPatch(buildRolePatch(config, def, stash), `已启用：${def.name}`)
    else setDrawerRole(def)
  }
  const onSave = async (def: RoleDef, input: RoleBindingInput) => {
    if (await applyPatch(buildRolePatch(config, def, input), `已保存：${def.name}`)) setDrawerRole(null)
  }
  const drawerBinding = drawerRole ? readRoleBinding(config, drawerRole) : null

  return <div className="app-page">
    <header className="page-head"><div className="breadcrumb"><span>系统配置</span><span>/</span><span>任务模型</span></div><h1>任务模型</h1></header>
    <main className="content">
      <div className="callout info" style={{ marginBottom: 'var(--sp-4)' }}><Info className="ic" style={{ color: 'var(--info)', flex: 'none' }} /><div><b>任务模型</b>为提示词优化、离线评测和图谱构建提供默认模型、提示词与调用参数。在线问答的意图识别和检索规划请在 <Link to="/system/agent-presets">Agent 预设</Link> 中维护。</div></div>
      {cfgQuery.isLoading ? <div className="grid g3">{SUPPORT_ROLES.map((role) => <div className="skeleton" key={role.key} style={{ height: 168 }} />)}</div> : !config ? <div className="empty"><Bot className="ic-lg" /><div className="e-t">尚未创建任务模型配置</div><p>系统默认配置初始化后即可维护。</p></div> : <>
        <div className="toolbar"><span className="muted">共 <b className="num">{bindings.length}</b> 个任务 · <b className="num">{enabledCount}</b> 个启用</span></div>
        <section className="role-group"><div className="role-group-head"><div><h2>支撑任务</h2><p>这些模型按需运行，不阻塞在线问答主链。</p></div><span className="badge neutral">{bindings.length} 个任务</span></div><div className="grid g3">{bindings.map(({ def, binding }) => <RoleCard key={def.key} def={def} binding={binding} llmById={llmById} promptById={promptById} saving={saveMutation.isPending} onOpen={() => setDrawerRole(def)} onToggle={(next) => void onToggle(def, next)} />)}</div></section>
      </>}
    </main>
    {drawerRole && drawerBinding && <LlmRoleDrawer def={drawerRole} binding={drawerBinding} llms={llms} prompts={prompts} saving={saveMutation.isPending} open onClose={() => setDrawerRole(null)} onSave={(input) => void onSave(drawerRole, input)} />}
  </div>
}

export type TaskModelMaps = { llmById: Map<number, LLMConfigView>; promptById: Map<number, PromptView> }
