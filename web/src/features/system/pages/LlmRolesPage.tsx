import { useMemo, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { toast } from 'sonner'
import type { AxiosError } from 'axios'
import {
  getGetQaConfigQueryKey,
  useGetQaConfig,
  useUpdateQaConfig,
} from '@/api/generated/qa/qa'
import {
  useListLlmConfigs,
  useListPrompts,
  useTestLlmConfigConnection,
} from '@/api/generated/model-management/model-management'
import type { QaConfig, UpdateQAConfigRequest } from '@/api/generated/model'
import { ArrowRight, Bot, Info } from 'lucide-react'
import { LlmRoleDrawer } from '@/features/system/components/LlmRoleDrawer'
import { RoleCard } from '@/features/system/components/RoleCard'
import {
  buildDisablePatch,
  buildRolePatch,
  readRoleBinding,
  ROLES,
} from '@/features/system/llmRoles'
import type { RoleBinding, RoleBindingInput, RoleDef } from '@/features/system/llmRoles'
import '@/features/system/styles.css'

/** 问答编排（/system/llm-roles）：系统级 LLM 角色（意图/规划/优化/评测/抽取）。 */
export function Component() {
  const queryClient = useQueryClient()
  const cfgQuery = useGetQaConfig()
  const llmQuery = useListLlmConfigs({ size: 200 })
  const promptQuery = useListPrompts({ size: 200 })
  const saveMutation = useUpdateQaConfig()
  const testMutation = useTestLlmConfigConnection()

  const [drawerRole, setDrawerRole] = useState<RoleDef | null>(null)
  /** 停用可选角色时暂存上次绑定，重新启用时恢复 */
  const stashRef = useRef<Partial<Record<string, RoleBindingInput>>>({})

  const config: QaConfig | undefined = cfgQuery.data?.data
  const llms = useMemo(() => llmQuery.data?.data.items ?? [], [llmQuery.data])
  const prompts = useMemo(() => promptQuery.data?.data.items ?? [], [promptQuery.data])
  const llmById = useMemo(() => new Map(llms.map((c) => [c.id, c])), [llms])
  const promptById = useMemo(() => new Map(prompts.map((p) => [p.id, p])), [prompts])

  const roleBindings = useMemo(
    () => ROLES.map((def) => ({ def, binding: readRoleBinding(config, def) })),
    [config],
  )
  const enabledCount = roleBindings.filter((r) => r.binding.enabled).length
  const saving = saveMutation.isPending

  const refreshConfig = () => queryClient.invalidateQueries({ queryKey: getGetQaConfigQueryKey() })

  const applyPatch = async (patch: UpdateQAConfigRequest, successMsg: string) => {
    try {
      await saveMutation.mutateAsync({ data: patch })
      toast.success(successMsg)
      await refreshConfig()
      return true
    } catch (err) {
      const status = (err as AxiosError)?.response?.status
      if (status === 409) {
        toast.error('配置已被他人修改，请刷新后重试', { description: '已为你拉取最新配置' })
        await refreshConfig()
      }
      return false
    }
  }

  const onToggle = async (def: RoleDef, next: boolean) => {
    if (def.required) return
    const binding = readRoleBinding(config, def)
    if (!next) {
      if (!window.confirm(`停用「${def.name}」？停用后该角色不参与调用链。`)) return
      if (binding.llmConfigId != null) {
        stashRef.current[def.key] = {
          llmConfigId: binding.llmConfigId,
          promptTemplateId: binding.promptTemplateId,
          params: binding.params,
        }
      }
      await applyPatch(buildDisablePatch(config, def), `已停用：${def.name}`)
      return
    }
    // 重新启用：有暂存绑定则恢复，否则打开抽屉引导配置
    const stash = stashRef.current[def.key]
    if (stash?.llmConfigId) {
      await applyPatch(buildRolePatch(config, def, stash), `已启用：${def.name}`)
    } else {
      setDrawerRole(def)
    }
  }

  const onSaveBinding = async (def: RoleDef, input: RoleBindingInput) => {
    const ok = await applyPatch(buildRolePatch(config, def, input), `已保存：${def.name}`)
    if (ok) setDrawerRole(null)
  }

  const runRoleTest = async (def: RoleDef, binding: RoleBinding) => {
    if (binding.llmConfigId == null) {
      toast.info(`${def.name}：尚未绑定 LLM，请先在配置中选择`)
      return
    }
    try {
      const resp = await testMutation.mutateAsync({ id: binding.llmConfigId })
      if (resp.data.ok) {
        toast.success(`${def.name}：测试通过${resp.data.latency_ms != null ? ` · ${resp.data.latency_ms}ms` : ''}`)
      } else {
        toast.error(`${def.name}：${resp.data.message || '测试失败'}`)
      }
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  const drawerDef = drawerRole
  const drawerBinding = drawerDef ? readRoleBinding(config, drawerDef) : null

  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>系统配置</span>
              <span>/</span>
              <span>问答编排</span>
            </div>
            <h1>问答编排</h1>
          </div>
        </div>
      </header>

      <main className="content">
        {/* 定位说明：系统角色 vs 应答 LLM */}
        <div className="callout info" style={{ marginBottom: 'var(--sp-4)' }}>
          <Info className="ic" style={{ color: 'var(--info)', flex: 'none' }} aria-hidden />
          <div className="flex1">
            <b>系统角色</b>负责意图识别、检索规划、提示词优化等链路任务，每个角色可独立配置 LLM、提示词与调用参数。应答
            LLM 在
            <Link to="/workbench/presets" className="nowrap">
              问答模板
            </Link>
            中选择。
          </div>
        </div>

        {cfgQuery.isLoading ? (
          <div className="grid g3">
            {ROLES.map((def) => (
              <div className="skeleton" key={def.key} style={{ height: 168 }} />
            ))}
          </div>
        ) : !config ? (
          <div className="card">
            <div className="empty">
              <div className="e-ic">
                <Bot className="ic" aria-hidden />
              </div>
              <div className="e-t">尚未创建问答默认配置</div>
              <p>系统角色随问答默认配置（/qa/config）持久化；请先在问答模板中完成初始化后再回来配置角色。</p>
            </div>
          </div>
        ) : (
          <>
            <div className="toolbar">
              <span className="muted" style={{ fontSize: 12.5 }}>
                共 <b className="num">{ROLES.length}</b> 个角色 · <b className="num">{enabledCount}</b> 个启用 ·{' '}
                <b className="num">{ROLES.length - enabledCount}</b> 个停用
              </span>
              <span className="spacer" />
            </div>

            <div className="grid g3">
              {roleBindings.map(({ def, binding }) => (
                <RoleCard
                  key={def.key}
                  def={def}
                  binding={binding}
                  llmById={llmById}
                  promptById={promptById}
                  saving={saving}
                  onOpen={() => setDrawerRole(def)}
                  onToggle={(next) => onToggle(def, next)}
                  onTest={() => runRoleTest(def, binding)}
                />
              ))}
            </div>

            {/* 调用链示意（停用角色自动跳过） */}
            <div className="help row wrap" style={{ marginTop: 'var(--sp-4)', gap: 8 }}>
              <span>调用链：</span>
              <span className="chain">
                <span className="badge neutral">意图识别</span>
                <ArrowRight className="ic ic-sm" aria-hidden />
                <span className="badge neutral">检索规划</span>
                <ArrowRight className="ic ic-sm" aria-hidden />
                {roleBindings.find((r) => r.def.key === 'rewrite')?.binding.enabled ? (
                  <span className="badge neutral">提示词优化</span>
                ) : (
                  <span className="badge neutral" style={{ opacity: 0.65 }}>
                    [ 提示词优化 · 停用跳过 ]
                  </span>
                )}
                <ArrowRight className="ic ic-sm" aria-hidden />
                <span className="badge neutral">应答 LLM（模板）</span>
                <ArrowRight className="ic ic-sm" aria-hidden />
                <span className="badge neutral">抽取 / 评测 · 按需</span>
              </span>
              <span>停用的角色在链路中自动跳过；抽取 / 评测按需触发。</span>
            </div>
          </>
        )}
      </main>

      {drawerDef && drawerBinding && (
        <LlmRoleDrawer
          def={drawerDef}
          binding={drawerBinding}
          llms={llms}
          prompts={prompts}
          saving={saving}
          open
          onClose={() => setDrawerRole(null)}
          onSave={(input) => onSaveBinding(drawerDef, input)}
        />
      )}
    </div>
  )
}
