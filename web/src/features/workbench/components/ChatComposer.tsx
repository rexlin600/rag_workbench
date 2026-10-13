import { useState } from 'react'
import { ChevronDown, SendHorizontal, Settings2, SlidersHorizontal, Square } from 'lucide-react'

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
}

export interface ChatComposerProps {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  streaming: boolean
  onStop: () => void
  presets: { id: number; name: string }[]
  presetId: number | undefined
  onPresetChange: (id: number | undefined) => void
  models: ComposerModelOption[]
  modelKey: string | undefined
  onModelChange: (key: string | undefined) => void
  effort: ReasoningEffort
  onEffortChange: (effort: ReasoningEffort) => void
  kbCount: number
}

/** 底部输入区：Enter 发送 · Shift+Enter 换行；左下预设下拉，右下模型与思考强度合并下拉。 */
export function ChatComposer(props: ChatComposerProps) {
  const { value, onChange, streaming } = props
  const [runtimeOpen, setRuntimeOpen] = useState(false)
  const modelLabel = props.models.find((m) => m.key === props.modelKey)?.label ?? props.modelKey ?? '默认模型'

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
          maxWidth: 900,
          margin: '0 auto',
          padding: '12px 12px 10px 36px',
          border: '1px solid var(--input)',
          borderRadius: 14,
          background: 'var(--card)',
          boxShadow: 'var(--shadow-pop)',
          pointerEvents: 'auto',
        }}
      >
        <span
          aria-hidden="true"
          style={{ position: 'absolute', top: 12, left: 13, color: 'var(--primary)', font: '700 14px/1 var(--font-mono)' }}
        >
          &gt;
        </span>
        <textarea
          id="q-input"
          rows={2}
          placeholder="输入问题，使用 @ 引用文档，输入 / 查看命令…"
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
            minHeight: 42,
            padding: 0,
            border: 0,
            outline: 'none',
            resize: 'none',
            background: 'transparent',
            fontFamily: 'var(--font-mono)',
            fontSize: 12.5,
            lineHeight: 1.6,
            color: 'var(--foreground)',
          }}
        />
        <div className="row wrap" style={{ marginTop: 8, gap: 6 }}>
          <select
            className="select"
            id="q-preset"
            aria-label="问答模板"
            title="问答模板（在问答模板页维护）"
            style={{ width: 160, height: 28, fontSize: 10.5 }}
            value={props.presetId != null ? String(props.presetId) : ''}
            onChange={(e) => props.onPresetChange(e.target.value ? Number(e.target.value) : undefined)}
            disabled={props.presets.length === 0}
          >
            {props.presets.length === 0 && <option value="">默认模板</option>}
            {props.presets.map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.name}
              </option>
            ))}
          </select>
          <a className="btn icon sm ghost" href="/workbench/presets" title="问答模板管理" aria-label="问答模板管理">
            <Settings2 className="ic-sm ic" />
          </a>
          <span className="flex1" />
          <div className="dropdown qa-runtime" style={{ position: 'relative' }}>
            <button
              type="button"
              className="btn sm"
              style={{ minWidth: 210, justifyContent: 'flex-start', borderColor: 'transparent', background: 'var(--secondary)', fontFamily: 'var(--font-mono)', fontSize: 10.5 }}
              aria-haspopup="menu"
              aria-expanded={runtimeOpen}
              title="选择模型与思考强度"
              onClick={() => setRuntimeOpen((v) => !v)}
            >
              <SlidersHorizontal className="ic-sm ic" />
              <span className="truncate">{modelLabel}</span>
              <span className="muted">·</span>
              <span>思考{effortLabel(props.effort)}</span>
              <ChevronDown className="ic-sm ic" style={{ marginLeft: 'auto' }} />
            </button>
            {runtimeOpen && (
              <div
                className="menu"
                role="menu"
                aria-label="模型与思考设置"
                style={{ width: 270, top: 'auto', bottom: 'calc(100% + 6px)', padding: 6 }}
                onClick={() => setRuntimeOpen(false)}
              >
                <div
                  className="menu-label"
                  style={{ padding: '6px 9px 3px', color: 'var(--muted-fg)', font: '700 9.5px/1.4 var(--font-mono)', letterSpacing: '.08em', textTransform: 'uppercase' }}
                >
                  模型
                </div>
                {props.models.length === 0 && <div className="item" style={{ color: 'var(--muted-fg)' }}>暂无可用模型</div>}
                {props.models.map((m) => (
                  <button
                    type="button"
                    key={m.key}
                    role="menuitemradio"
                    aria-checked={m.key === props.modelKey}
                    className={'item' + (m.key === props.modelKey ? ' on' : '')}
                    style={{
                      minHeight: 30,
                      fontFamily: 'var(--font-mono)',
                      fontSize: 11.5,
                      color: m.key === props.modelKey ? 'var(--primary)' : undefined,
                    }}
                    onClick={() => props.onModelChange(m.key)}
                  >
                    {m.label}
                  </button>
                ))}
                <div className="sep" />
                <div
                  className="menu-label"
                  style={{ padding: '6px 9px 3px', color: 'var(--muted-fg)', font: '700 9.5px/1.4 var(--font-mono)', letterSpacing: '.08em', textTransform: 'uppercase' }}
                >
                  思考强度
                </div>
                {EFFORT_OPTIONS.map((o) => (
                  <button
                    type="button"
                    key={o.value}
                    role="menuitemradio"
                    aria-checked={o.value === props.effort}
                    className={'item' + (o.value === props.effort ? ' on' : '')}
                    style={{
                      minHeight: 30,
                      fontFamily: 'var(--font-mono)',
                      fontSize: 11.5,
                      color: o.value === props.effort ? 'var(--primary)' : undefined,
                    }}
                    onClick={() => props.onEffortChange(o.value)}
                  >
                    {o.label}
                  </button>
                ))}
              </div>
            )}
          </div>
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
      <div className="field c-foot" style={{ margin: '7px auto 0', maxWidth: 900, pointerEvents: 'auto' }}>
        <span className="help spread mono" style={{ margin: 0, fontSize: 10 }}>
          <span className="row wrap" style={{ gap: 5 }}>
            <span>{props.presets.find((p) => p.id === props.presetId)?.name ?? '默认模板'}</span>
            <span>·</span>
            <span>{modelLabel}</span>
            <span>·</span>
            <span>
              思考 {effortLabel(props.effort)}
            </span>
            <span>·</span>
            <span>{props.kbCount} 个知识库</span>
          </span>
          <span className="nowrap">/ 命令 · @ 文档 · ⏎ 发送</span>
        </span>
      </div>
    </div>
  )
}
