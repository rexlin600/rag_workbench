// R2-D: 下拉轮子已迁移 shadcn 标准件
// Composer 重设计 v3（照抄 DeepSeek 切换模型的样子）：
//   · 思考开关 = DeepSeek「深度思考」式幽灵 chip：灯泡图标 + 文字，开启时主色点亮
//   · 模型切换 = 模型名幽灵 chip + 干净下拉：常规字体、悬停浅灰、选中项蓝色对勾（无圆点/无底色条）
//   · 菜单选中后保持打开，点外部 / Esc 才关闭；滑杆换档同样不关菜单
// 注意：菜单弹层禁用旧 .menu / .item 类 —— 那套类为原型 .dropdown.open 服务（默认 display:none），
// shadcn Content 走 Portal 挂到 body，永远不会命中 .dropdown.open，菜单因此整体不可见（切换失效根因）。
import { useRef } from 'react'
import { ChevronDown, Check, Lightbulb, SendHorizontal, Square } from 'lucide-react'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { ModelMgmtProviderIcon } from '@/features/model-management/components/ModelMgmtProviderIcon'

export type ReasoningEffort = 'off' | 'minimal' | 'low' | 'medium' | 'high'

/** UI 五档 ↔ 后端 Literal["minimal","low","medium","high"]（answer.py）单调映射：
 *  关 → off（请求不下发）· 低 → minimal · 中 → low · 高 → medium · 极高 → high（API 上限）。 */
export const EFFORT_OPTIONS: { value: ReasoningEffort; label: string; desc: string }[] = [
  { value: 'off', label: '关', desc: '直接检索作答，速度最快' },
  { value: 'minimal', label: '低', desc: '轻量思考，几乎不等待' },
  { value: 'low', label: '中', desc: '思考与速度均衡' },
  { value: 'medium', label: '高', desc: '深度思考，质量优先' },
  { value: 'high', label: '极高', desc: '最强推理，耗时最长' },
]

export const effortLabel = (value: ReasoningEffort): string =>
  EFFORT_OPTIONS.find((o) => o.value === value)?.label ?? '关'

export interface ComposerModelOption {
  /** provider/model（QaAnswerRequest.model_key） */
  key: string
  label: string
  /** 厂商标识（下拉与触发器显示厂商标识图标；缺省不显示） */
  provider?: string
  /** 是否支持思考过程（LlmConfig.supports_reasoning；不支持时隐藏思考开关） */
  supportsReasoning?: boolean
}

export interface ChatComposerProps {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  streaming: boolean
  onStop: () => void
  models: ComposerModelOption[]
  modelKey: string | undefined
  onModelChange: (key: string | undefined) => void
  effort: ReasoningEffort
  onEffortChange: (effort: ReasoningEffort) => void
}

