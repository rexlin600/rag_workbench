// R2-D: 已迁移 shadcn 标准件
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useListBindableCredentials, useTestLlmConfigConnection } from '@/api/generated/model-management/model-management'
import type {
  ConnectionTestResult,
  LLMConfigView,
  PromptView,
} from '@/api/generated/model'
import { Bot, ChevronRight, Info, Play } from 'lucide-react'
import { toast } from 'sonner'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import type { RoleBinding, RoleBindingInput, RoleDef } from '@/features/system/llmRoles'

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

/** 角色配置抽屉（三节折叠）：① 绑定（LLM + 提示词） ② LLM 参数 ③ 测试连接（凭据选择 + 连通性测试）。

凭据库是唯一合法密钥源：运行时按 LLM 配置绑定的凭据解析（只认 credential_id）；
测试连接可选定厂商下任一凭据发起（仅本次测试生效，不改配置绑定）。
凭据缺失时测试与运行时调用都会失败，去凭据库为该厂商创建凭据并绑定即可。 */
export function LlmRoleDrawer({
  def,
  binding,
  llms,
  prompts,
  saving,
  open,
  onClose,
  onSave,
}: {
  def: RoleDef
  binding: RoleBinding
  llms: LLMConfigView[]
  prompts: PromptView[]
  saving: boolean
  open: boolean
  onClose: () => void
  onSave: (input: RoleBindingInput) => void
}) {
  const [llmId, setLlmId] = useState('')
  const [promptId, setPromptId] = useState('')
  const [temperature, setTemperature] = useState('')
  const [maxTokens, setMaxTokens] = useState('')
  const [timeout, setTimeoutSec] = useState('')
  const [retry, setRetry] = useState('')
  const [errors, setErrors] = useState<{ llm?: string; prompt?: string }>({})
  const [testResult, setTestResult] = useState<ConnectionTestResult | null>(null)
  /** 测试用凭据：'' = 使用配置绑定的凭据（只认 credential_id） */
  const [credentialChoice, setCredentialChoice] = useState('')

  const testMutation = useTestLlmConfigConnection()

  // 打开时以当前绑定回填（read-modify-write 的「读」侧）
  useEffect(() => {
    if (!open) return
    setLlmId(binding.llmConfigId != null ? String(binding.llmConfigId) : '')
    setPromptId(binding.promptTemplateId != null ? String(binding.promptTemplateId) : '')
    const p = binding.params
    setTemperature(typeof p.temperature === 'number' ? String(p.temperature) : '')
    setMaxTokens(typeof p.max_tokens === 'number' ? String(p.max_tokens) : '')
    setTimeoutSec(typeof p.timeout === 'number' ? String(p.timeout) : '')
    setRetry(typeof p.max_retries === 'number' ? String(p.max_retries) : '')
    setErrors({})
    setTestResult(null)
    setCredentialChoice('')
    // 仅在抽屉打开 / 切换角色时回填，避免查询刷新重置正在编辑的表单
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, def.key])

  // Escape 关闭
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  // 提示词选项：优先展示该角色后端校验的类型，无匹配时回退全量
  const typedPrompts = prompts.filter((p) => p.template_type === def.promptType)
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

  const buildInput = (): RoleBindingInput => {
    const params: Record<string, unknown> = { ...binding.params }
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
      llmConfigId: llmId ? Number(llmId) : null,
      promptTemplateId: promptId ? Number(promptId) : null,
      params,
    }
  }

  const onSaveClick = async () => {
    const input = buildInput()
    // 后端校验口径：llm 与提示词成对必填（必选角色强制；可选角色绑定即须成对）
    const nextErrors: { llm?: string; prompt?: string } = {}
    if (!input.llmConfigId) nextErrors.llm = def.required ? '必须选择 LLM 配置' : '启用角色时必须选择 LLM 配置'
    if (!input.promptTemplateId) nextErrors.prompt = '绑定 LLM 后必须选择提示词模板'
    setErrors(nextErrors)
    if (nextErrors.llm || nextErrors.prompt) return
    onSave(input)
  }

  const runTest = async () => {
    const id = llmId ? Number(llmId) : binding.llmConfigId
    if (!id) {
      toast.info(`${def.name}：尚未绑定 LLM，无法测试`)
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
        toast.success(`${def.name}：测试通过${resp.data.latency_ms != null ? ` · ${resp.data.latency_ms}ms` : ''}`)
      } else {
        toast.error(`${def.name}：${resp.data.message || '测试失败'}`)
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
        aria-label="角色配置"
        className="flex w-[min(760px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(760px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <Bot className="ic-lg" style={{ color: 'var(--primary)' }} aria-hidden />
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-[15px] leading-snug">角色配置</SheetTitle>
            <SheetDescription className="cell-sub">当前编辑：{def.name}；保存后即时生效于问答链路</SheetDescription>
          </div>
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          {/* 角色职责（只读） */}
          <div className="callout info compact" style={{ marginBottom: 'var(--sp-3)' }}>
            <Info className="ic ic-sm" style={{ color: 'var(--info)', flex: 'none', marginTop: 2 }} aria-hidden />
            <div className="flex1">{def.duty}</div>
          </div>

          {/* ── ① 绑定（默认展开：LLM + 凭据 + 提示词模板） ── */}
          <details className="sec" open>
            <summary>
              <span className="sec-no">1</span>绑定
              <span className="cnt">
                {boundLlm ? llmLabel(boundLlm) : '未绑定'} · {boundPrompt?.template_name ?? '未绑定'}
              </span>
              <ChevronRight className="ic ic-sm chev" aria-hidden />
            </summary>
            <div className="sec-b">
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
                      推荐类型 {def.promptType}（{def.promptTypeName}）·{' '}
                      <Link to="/models/prompts" className="nowrap">
                        前往模板库
                      </Link>
                    </span>
                  )}
                </div>
              </div>
            </div>
          </details>

          {/* ── ② LLM 参数（默认折叠） ── */}
          <details className="sec">
            <summary>
              <span className="sec-no">2</span>LLM 参数
              <span className="cnt">
                temp {num(temperature) ?? def.suggestTemp} · max {num(maxTokens) ?? '—'}
              </span>
              <ChevronRight className="ic ic-sm chev" aria-hidden />
            </summary>
            <div className="sec-b">
              <div className="form-grid">
                <div className="field">
                  <label className="label" htmlFor="role-temp">
                    温度
                  </label>
                  <input
                    className="input num"
                    id="role-temp"
                    type="number"
                    min={0}
                    max={1}
                    step={0.1}
                    placeholder={String(def.suggestTemp)}
                    value={temperature}
                    onChange={(e) => setTemperature(e.target.value)}
                  />
                  <span className="help">判别 / 路由类角色建议 0–0.2</span>
                </div>
                <div className="field">
                  <label className="label" htmlFor="role-tokens">
                    max_tokens
                  </label>
                  <input
                    className="input num"
                    id="role-tokens"
                    type="number"
                    min={128}
                    max={32768}
                    step={128}
                    value={maxTokens}
                    onChange={(e) => setMaxTokens(e.target.value)}
                  />
                  <span className="help">单次输出上限，超出即截断</span>
                </div>
                <div className="field">
                  <label className="label" htmlFor="role-timeout">
                    超时秒数
                  </label>
                  <input
                    className="input num"
                    id="role-timeout"
                    type="number"
                    min={5}
                    max={300}
                    value={timeout}
                    onChange={(e) => setTimeoutSec(e.target.value)}
                  />
                  <span className="help">单次调用超时上限，超时计入重试</span>
                </div>
                <div className="field">
                  <label className="label" htmlFor="role-retry">
                    重试次数
                  </label>
                  <input
                    className="input num"
                    id="role-retry"
                    type="number"
                    min={0}
                    max={5}
                    value={retry}
                    onChange={(e) => setRetry(e.target.value)}
                  />
                  <span className="help">失败或校验不过时的自动重试上限</span>
                </div>
              </div>
            </div>
          </details>

          {/* ── ③ 测试连接（默认折叠）：凭据选择 + 连通性测试 ── */}
          <details className="sec">
            <summary>
              <span className="sec-no">3</span>测试连接
              <span className="cnt">
                {boundLlm ? llmLabel(boundLlm) : '未绑定 LLM'}
              </span>
              <ChevronRight className="ic ic-sm chev" aria-hidden />
            </summary>
            <div className="sec-b">
              <div className="field">
                <label className="label" htmlFor="role-test-credential">
                  测试凭据
                </label>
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
              </div>
              <div className="field" style={{ marginBottom: 0 }}>
                <span className="label">连通性测试</span>
                <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                  <button
                    className="btn sm"
                    disabled={!llmId || testMutation.isPending}
                    onClick={runTest}
                  >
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
                <span className="help">
                  对当前绑定的 LLM 配置发起一次连通性测试（不产生角色调用）；测试结果会注明实际使用的凭据来源
                </span>
              </div>
            </div>
          </details>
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
