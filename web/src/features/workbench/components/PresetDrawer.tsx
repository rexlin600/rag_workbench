import { Fragment, useEffect, useState, type ReactNode } from 'react'
import {
  ArrowDownUp, Blocks, Check as CheckIcon, ChevronLeft, ChevronRight, Database, FileText, FileStack, Filter,
  Info, Layers, Lightbulb, MessageSquareText, Percent, Route, Ruler, Save, SlidersHorizontal,
  Tag, Target, PenLine, ToggleLeft, type LucideIcon,
} from 'lucide-react'
import {
  Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle,
} from '@/components/ui/sheet'
import { FormCard, FormFooter, Pill, UnitWrap } from '@/components/form-kit'
import { cn } from '@/lib/utils'
import { ProviderIconSelect } from '@/features/model-management/components/ModelMgmtProviderIcon'
import type { Preset } from '@/api/generated/model'

export type RetrievalMode = 'vector' | 'hybrid' | 'local' | 'global' | 'graph' | 'mix'
export const RETRIEVAL_MODES: { value: RetrievalMode; label: string; desc: string }[] = [
  { value: 'hybrid', label: '混合检索', desc: '向量 + 关键词融合，适合大多数知识问答' },
  { value: 'vector', label: '稠密检索', desc: '语义相似优先，适合改述与同义问法' },
  { value: 'local', label: '局部图谱', desc: '围绕命中实体扩展关系与证据' },
  { value: 'graph', label: '图谱检索', desc: '沿实体关系检索，适合关联与溯源' },
  { value: 'global', label: '全局检索', desc: '基于社区摘要回答综述与对比问题' },
  { value: 'mix', label: '综合模式', desc: '融合向量、局部图谱和全局检索' },
]
export const retrievalModeLabel = (value: string) => RETRIEVAL_MODES.find((item) => item.value === value)?.label ?? value

export interface KbOption { id?: number; key: string; name: string; embedding: string; dimension: number | null; provider: string; db: string }
export interface ModelOption { id: number; label: string; /** 厂商标识（下拉显示厂商标识图标；提示词模板等无厂商） */ provider?: string }
export interface PromptOption extends ModelOption { templateType: number }
export interface PresetFormValues {
  name: string; description: string; enabled: boolean
  kb_filter: { any_of?: string[]; all_of?: string[]; none_of?: string[] } | null
  intent_config: Preset['intent_config']; planner_config: Preset['planner_config']
  retrieval_config: Preset['retrieval_config']; context_config: Preset['context_config']
  answer_config: NonNullable<Preset['answer_config']>
}
interface Props { open: boolean; mode: 'create' | 'edit'; preset: Preset | null; kbOptions: KbOption[]; llmOptions: ModelOption[]; promptOptions: PromptOption[]; rerankModels: ModelOption[]; saving: boolean; onClose: () => void; onSubmit: (values: PresetFormValues) => void }
interface FormState {
  name: string; description: string; enabled: boolean; kbRequireHybrid: boolean; kbRequireGraph: boolean; kbExcludeGraph: boolean
  intentLlmId: number; intentPromptId: number; intentTemperature: number
  plannerLlmId: number; plannerPromptId: number; plannerTemperature: number; plannerMaxQueryChars: number
  answerPromptId: number
  retrieveN: number; contextTopK: number; threshold: number; mode: RetrievalMode
  rerank: boolean; rerankModelId: number | null; rerankTopN: number
  parentInject: boolean; parentMode: 'window' | 'full'; parentWindow: number; parentMax: number
}
function initialState(preset: Preset | null, prompts: PromptOption[]): FormState {
  // 模型不设默认：意图/规划 LLM 必须由用户显式选择（不同预设场景模型各异）
  return {
    name: preset?.name ?? '', description: preset?.description ?? '', enabled: preset?.enabled ?? true,
    kbRequireHybrid: (preset?.kb_filter?.all_of ?? []).includes('hybrid'), kbRequireGraph: (preset?.kb_filter?.all_of ?? []).includes('graph'), kbExcludeGraph: (preset?.kb_filter?.none_of ?? []).includes('graph'),
    intentLlmId: preset?.intent_config.llm_config_id ?? 0, intentPromptId: preset?.intent_config.prompt_template_id ?? prompts.find((item) => item.templateType === 12)?.id ?? 0, intentTemperature: Number(preset?.intent_config.llm_parameters?.temperature ?? 0.1),
    plannerLlmId: preset?.planner_config.llm_config_id ?? 0, plannerPromptId: preset?.planner_config.prompt_template_id ?? prompts.find((item) => item.templateType === 2)?.id ?? 0, plannerTemperature: Number(preset?.planner_config.llm_parameters?.temperature ?? 0.1), plannerMaxQueryChars: preset?.planner_config.max_query_chars ?? 1000,
    // 应答节只配提示词模板：应答模型固定走全局编排（知识问答页可按次覆盖）
    answerPromptId: preset?.answer_config?.prompt_template_id ?? prompts.find((item) => item.templateType === 1)?.id ?? 0,
    retrieveN: preset?.retrieval_config.retrieve_n ?? 20, contextTopK: preset?.retrieval_config.top_k ?? 10, threshold: preset?.retrieval_config.similarity_threshold ?? 0.2, mode: (preset?.retrieval_config.retrieval_mode as RetrievalMode) ?? 'hybrid',
    rerank: preset?.retrieval_config.enable_rerank ?? false, rerankModelId: preset?.retrieval_config.rerank_model_id ?? null, rerankTopN: preset?.retrieval_config.rerank_top_n ?? 10,
    parentInject: preset?.context_config.enable_parent_context ?? false, parentMode: preset?.context_config.parent_inject_mode ?? 'window', parentWindow: preset?.context_config.parent_window_tokens ?? 600, parentMax: preset?.context_config.parent_max_tokens ?? 8000,
  }
}

