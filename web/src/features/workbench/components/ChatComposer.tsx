// R2-D: 下拉轮子已迁移 shadcn 标准件
import { ChevronDown, Plus, SendHorizontal, SlidersHorizontal, Square } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ModelMgmtProviderIcon } from '@/features/model-management/components/ModelMgmtProviderIcon'

export type ReasoningEffort = 'off' | 'minimal' | 'low' | 'medium' | 'high'

export const EFFORT_OPTIONS: { value: ReasoningEffort; label: string }[] = [
  { value: 'off', label: '关闭' },
  { value: 'minimal', label: '极简' },
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]

export const effortLabel = (value: ReasoningEffort): string =>
  EFFORT_OPTIONS.find((o) => o.value === value)?.label ?? '关闭'

export interface ComposerModelOption {
  /** provider/model（QaAnswerRequest.model_key） */
  key: string
  label: string
  /** 厂商标识（下拉与触发器显示厂商标识图标；缺省不显示） */
  provider?: string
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

/** 底部输入区：Enter 发送 · Shift+Enter 换行。
 *  Nebula 减法：知识库范围由默认预设（kb_filter）圈定并在发送时自动携带，
 *  预设不在此页暴露 —— 用户侧只感知「模型 + 思考强度」。 */
export function ChatComposer(props: ChatComposerProps) {
  const { value, onChange, streaming } = props
  const currentModel = props.models.find((m) => m.key === props.modelKey)
  const modelLabel = currentModel?.label ?? props.modelKey ?? '默认模型'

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
      <div
        className="box"
        style={{
          position: 'relative',
          maxWidth: 760,
          margin: '0 auto',
          padding: '10px 12px 10px 44px',
          border: '1px solid var(--border)',
          borderRadius: 18,
          background: 'var(--card)',
          boxShadow: 'var(--shadow-pop)',
          pointerEvents: 'auto',
        }}
      >
        <Plus className="ic" aria-hidden style={{ position: 'absolute', top: 17, left: 15, color: 'var(--muted-fg)' }} />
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
          style={{
            width: '100%',
            minHeight: 34,
            padding: 0,
            border: 0,
            outline: 'none',
            resize: 'none',
            background: 'transparent',
            fontFamily: 'var(--font-sans)',
            fontSize: 13.5,
            lineHeight: 1.6,
            color: 'var(--foreground)',
          }}
        />
        <div className="row wrap" style={{ marginTop: 8, gap: 6 }}>
          {/* R2-D: 下拉轮子换 shadcn DropdownMenu（radio 组：模型 / 思考强度） */}
          <DropdownMenu>
            <DropdownMenuTrigger
              className="btn sm inline-flex"
              style={{ minWidth: 210, justifyContent: 'flex-start', borderColor: 'transparent', background: 'var(--secondary)', fontFamily: 'var(--font-mono)', fontSize: 10.5 }}
              title="选择模型与思考强度"
            >
              <SlidersHorizontal className="ic-sm ic" />
              {currentModel?.provider && (
                <ModelMgmtProviderIcon provider={currentModel.provider} size="sm" />
              )}
              <span className="truncate">{modelLabel}</span>
              <span className="muted">·</span>
              <span>思考{effortLabel(props.effort)}</span>
              <ChevronDown className="ic-sm ic" style={{ marginLeft: 'auto' }} />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              side="top"
              align="end"
              aria-label="模型与思考设置"
              className="menu w-[270px] p-1.5"
            >
              <div
                className="menu-label"
                style={{ padding: '6px 9px 3px', color: 'var(--muted-fg)', font: '700 9.5px/1.4 var(--font-mono)', letterSpacing: '.08em', textTransform: 'uppercase' }}
              >
                模型
              </div>
              {props.models.length === 0 && <div className="item px-2 py-1.5 text-muted-foreground">暂无可用模型</div>}
              <DropdownMenuRadioGroup value={props.modelKey ?? ''} onValueChange={(v) => props.onModelChange(v)}>
                {props.models.map((m) => (
                  <DropdownMenuRadioItem
                    key={m.key}
                    value={m.key}
                    className="item cursor-pointer font-mono text-[11.5px] data-[highlighted]:text-primary data-[state=checked]:text-primary"
                  >
                    {m.provider && <ModelMgmtProviderIcon provider={m.provider} size="xs" />}
                    {m.label}
                  </DropdownMenuRadioItem>
                ))}
              </DropdownMenuRadioGroup>
              <DropdownMenuSeparator className="sep" />
              <div
                className="menu-label"
                style={{ padding: '6px 9px 3px', color: 'var(--muted-fg)', font: '700 9.5px/1.4 var(--font-mono)', letterSpacing: '.08em', textTransform: 'uppercase' }}
              >
                思考强度
              </div>
              <DropdownMenuRadioGroup
                value={props.effort}
                onValueChange={(v) => props.onEffortChange(v as ReasoningEffort)}
              >
                {EFFORT_OPTIONS.map((o) => (
                  <DropdownMenuRadioItem
                    key={o.value}
                    value={o.value}
                    className="item cursor-pointer font-mono text-[11.5px] data-[highlighted]:text-primary data-[state=checked]:text-primary"
                  >
                    {o.label}
                  </DropdownMenuRadioItem>
                ))}
              </DropdownMenuRadioGroup>
            </DropdownMenuContent>
          </DropdownMenu>
          {streaming ? (
            <button type="button" className="btn icon" id="q-stop" title="停止生成（Esc）" aria-label="停止生成" onClick={props.onStop}>
              <Square className="ic" />
            </button>
          ) : (
            <button type="button" className="btn primary icon" id="q-send" title="发送（⏎）" aria-label="发送" onClick={send}>
              <SendHorizontal className="ic" />
            </button>
          )}
        </div>
      </div>
      <div className="field c-foot" style={{ margin: '7px auto 0', maxWidth: 760, pointerEvents: 'auto' }}>
        <span className="help spread mono" style={{ margin: 0, fontSize: 10 }}>
          <span className="muted">检索范围由系统预设自动决定，无需配置</span>
          <span className="nowrap">⏎ 发送</span>
        </span>
      </div>
    </div>
  )
}
