// R2-D: 下拉轮子已迁移 shadcn 标准件
import { ChevronDown, SendHorizontal, Settings2, SlidersHorizontal, Square, X } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { LibraryRef } from '@/api/generated/model'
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

export interface ComposerKbOption {
  /** LibraryRef 三元组（QaAnswerRequest.libraries 项；匹配 studio_collection_metadata） */
  ref: { provider: string; db: string; collection: string }
  name: string
  /** 能力位（kb_filter 过滤用） */
  hybrid: boolean
  graph: boolean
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
  kbOptions: ComposerKbOption[]
  libraryRefs: LibraryRef[]
  onLibraryRefsChange: (refs: LibraryRef[]) => void
}

/** 底部输入区：Enter 发送 · Shift+Enter 换行；左下预设下拉，右下模型与思考强度合并下拉。 */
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
            aria-label="Agent 预设"
            title="Agent 预设（在系统配置中维护）"
            style={{ width: 160, height: 28, fontSize: 10.5 }}
            value={props.presetId != null ? String(props.presetId) : ''}
            onChange={(e) => props.onPresetChange(e.target.value ? Number(e.target.value) : undefined)}
            disabled={props.presets.length === 0}
          >
            {props.presets.length === 0 && <option value="">默认预设</option>}
            {props.presets.map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.name}
              </option>
            ))}
          </select>
          <a className="btn icon sm ghost" href="/system/agent-presets" title="Agent 预设管理" aria-label="Agent 预设管理">
            <Settings2 className="ic-sm ic" />
          </a>
          <select
            className="select"
            id="q-libraries"
            aria-label="知识库"
            title="本次会话检索的知识库（预设只约束能力，具体库在此选择）"
            style={{ width: 170, height: 28, fontSize: 10.5 }}
            value=""
            onChange={(e) => {
              const ref = props.kbOptions.find((kb) => kb.ref.collection === e.target.value)?.ref
              if (ref && !props.libraryRefs.some((r) => r.collection === ref.collection && r.provider === ref.provider && r.db === ref.db)) {
                props.onLibraryRefsChange([...props.libraryRefs, ref])
              }
            }}
            disabled={props.kbOptions.length === 0}
          >
            <option value="">{props.libraryRefs.length ? `已选 ${props.libraryRefs.length} 个知识库` : '选择知识库…'}</option>
            {props.kbOptions
              .filter((kb) => !props.libraryRefs.some((r) => r.collection === kb.ref.collection && r.provider === kb.ref.provider && r.db === kb.ref.db))
              .map((kb) => (
                <option key={`${kb.ref.provider}::${kb.ref.db}::${kb.ref.collection}`} value={kb.ref.collection}>
                  {kb.name}
                  {kb.hybrid ? ' · 混合' : ''}
                  {kb.graph ? ' · 图谱' : ''}
                </option>
              ))}
          </select>
          {props.libraryRefs.length > 0 && (
            <button
              type="button"
              className="btn icon sm ghost"
              title="清空已选知识库"
              aria-label="清空已选知识库"
              onClick={() => props.onLibraryRefsChange([])}
            >
              <X className="ic-sm ic" />
            </button>
          )}
          <span className="flex1" />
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
      <div className="field c-foot" style={{ margin: '7px auto 0', maxWidth: 900, pointerEvents: 'auto' }}>
        <span className="help spread mono" style={{ margin: 0, fontSize: 10 }}>
          <span className="row wrap" style={{ gap: 5 }}>
            <span>{props.presets.find((p) => p.id === props.presetId)?.name ?? '默认预设'}</span>
            <span>·</span>
            <span>{modelLabel}</span>
            <span>·</span>
            <span>
              思考 {effortLabel(props.effort)}
            </span>
            <span>·</span>
            <span>{props.libraryRefs.length} 个知识库</span>
          </span>
          <span className="nowrap">/ 命令 · @ 文档 · ⏎ 发送</span>
        </span>
      </div>
    </div>
  )
}