/* ---- v3：分步向导（参考老版问答配置的多步骤形态）：按执行顺序拆 4 步，步内只显示相关分节卡 ---- */
const WIZ_STEPS: { label: string; desc: string; cards: string[] }[] = [
  { label: '基础信息', desc: '名称场景 · 知识库约束', cards: ['pc-base', 'pc-kb'] },
  { label: '检索链路', desc: '意图识别 · 检索规划', cards: ['pc-intent', 'pc-planner'] },
  { label: '召回与上下文', desc: '召回参数 · 重排 · 父块注入', cards: ['pc-retrieval', 'pc-rerank', 'pc-context'] },
  { label: '应答生成', desc: '应答提示词模板', cards: ['pc-answer'] },
]

export function PresetDrawer(props: Props) {
  const { open, preset, llmOptions, promptOptions, rerankModels } = props
  const [form, setForm] = useState(() => initialState(preset, promptOptions))
  const [step, setStep] = useState(0)
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((old) => ({ ...old, [key]: value }))
  useEffect(() => { if (open) { setForm(initialState(preset, promptOptions)); setStep(0) } }, [open, preset, promptOptions])
  const intentPrompts = promptOptions.filter((item) => item.templateType === 12)
  const plannerPrompts = promptOptions.filter((item) => item.templateType === 2)
  const answerPrompts = promptOptions.filter((item) => item.templateType === 1)
  const errors = [!form.name.trim() && '请填写预设名称', (!form.intentLlmId || !form.intentPromptId) && '请完整配置意图识别', (!form.plannerLlmId || !form.plannerPromptId) && '请完整配置检索规划', !form.answerPromptId && '请选择应答提示词模板', form.retrieveN < 20 && '初始候选不能低于 20', form.threshold < 0.2 && '相似度阈值不能低于 0.2', form.contextTopK < 10 && '最终上下文不能低于 10', form.contextTopK > form.retrieveN && '最终上下文不能超过初始候选', form.rerank && form.rerankModelId == null && '开启重排序后请选择模型', form.rerank && (form.rerankTopN < form.contextTopK || form.rerankTopN > form.retrieveN) && '重排保留数应位于最终上下文与初始候选之间'].filter(Boolean) as string[]
  const submit = () => {
    if (errors.length) return
    const all_of = [...(form.kbRequireHybrid ? ['hybrid'] : []), ...(form.kbRequireGraph ? ['graph'] : [])]
    const none_of = form.kbExcludeGraph ? ['graph'] : []
    props.onSubmit({
      name: form.name.trim(), description: form.description.trim(), enabled: form.enabled,
      kb_filter: all_of.length || none_of.length ? { ...(all_of.length ? { all_of } : {}), ...(none_of.length ? { none_of } : {}) } : null,
      intent_config: { llm_config_id: form.intentLlmId, prompt_template_id: form.intentPromptId, llm_parameters: { temperature: form.intentTemperature } },
      planner_config: { enabled: true, llm_config_id: form.plannerLlmId, prompt_template_id: form.plannerPromptId, llm_parameters: { temperature: form.plannerTemperature }, max_query_chars: form.plannerMaxQueryChars },
      answer_config: { prompt_template_id: form.answerPromptId },
      retrieval_config: { ...(preset?.retrieval_config ?? {}), retrieve_n: form.retrieveN, top_k: form.contextTopK, similarity_threshold: form.threshold, retrieval_mode: form.mode, enable_rerank: form.rerank, rerank_model_id: form.rerank ? form.rerankModelId : null, rerank_top_n: form.rerank ? form.rerankTopN : undefined },
      context_config: { enable_parent_context: form.parentInject, inject_parent_content: form.parentInject, parent_inject_mode: form.parentMode, parent_window_tokens: form.parentWindow, parent_max_tokens: form.parentMax },
    })
  }
  /* ---- v3：分步向导派生状态（卡头药丸 / 步骤红点） ---- */
  const llmLabel = (id: number) => llmOptions.find((item) => item.id === id)?.label ?? '请选择'
  const promptLabel = (id: number) => promptOptions.find((item) => item.id === id)?.label ?? '请选择'
  const intentOk = Boolean(form.intentLlmId) && Boolean(form.intentPromptId)
  const plannerOk = Boolean(form.plannerLlmId) && Boolean(form.plannerPromptId)
  const answerOk = Boolean(form.answerPromptId)
  const rerankAlert = form.rerank && (form.rerankModelId == null || form.rerankTopN < form.contextTopK || form.rerankTopN > form.retrieveN)
  const retrievalBad = form.retrieveN < 20 || form.threshold < 0.2 || form.contextTopK < 10 || form.contextTopK > form.retrieveN
  const cardAlerts: Record<string, boolean> = {
    'pc-base': !form.name.trim(), 'pc-kb': false,
    'pc-intent': !intentOk, 'pc-planner': !plannerOk,
    'pc-retrieval': retrievalBad, 'pc-rerank': rerankAlert, 'pc-context': false,
    'pc-answer': !answerOk,
  }
  if (!open) return null
  const cards: Record<string, ReactNode> = {
    'pc-base': <FormCard id="pc-base" icon={PenLine} title="基础信息" meta={<Pill tone={form.enabled ? 'good' : 'muted'}>{form.enabled ? '问答生效位' : '已停用'}</Pill>}>
      <div className="grid g2">
        <Field label="预设名称" icon={Tag} help="编辑模式下名称由系统锁定" helpTone="key"><input className="input" value={form.name} disabled={props.mode === 'edit'} onChange={(e) => set('name', e.target.value)} /></Field>
        <label className="field"><span className="label"><ToggleLeft className="fld-ic" aria-hidden />启用</span><span className="row"><input type="checkbox" role="switch" className="switch" checked={form.enabled} onChange={(e) => set('enabled', e.target.checked)} /></span><span className="help">全局仅一个预设生效：启用后将自动停用其余预设</span></label>
      </div>
      <Field label="适用场景" icon={FileText}><textarea className="textarea" rows={2} value={form.description} onChange={(e) => set('description', e.target.value)} /></Field>
    </FormCard>,
    'pc-kb': <FormCard id="pc-kb" icon={Database} title="知识库约束" meta={<Pill>{[form.kbRequireHybrid, form.kbRequireGraph, form.kbExcludeGraph].filter(Boolean).length} / 3 项启用</Pill>}>
      <div className="grid g3">
        <Check label="要求混合索引" checked={form.kbRequireHybrid} onChange={(v) => set('kbRequireHybrid', v)} />
        <Check label="要求图谱产物" checked={form.kbRequireGraph} onChange={(v) => setForm((old) => ({ ...old, kbRequireGraph: v, kbExcludeGraph: v ? false : old.kbExcludeGraph }))} />
        <Check label="排除图谱产物" checked={form.kbExcludeGraph} onChange={(v) => setForm((old) => ({ ...old, kbExcludeGraph: v, kbRequireGraph: v ? false : old.kbRequireGraph }))} />
      </div>
      <div className="help">只限定能力，不绑定具体库；问答时按约束筛选候选知识库</div>
    </FormCard>,
    'pc-intent': <FormCard id="pc-intent" icon={Lightbulb} title="意图识别" meta={<Pill tone={intentOk ? 'on' : 'bad'}>{intentOk ? `${llmLabel(form.intentLlmId)} · ${form.intentTemperature}` : '未配置'}</Pill>}>
      <StageFields prefix="intent" modelId={form.intentLlmId} promptId={form.intentPromptId} temperature={form.intentTemperature} models={llmOptions} prompts={intentPrompts} onModel={(v) => set('intentLlmId', v)} onPrompt={(v) => set('intentPromptId', v)} onTemperature={(v) => set('intentTemperature', v)} />
      <div className="help">链路前置：判断用户意图与问题改写，决定后续检索策略</div>
    </FormCard>,
    'pc-planner': <FormCard id="pc-planner" icon={Route} title="检索规划" meta={<Pill tone={plannerOk ? 'on' : 'bad'}>{plannerOk ? `问题 ≤ ${form.plannerMaxQueryChars} 字` : '未配置'}</Pill>}>
      <StageFields prefix="planner" modelId={form.plannerLlmId} promptId={form.plannerPromptId} temperature={form.plannerTemperature} models={llmOptions} prompts={plannerPrompts} onModel={(v) => set('plannerLlmId', v)} onPrompt={(v) => set('plannerPromptId', v)} onTemperature={(v) => set('plannerTemperature', v)} />
      <Field label="最大问题长度" icon={Ruler} help="超过该长度的用户问题在规划前会被截断"><UnitWrap unit="字"><input className="input num" type="number" min={1} value={form.plannerMaxQueryChars} onChange={(e) => set('plannerMaxQueryChars', Number(e.target.value))} /></UnitWrap></Field>
    </FormCard>,
    'pc-retrieval': <FormCard id="pc-retrieval" icon={Target} title="召回与模式" meta={<><Pill tone={retrievalBad ? 'bad' : 'on'}>{retrievalModeLabel(form.mode)}</Pill><Pill>{form.retrieveN} → {form.contextTopK}</Pill></>}>
      <div className="grid g3">
        <Field label="初始候选" icon={Layers} help="最低 20"><UnitWrap unit="≥20"><input className="input num" type="number" min={20} value={form.retrieveN} onChange={(e) => set('retrieveN', Number(e.target.value))} /></UnitWrap></Field>
        <Field label="相似度阈值" icon={Percent} help="低于阈值的命中将被过滤"><UnitWrap unit="0–1"><input className="input num" type="number" min={0.2} max={1} step={0.05} value={form.threshold} onChange={(e) => set('threshold', Number(e.target.value))} /></UnitWrap></Field>
        <Field label="最终上下文" icon={FileStack} help="注入答案的分块数，最低 10"><UnitWrap unit="≥10"><input className="input num" type="number" min={10} value={form.contextTopK} onChange={(e) => set('contextTopK', Number(e.target.value))} /></UnitWrap></Field>
      </div>
      <div className="grid g2" style={{ marginTop: 8 }}>
        {RETRIEVAL_MODES.map((item) => <label key={item.value} className="card" style={{ padding: 10, cursor: 'pointer', borderColor: form.mode === item.value ? 'var(--primary)' : undefined }}><span className="row"><input type="radio" name="retrieval-mode" checked={form.mode === item.value} onChange={() => set('mode', item.value)} /><b>{item.label}</b></span><span className="help">{item.desc}</span></label>)}
      </div>
    </FormCard>,
    'pc-rerank': <FormCard id="pc-rerank" icon={ArrowDownUp} title="重排序" meta={<Pill tone={rerankAlert ? 'bad' : 'muted'}>{rerankAlert ? '参数越界' : form.rerank ? `保留 ${form.rerankTopN}` : '默认关闭'}</Pill>}>
      <Check label="启用二阶段精排" checked={form.rerank} onChange={(v) => set('rerank', v)} />
      {form.rerank && <div className="grid g2" style={{ marginTop: 8 }}><SelectField label="重排序模型" value={form.rerankModelId ?? 0} options={rerankModels} onChange={(v) => set('rerankModelId', v || null)} /><Field label="重排保留数" icon={Filter} help="介于最终上下文与初始候选之间"><UnitWrap unit={`${form.contextTopK}–${form.retrieveN}`}><input className="input num" type="number" value={form.rerankTopN} onChange={(e) => set('rerankTopN', Number(e.target.value))} /></UnitWrap></Field></div>}
    </FormCard>,
    'pc-context': <FormCard id="pc-context" icon={Blocks} title="上下文注入" meta={<Pill tone={form.parentInject ? 'on' : 'muted'}>{form.parentInject ? (form.parentMode === 'window' ? '命中窗口' : '父块全文') : '默认关闭'}</Pill>}>
      <Check label="启用父块上下文注入" checked={form.parentInject} onChange={(v) => set('parentInject', v)} />
      {form.parentInject && <div className="grid g3" style={{ marginTop: 8 }}><Field label="注入模式"><select className="select" value={form.parentMode} onChange={(e) => set('parentMode', e.target.value as 'window' | 'full')}><option value="window">命中窗口</option><option value="full">父块全文</option></select></Field><Field label="窗口 tokens"><UnitWrap unit="tk"><input className="input num" type="number" value={form.parentWindow} onChange={(e) => set('parentWindow', Number(e.target.value))} /></UnitWrap></Field><Field label="全文上限"><UnitWrap unit="tk"><input className="input num" type="number" value={form.parentMax} onChange={(e) => set('parentMax', Number(e.target.value))} /></UnitWrap></Field></div>}
    </FormCard>,
    'pc-answer': <FormCard id="pc-answer" icon={MessageSquareText} title="应答生成" meta={<Pill tone={answerOk ? 'on' : 'bad'}>{answerOk ? promptLabel(form.answerPromptId) : '未配置'}</Pill>}>
      <Field label="提示词模板" icon={FileText}><ProviderIconSelect ariaLabel="应答提示词模板" value={form.answerPromptId ? String(form.answerPromptId) : ''} onValueChange={(v) => set('answerPromptId', Number(v))} placeholder="请选择" options={answerPrompts.map((item) => ({ value: String(item.id), label: item.label, iconProvider: item.provider ?? null }))} /></Field>
      <div className="note tip"><Info aria-hidden />应答模型不随预设绑定：固定取系统问答编排默认（知识问答页可按次临时覆盖），预设只约束应答话术。</div>
    </FormCard>,
  }
  const last = step === WIZ_STEPS.length - 1
  return <Sheet open onOpenChange={(value) => !value && props.onClose()}>
    <SheetContent side="right" aria-label="问答预设配置" className="flex w-[min(880px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(880px,94vw)]">
      <SheetHeader className="drawer-h flex-row items-center gap-2.5"><SlidersHorizontal className="ic-lg" style={{ color: 'var(--primary)' }} /><div><SheetTitle className="text-[15px] leading-snug">{props.mode === 'create' ? '新建问答预设' : '配置问答预设'}</SheetTitle><SheetDescription className="cell-sub">四步引导：基础信息 → 检索链路 → 召回与上下文 → 应答生成</SheetDescription></div></SheetHeader>
      <div className="wiz-steps" role="tablist" aria-label="配置步骤">
        {WIZ_STEPS.map((s, i) => (
          <button
            key={s.label}
            type="button"
            role="tab"
            aria-selected={i === step}
            title={s.desc}
            className={cn('wiz-step', i === step && 'cur', i < step && 'done')}
            onClick={() => setStep(i)}
          >
            <span className="wiz-step-no">{i < step ? <CheckIcon aria-hidden /> : i + 1}</span>
            <span className="wiz-step-main"><span className="wiz-step-t">{s.label}</span><span className="wiz-step-d">{s.desc}</span></span>
            {s.cards.some((id) => cardAlerts[id]) ? <span className="wiz-step-err" aria-hidden /> : null}
          </button>
        ))}
      </div>
      <div className="f-body">
        <div className="f-cards">
          {WIZ_STEPS[step].cards.map((id) => <Fragment key={id}>{cards[id]}</Fragment>)}
        </div>
      </div>
      <FormFooter alerts={errors}>
        {step > 0 && <button className="btn" onClick={() => setStep(step - 1)}><ChevronLeft className="ic-sm" aria-hidden />上一步</button>}
        <button className="btn" onClick={props.onClose}>取消</button>
        {last
          ? <button className="btn primary" disabled={Boolean(errors.length) || props.saving} onClick={submit}><Save className="ic-sm" aria-hidden />{props.saving ? '保存中…' : '保存预设'}</button>
          : <button className="btn primary" onClick={() => setStep(step + 1)}>下一步<ChevronRight className="ic-sm" aria-hidden /></button>}
      </FormFooter>
    </SheetContent>
  </Sheet>
}

