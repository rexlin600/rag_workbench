// R2-D: 已迁移 shadcn 标准件
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useListBindableCredentials, useTestLlmConfigConnection } from '@/api/generated/model-management/model-management'
import type {
  ConnectionTestResult,
  LLMConfigView,
  LlmTaskView,
  PromptView,
} from '@/api/generated/model'
import { Bot, Info, KeyRound, Play, PlugZap, SlidersHorizontal, SquareStack } from 'lucide-react'
import { toast } from 'sonner'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import {
  TASK_TYPE_CATALOG,
  bindingFromTask,
  defaultTaskDescription,
  taskTypeMeta,
} from '@/features/system/llmRoles'
import type { TaskPayload } from '@/features/system/llmRoles'

/** 「未绑定」哨兵值（radix Select 不允许空字符串选项） */
const NONE_LLM = '__none__'

/** 数字入参解析：空/非法回退 null（保存时跳过该键）。 */
function num(v: string): number | null {
  if (v.trim() === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function clamp(v: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, v))
}

const llmLabel = (c: LLMConfigView) => `${c.provider} · ${c.model_display_name || c.model_name}`

/** 任务配置抽屉（四节折叠）：① 任务信息（类型 / 名称 / 描述） ② 绑定（LLM + 提示词） ③ LLM 参数 ④ 测试连接（凭据选择 + 连通性测试）。

凭据库是唯一合法密钥源：运行时按 LLM 配置绑定的凭据解析（只认 credential_id）；
测试连接可选定厂商下任一凭据发起（仅本次测试生效，不改配置绑定）。
凭据缺失时测试与运行时调用都会失败，去凭据库为该厂商创建凭据并绑定即可。 */
export function LlmTaskDrawer({
  mode,
  task,
  initialType = '',
  llms,
  prompts,
  occupiedTypes = [],
  saving,
  open,
  onClose,
  onSubmit,
}: {
  /** create = 新增任务类型（key 可输入）；edit = 编辑既有任务（key 只读） */
  mode: 'create' | 'edit'
  task: LlmTaskView | null
  /** create 预填类型（未配置内建类型点「配置」时带入） */
  initialType?: string
  llms: LLMConfigView[]
  prompts: PromptView[]
  /** 已占用类型 key（创建时前端去重提示；后端仍 409 兜底） */
  occupiedTypes?: string[]
  saving: boolean
  open: boolean
  onClose: () => void
  onSubmit: (payload: TaskPayload) => void
}) {
  const editType = task?.task_type ?? ''
  const initialChoice = initialType
    ? TASK_TYPE_CATALOG.some((m) => m.taskType === initialType)
      ? initialType
      : '__custom__'
    : ''
  const meta = taskTypeMeta(mode === 'edit' ? editType : initialType)
  const [typeChoice, setTypeChoice] = useState(
    mode === 'edit' ? 'built-in' : initialChoice,
  )
  const [taskType, setTaskType] = useState(mode === 'edit' ? editType : initialType)
  const [name, setName] = useState(
    mode === 'edit' ? (task?.name ?? '') : taskTypeMeta(initialType)?.label ?? initialType,
  )
  const [description, setDescription] = useState(
    mode === 'edit'
      ? (task?.description ?? '')
      : defaultTaskDescription(initialType),
  )
  const [enabled, setEnabled] = useState(task?.enabled !== false)
  const [llmId, setLlmId] = useState('')
  const [promptId, setPromptId] = useState('')
  const [temperature, setTemperature] = useState('')
  const [maxTokens, setMaxTokens] = useState('')
  const [timeout, setTimeoutSec] = useState('')
  const [retry, setRetry] = useState('')
  const [errors, setErrors] = useState<{ type?: string; llm?: string; prompt?: string }>({})
  const [testResult, setTestResult] = useState<ConnectionTestResult | null>(null)
  /** 测试用凭据：'' = 使用配置绑定的凭据（只认 credential_id） */
  const [credentialChoice, setCredentialChoice] = useState('')

  const testMutation = useTestLlmConfigConnection()

  // 打开时以当前绑定回填（read-modify-write 的「读」侧）
  useEffect(() => {
    if (!open) return
    if (mode === 'edit' && task) {
      setTaskType(task.task_type)
      setName(task.name)
      setDescription(task.description ?? '')
      setEnabled(task.enabled !== false)
    } else {
      const choice = initialType
        ? TASK_TYPE_CATALOG.some((m) => m.taskType === initialType)
          ? initialType
          : '__custom__'
        : ''
      setTypeChoice(choice)
      setTaskType(choice === '__custom__' ? '' : initialType)
      setName(choice === '__custom__' ? '' : (taskTypeMeta(initialType)?.label ?? initialType))
      setDescription(choice === '__custom__' ? '' : defaultTaskDescription(initialType))
      setEnabled(true)
    }
    setLlmId(
      mode === 'edit' && task && typeof task.llm_config_id === 'number'
        ? String(task.llm_config_id)
        : '',
    )
    setPromptId(
      mode === 'edit' && task && typeof task.prompt_template_id === 'number'
        ? String(task.prompt_template_id)
        : '',
    )
    const p = mode === 'edit' && task ? bindingFromTask(task).params : {}
    setTemperature(typeof p.temperature === 'number' ? String(p.temperature) : '')
    setMaxTokens(typeof p.max_tokens === 'number' ? String(p.max_tokens) : '')
    setTimeoutSec(typeof p.timeout === 'number' ? String(p.timeout) : '')
    setRetry(typeof p.max_retries === 'number' ? String(p.max_retries) : '')
    setErrors({})
    setTestResult(null)
    setCredentialChoice('')
    // 仅在抽屉打开 / 切换任务时回填，避免查询刷新重置正在编辑的表单
  }, [open, mode, task, initialType])

  // Escape 关闭
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  // 提示词选项：内建类型优先展示后端校验的类型；自定义任务无类型约束 → 全量
  const typedPrompts =
    meta?.promptType != null ? prompts.filter((p) => p.template_type === meta.promptType) : []
  const promptOptions = typedPrompts.length > 0 ? typedPrompts : prompts
  const llmById = new Map(llms.map((c) => [c.id, c]))
  const boundLlm = llmId ? llmById.get(Number(llmId)) : undefined
  const boundPrompt = promptOptions.find((p) => String(p.id) === promptId)

  // 测试用凭据候选：绑定 LLM 的同厂商可绑定凭据（active + 别名组等价 + 能力匹配）
  const providerParam = boundLlm?.provider?.trim() || undefined
  const bindableQuery = useListBindableCredentials(
    providerParam ? { kind: 'llm', provider: providerParam } : { kind: 'llm' },
  )
  const credentialOptions = useMemo(() => {
    const data: unknown = bindableQuery.data?.data
    return Array.isArray(data) ? data : []
  }, [bindableQuery.data])

  const buildPayload = (): TaskPayload => {
    const base = mode === 'edit' && task ? bindingFromTask(task).params : {}
    const params: Record<string, unknown> = { ...base }
    const t = num(temperature)
    const mt = num(maxTokens)
    const to = num(timeout)
    const rt = num(retry)
    if (t != null) params.temperature = clamp(t, 0, 1)
    else delete params.temperature
    if (mt != null) params.max_tokens = clamp(mt, 128, 32768)
    else delete params.max_tokens
    if (to != null) params.timeout = clamp(to, 5, 300)
    else delete params.timeout
    if (rt != null) params.max_retries = clamp(rt, 0, 5)
    else delete params.max_retries
    return {
      taskType: mode === 'create' ? taskType.trim() : editType,
      name: name.trim() || taskType.trim() || task?.task_type || '',
      description: description.trim() || undefined,
      llmConfigId: llmId ? Number(llmId) : 0,
      promptTemplateId: promptId ? Number(promptId) : 0,
      params,
      enabled: mode === 'edit' ? (task?.enabled !== false) : enabled,
    }
  }

  const onSaveClick = () => {
    const payload = buildPayload()
    // 校验：类型规范与占用（仅创建）、LLM 与提示词成对绑定（ai_llm_tasks 两列均必填）
    const nextErrors: { type?: string; llm?: string; prompt?: string } = {}
    if (mode === 'create') {
      if (!/^[a-z][a-z0-9_]{0,31}$/.test(payload.taskType)) {
        nextErrors.type = '小写字母开头，仅含小写字母 / 数字 / 下划线'
      } else if (occupiedTypes.includes(payload.taskType)) {
        nextErrors.type = '该任务类型已有配置，请编辑既有任务'
      }
    }
    if (!payload.llmConfigId) nextErrors.llm = '必须选择 LLM 配置'
    if (!payload.promptTemplateId) nextErrors.prompt = '绑定 LLM 后必须选择提示词模板'
    setErrors(nextErrors as typeof errors)
    if (nextErrors.type || nextErrors.llm || nextErrors.prompt) {
      return
    }
    onSubmit(payload)
  }

  const runTest = async () => {
    const id = llmId ? Number(llmId) : (task?.llm_config_id ?? null)
    if (!id) {
      toast.info('尚未绑定 LLM，无法测试')
      return
    }
    setTestResult(null)
    try {
      const resp = await testMutation.mutateAsync({
        id,
        data: credentialChoice ? { credential_id: Number(credentialChoice) } : undefined,
      })
      setTestResult(resp.data)
      if (resp.data.ok) {
        toast.success(`测试通过${resp.data.latency_ms != null ? ` · ${resp.data.latency_ms}ms` : ''}`)
      } else {
        toast.error(resp.data.message || '测试失败')
      }
    } catch {
      /* 全局 onError 已 toast */
    }
  }

  if (!open) return null

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="任务配置"
        className="flex w-[min(880px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(880px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <Bot className="ic-lg" style={{ color: 'var(--primary)' }} aria-hidden />
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">任务配置</SheetTitle>
            <SheetDescription className="cell-sub">{mode === 'create' ? '新增任务类型并完成绑定' : `当前编辑：${task?.name ?? editType}`}；保存后即时生效</SheetDescription>
          </div>
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          {meta?.duty ? (
            <div className="callout info compact" style={{ marginBottom: 'var(--sp-3)' }}>
              <Info className="ic ic-sm" style={{ color: 'var(--info)', flex: 'none', marginTop: 2 }} aria-hidden />
              <div className="flex1">{meta.duty}</div>
            </div>
          ) : null}

          <div className="grid g2">
            <div className="field">
              <label className="label" htmlFor="task-type-select">
                任务类型<span className="req">*</span>
              </label>
              {mode === 'create' ? (
                <>
                  <select
                    className="select"
                    id="task-type-select"
                    value={typeChoice}
                    onChange={(e) => {
                      const v = e.target.value
                      if (v === '') return
                      setTypeChoice(v)
                      if (v === '__custom__') {
                        // 自定义：类型 key 待填，名称 / 描述清空由用户填写
                        setTaskType('')
                        setName('')
                        setDescription('')
                      } else {
                        // 内建类型：自动带出 key / 名称 / 默认描述
                        setTaskType(v)
                        setName(taskTypeMeta(v)?.label ?? v)
                        setDescription(defaultTaskDescription(v))
                      }
                      setErrors((er) => ({ ...er, type: undefined }))
                    }}
                  >
                    <option value="" disabled>选择任务类型…</option>
                    {TASK_TYPE_CATALOG.map((m) => (
                      <option key={m.taskType} value={m.taskType}>{m.label}（{m.taskType}）</option>
                    ))}
                    <option value="__custom__">自定义类型…</option>
                  </select>
                  {typeChoice === '__custom__' ? (
                    <>
                      <label className="label" htmlFor="task-key" style={{ marginTop: 8, display: 'block' }}>
                        自定义类型 key<span className="req">*</span>
                      </label>
                      <input
                        className="input mono"
                        style={{ marginTop: 4 }}
                        id="task-key"
                        value={taskType}
                        placeholder="自定义类型 key（小写字母开头）"
                        onChange={(e) => {
                          setTaskType(e.target.value)
                          setErrors((er) => ({ ...er, type: undefined }))
                        }}
                      />
                    </>
                  ) : null}
                </>
              ) : (
                <input className="input mono" id="task-type-select" value={editType} disabled style={{ opacity: 0.65 }} />
              )}
              {errors.type ? <span className="err-msg">{errors.type}</span> : (
                <span className="help h-ic h-key"><KeyRound aria-hidden />同一类型仅一条配置；内建类型自动带默认名称与描述</span>
              )}
            </div>
            <div className="field">
              <label className="label" htmlFor="task-name">
                任务名称<span className="req">*</span>
              </label>
              <input className="input" id="task-name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label className="label" htmlFor="task-desc">任务描述</label>
            <textarea className="textarea" id="task-desc" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
            <span className="help">展示在任务卡片上；内建类型自带默认描述，可按需修改</span>
          </div>

          <div className="drawer-sec"><PlugZap className="sec-ic" aria-hidden />绑定<span className="sec-cnt">{boundLlm ? llmLabel(boundLlm) : '未绑定'} · {boundPrompt?.template_name ?? '未绑定'}</span></div>
          <div className="form-grid">
            <div className="field">
              <label className="label" htmlFor="role-llm">
                LLM 绑定<span className="req">*</span>
              </label>
              <ProviderIconSelect
                id="role-llm"
                ariaLabel="LLM 绑定"
                invalid={!!errors.llm}
                value={llmId || NONE_LLM}
                onValueChange={(value) => {
                  setLlmId(value === NONE_LLM ? '' : value)
                  setErrors((er) => ({ ...er, llm: undefined }))
                }}
                options={[
                  { value: NONE_LLM, label: '未绑定', iconProvider: null },
                  ...llms.map((c) => ({
                    value: String(c.id),
                    label: llmLabel(c),
                    iconProvider: c.provider,
                  })),
                ]}
              />
              {errors.llm ? (
                <span className="err-msg">{errors.llm}</span>
              ) : (
                <span className="help">选项来自模型配置 · LLM（保存时校验启用状态）</span>
              )}
            </div>
            <div className="field">
              <label className="label" htmlFor="role-prompt">
                提示词绑定<span className="req">*</span>
              </label>
              <select
                className={`select${errors.prompt ? ' err' : ''}`}
                id="role-prompt"
                value={promptId}
                onChange={(e) => {
                  setPromptId(e.target.value)
                  setErrors((er) => ({ ...er, prompt: undefined }))
                }}
              >
                <option value="">未绑定</option>
                {promptOptions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.template_name}
                  </option>
                ))}
              </select>
              {errors.prompt ? (
                <span className="err-msg">{errors.prompt}</span>
              ) : (
                <span className="help">
                  {meta?.promptType != null
                    ? `推荐类型 ${meta.promptType}（${meta.promptTypeName}）· `
                    : '自定义任务：不限制模板类型 · '}
                  <Link to="/models/prompts" className="nowrap">
                    前往模板库
                  </Link>
                </span>
              )}
            </div>
          </div>

          <div className="drawer-sec"><SlidersHorizontal className="sec-ic" aria-hidden />LLM 参数<span className="sec-cnt">temp {num(temperature) ?? meta?.suggestTemp ?? 0.3} · max {num(maxTokens) ?? '—'}</span></div>
          <div className="form-grid">
            <div className="field">
              <label className="label" htmlFor="role-temp">温度</label>
              <input className="input num" id="role-temp" type="number" min={0} max={1} step={0.1} placeholder={String(meta?.suggestTemp ?? 0.3)} value={temperature} onChange={(e) => setTemperature(e.target.value)} />
              <span className="help">判别 / 路由类任务建议 0–0.2</span>
            </div>
            <div className="field">
              <label className="label" htmlFor="role-tokens">max_tokens</label>
              <input className="input num" id="role-tokens" type="number" min={128} max={32768} step={128} value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />
            </div>
            <div className="field">
              <label className="label" htmlFor="role-timeout">超时秒数</label>
              <input className="input num" id="role-timeout" type="number" min={5} max={300} value={timeout} onChange={(e) => setTimeoutSec(e.target.value)} />
            </div>
            <div className="field">
              <label className="label" htmlFor="role-retry">重试次数</label>
              <input className="input num" id="role-retry" type="number" min={0} max={5} value={retry} onChange={(e) => setRetry(e.target.value)} />
            </div>
          </div>

          <div className="drawer-sec"><PlugZap className="sec-ic" aria-hidden />测试连接<span className="sec-cnt">{boundLlm ? llmLabel(boundLlm) : '未绑定 LLM'}</span></div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label className="label" htmlFor="role-test-credential">测试凭据</label>
            <select
              className="select"
              id="role-test-credential"
              value={credentialChoice}
              onChange={(e) => {
                setCredentialChoice(e.target.value)
                setTestResult(null)
              }}
            >
              <option value="">按配置绑定的凭据解析</option>
              {credentialOptions.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} · {o.provider}
                  {o.api_key_masked ? ` · ${o.api_key_masked}` : ''}
                  {boundLlm?.credential_id === o.id ? '（配置绑定）' : ''}
                </option>
              ))}
            </select>
            <span className="help">
              候选为该 LLM 厂商下的可用凭据；指定后以该凭据发起本次测试（不改变配置绑定）
            </span>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
              <button className="btn sm" disabled={!llmId || testMutation.isPending} onClick={runTest}>
                <Play className="ic ic-sm" aria-hidden />
                {testMutation.isPending ? '测试中…' : '测试连接'}
              </button>
              {testResult &&
                (testResult.ok ? (
                  <span className="badge ok">
                    <span className="dot" />
                    {testResult.message || '连通正常'}
                    {testResult.latency_ms != null ? ` · ${testResult.latency_ms}ms` : ''}
                  </span>
                ) : (
                  <span className="badge err">
                    <span className="dot" />
                    {testResult.message || '测试失败'}
                  </span>
                ))}
            </div>
          </div>
        </div>

        <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button className="btn primary" disabled={saving} onClick={onSaveClick}>
            保存
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