/** 思考强度滑杆（五档离散：点击 / 拖拽换档，←→ 微调；slider 不关菜单，便于连续调节）。 */
function EffortSlider(props: { value: ReasoningEffort; onChange: (v: ReasoningEffort) => void }) {
  const trackRef = useRef<HTMLDivElement>(null)
  const index = Math.max(0, EFFORT_OPTIONS.findIndex((o) => o.value === props.value))
  const last = EFFORT_OPTIONS.length - 1
  const current = EFFORT_OPTIONS[index] ?? EFFORT_OPTIONS[0]

  const setFromClientX = (clientX: number) => {
    const rect = trackRef.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return
    const ratio = (clientX - rect.left) / rect.width
    const next = EFFORT_OPTIONS[Math.min(last, Math.max(0, Math.round(ratio * last)))]
    if (next && next.value !== props.value) props.onChange(next.value)
  }

  return (
    <div style={{ padding: '10px 8px 8px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <span
          style={{
            color: 'var(--muted-fg)',
            font: '700 9.5px/1.4 var(--font-mono)',
            letterSpacing: '.08em',
            textTransform: 'uppercase',
          }}
        >
          思考强度
        </span>
        <span className={`effort-value${index === 0 ? ' off' : ''}`}>{current.label}</span>
      </div>
      <div
        ref={trackRef}
        role="slider"
        tabIndex={0}
        aria-label="思考强度"
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={index}
        aria-valuetext={current.label}
        onPointerDown={(e) => {
          try {
            e.currentTarget.setPointerCapture(e.pointerId)
          } catch {
            /* 指针已失效时忽略：点击换档不受影响，仅拖拽跟手降级 */
          }
          setFromClientX(e.clientX)
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) setFromClientX(e.clientX)
        }}
        onKeyDown={(e) => {
          if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
          e.preventDefault()
          e.stopPropagation() // 焦点在滑杆上时不让 Radix 拿方向键去巡菜单项
          const next = EFFORT_OPTIONS[Math.min(last, Math.max(0, index + (e.key === 'ArrowRight' ? 1 : -1)))]
          if (next && next.value !== props.value) props.onChange(next.value)
        }}
        className="effort-slider"
      >
        {/* 轨道（左右内收 8px）· 渐变填充 · 白色旋钮 · 档位标签（label 的 pointerdown 冒泡到容器即换档） */}
        <span className="rail" />
        <span className="fill" style={{ width: `calc((100% - 16px) * ${(index / last).toFixed(4)})` }} />
        <span className="knob" style={{ left: `calc((100% - 16px) * ${(index / last).toFixed(4)})` }} />
        {EFFORT_OPTIONS.map((o, i) => (
          <span
            key={o.value}
            className={`stop-label${i === index ? ' active' : ''}`}
            style={{ left: `calc((100% - 16px) * ${(i / last).toFixed(4)} + 8px)` }}
          >
            {o.label}
          </span>
        ))}
      </div>
      {/* 档位标签悬在轨道下方 ~15px，这里留足间距避免与描述黏连 */}
      <div style={{ marginTop: 27, fontSize: 10, color: 'var(--muted-fg)' }}>{current.desc}</div>
    </div>
  )
}

/** 底部输入区：Enter 发送 · Shift+Enter 换行。
 *  Nebula 减法：知识库范围由默认预设（kb_filter）圈定并在发送时自动携带，
 *  预设与检索范围均不在此页暴露 —— 用户侧只感知「模型 + 思考强度」。 */
export function ChatComposer(props: ChatComposerProps) {
  const { value, onChange, streaming } = props
  const currentModel = props.models.find((m) => m.key === props.modelKey)
  const modelLabel = currentModel?.label ?? props.modelKey ?? '默认模型'
  // D4 对齐：仅显式 true 视为支持思考；不支持则思考开关整个不出现
  const reasoningSupported = currentModel?.supportsReasoning === true
  const thinkingOn = reasoningSupported && props.effort !== 'off'

  const send = () => {
    if (streaming) return
    props.onSend()
  }

  return (
    <div
      className="composer"
      style={{
        position: 'absolute',
        zIndex: 20,
        inset: 'auto 0 0 0',
        padding: '38px 26px 16px',
        background:
          'linear-gradient(to bottom, transparent 0, color-mix(in oklab, var(--background) 90%, transparent) 28%, var(--background) 58%)',
        pointerEvents: 'none',
      }}
    >
      <div className="box">
        <textarea
          id="q-input"
          rows={1}
          placeholder="询问 GraphRAG…"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
          style={{ minHeight: 34, fontSize: 13.5 }}
        />
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 4, marginTop: 8 }}>
          {/* 思考开关（DeepSeek「深度思考」式：幽灵 chip，开启主色点亮；模型不支持时整个不渲染） */}
          {reasoningSupported && (
            <DropdownMenu>
              <DropdownMenuTrigger
                className={`composer-chip ghost${thinkingOn ? ' active' : ''}`}
                title="调整思考强度"
                aria-label="调整思考强度"
              >
                <Lightbulb size={13} aria-hidden style={{ flex: 'none' }} />
                <span>思考{thinkingOn ? ` · ${effortLabel(props.effort)}` : ''}</span>
                <ChevronDown className="chev" size={12} aria-hidden />
              </DropdownMenuTrigger>
              <DropdownMenuContent
                side="top"
                align="end"
                sideOffset={8}
                data-composer-menu
                className="w-[260px] border-border/60 bg-popover/90 p-1 shadow-[var(--shadow-pop)] backdrop-blur-sm"
              >
                <EffortSlider value={props.effort} onChange={props.onEffortChange} />
              </DropdownMenuContent>
            </DropdownMenu>
          )}

          {/* 模型切换（DeepSeek 式下拉：模型名 + chevron，选中项蓝色对勾；选中后菜单保持打开） */}
          <DropdownMenu>
            <DropdownMenuTrigger className="composer-chip ghost" title="切换模型" aria-label="切换模型">
              {currentModel?.provider && <ModelMgmtProviderIcon provider={currentModel.provider} size="xs" />}
              <span className="truncate" style={{ minWidth: 0 }}>
                {modelLabel}
              </span>
              <ChevronDown className="chev" size={12} aria-hidden />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              side="top"
              align="end"
              sideOffset={8}
              data-composer-menu
              className="w-[240px] border-border/60 bg-popover/90 p-1 shadow-[var(--shadow-pop)] backdrop-blur-sm"
            >
              {props.models.length === 0 && (
                <div className="px-2 py-1.5 text-xs text-muted-foreground">暂无可用模型</div>
              )}
              {props.models.map((m) => (
                <DropdownMenuItem
                  key={m.key}
                  onSelect={(e) => {
                    e.preventDefault() // 保持菜单打开，点外部才关（交互与滑杆一致）
                    props.onModelChange(m.key)
                  }}
                  className="composer-model-item cursor-pointer gap-2 rounded-lg py-2 pr-2 pl-2 text-[13px]"
                >
                  {m.provider && <ModelMgmtProviderIcon provider={m.provider} size="xs" />}
                  <span className="truncate">{m.label}</span>
                  {m.key === props.modelKey && <Check size={14} className="check" aria-hidden />}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {streaming ? (
            <button
              type="button"
              className="btn icon"
              id="q-stop"
              title="停止生成（Esc）"
              aria-label="停止生成"
              onClick={props.onStop}
              style={{ borderRadius: 999 }}
            >
              <Square className="ic" />
            </button>
          ) : (
            <button
              type="button"
              className="btn primary icon"
              id="q-send"
              title="发送（⏎）"
              aria-label="发送"
              onClick={send}
              style={{ borderRadius: 999 }}
            >
              <SendHorizontal className="ic" />
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