function Field({ label, icon: Icon, help, helpTone = 'tip', children }: { label: string; icon?: LucideIcon; help?: string; helpTone?: 'tip' | 'key' | 'ok'; children: ReactNode }) {
  return <label className="field"><span className="label">{Icon && <Icon className="fld-ic" aria-hidden />}{label}</span>{children}{help && (helpTone === 'key' ? <span className="note key"><Info aria-hidden />{help}</span> : <span className="help">{help}</span>)}</label>
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) { return <label className="row field" style={{ cursor: 'pointer', gap: 8 }}><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span>{label}</span></label> }
function SelectField({ label, value, options, onChange }: { label: string; value: number; options: ModelOption[]; onChange: (value: number) => void }) {
  return <Field label={label}><ProviderIconSelect ariaLabel={label} value={value ? String(value) : ''} onValueChange={(v) => onChange(Number(v))} placeholder="请选择" options={options.map((item) => ({ value: String(item.id), label: item.label, iconProvider: item.provider ?? null }))} /></Field>
}
function StageFields({ prefix, modelId, promptId, temperature, models, prompts, onModel, onPrompt, onTemperature }: { prefix: string; modelId: number; promptId: number; temperature: number; models: ModelOption[]; prompts: PromptOption[]; onModel: (value: number) => void; onPrompt: (value: number) => void; onTemperature: (value: number) => void }) { return <div className="grid g3"><SelectField label="任务模型" value={modelId} options={models} onChange={onModel} /><SelectField label="提示词模板" value={promptId} options={prompts} onChange={onPrompt} /><Field label="温度"><input id={`${prefix}-temperature`} className="input num" type="number" min={0} max={2} step={0.1} value={temperature} onChange={(e) => onTemperature(Number(e.target.value))} /></Field></div> }
