/**
 * 模型管理域 · 胶囊族（model-mgmt.css 的 .pill 体系）：
 * - ModelMgmtPill：彩色胶囊（特性 / endpoint / 向量库类型）
 * - ModelMgmtCapabilityPills：能力中文胶囊（视觉/深度思考/JSON 输出/工具调用）
 * - ModelMgmtConnBadge：连通状态徽章（已连通 ok / 连接失败 err / 未测试 neutral）
 * - ModelMgmtPromptTypePill：提示词类型胶囊（含「系统 + 用户」双段徽章）
 */
import { Bot, Braces, CircleCheck, CircleX, CircleQuestionMark, FileJson, GitFork, Image as ImageIcon, MessageSquareText, Network, Search, SlidersHorizontal, Star, Table, Wand, Wrench } from 'lucide-react'
import type { CatalogModel } from '@/api/generated/model'
import { LLM_CAPABILITIES, capabilityValue } from '../lib/catalog'
import { promptTypeMeta } from '../lib/promptTypes'

type PillCls = 'blue' | 'violet' | 'green' | 'orange' | 'gray' | 'cyan' | 'rose'

export function ModelMgmtPill({
  cls,
  mono,
  icon,
  children,
}: {
  cls: PillCls
  mono?: boolean
  icon?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <span className={`pill ${cls}${mono ? ' mono' : ''}`}>
      {icon}
      {children}
    </span>
  )
}

/** 能力胶囊：supports_vision/reasoning(response_schema 缺省)/json/function → 中文。 */
export function ModelMgmtCapabilityPills({
  model,
  vision,
  reasoning,
  json,
  func,
}: {
  model?: CatalogModel
  vision?: boolean
  reasoning?: boolean
  json?: boolean
  func?: boolean
}) {
  const icons = {
    vision: <ImageIcon className="ic ic-sm" />,
    reasoning: <Bot className="ic ic-sm" />,
    json: <FileJson className="ic ic-sm" />,
    function: <Wrench className="ic ic-sm" />,
  } as const
  return (
    <div className="row wrap" style={{ gap: 4 }}>
      {LLM_CAPABILITIES.map((cap) => {
        const on = model
          ? capabilityValue(model, cap.key)
          : cap.key === 'vision'
            ? !!vision
            : cap.key === 'reasoning'
              ? !!reasoning
              : cap.key === 'json'
                ? !!json
                : !!func
        if (!on) return null
        return (
          <ModelMgmtPill key={cap.key} cls={cap.cls} icon={icons[cap.key]}>
            {cap.label}
          </ModelMgmtPill>
        )
      })}
    </div>
  )
}

/** 连通状态徽章：ok=已连通 / err=连接失败 / 未测试（未测试带 dot）。 */
export function ModelMgmtConnBadge({ status }: { status: 'ok' | 'err' | 'untested' | 'testing' }) {
  if (status === 'ok') {
    return (
      <span className="badge ok">
        <CircleCheck className="ic ic-sm" />
        已连通
      </span>
    )
  }
  if (status === 'err') {
    return (
      <span className="badge err">
        <CircleX className="ic ic-sm" />
        连接失败
      </span>
    )
  }
  if (status === 'testing') {
    return (
      <span className="badge info">
        <span className="dot" />
        测试中…
      </span>
    )
  }
  return (
    <span className="badge neutral">
      <span className="dot" />
      未测试
    </span>
  )
}

/** 提示词类型胶囊（+「系统 + 用户」双段徽章）。 */
export function ModelMgmtPromptTypePill({
  code,
  showDuo = true,
}: {
  code: number | null | undefined
  showDuo?: boolean
}) {
  const meta = promptTypeMeta(code)
  const icon = promptTypeIcon(meta.key)
  return (
    <span className="row wrap" style={{ gap: 4 }}>
      <ModelMgmtPill cls={meta.cls} icon={icon}>
        {meta.label}
      </ModelMgmtPill>
      {showDuo && meta.duo ? <span className="badge neutral">系统 + 用户</span> : null}
    </span>
  )
}

/** 提示词类型图标（原型 TYPE.ic 映射）。 */
const PROMPT_TYPE_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  rag: MessageSquareText,
  intent: GitFork,
  plan: Search,
  rewrite: Wand,
  scoring: Star,
  extract: Braces,
  graph: Network,
  rerank: SlidersHorizontal,
  table: Table,
  guide: CircleQuestionMark,
}

function promptTypeIcon(key: string): React.ReactNode {
  const Icon = PROMPT_TYPE_ICONS[key]
  return Icon ? <Icon className="ic ic-sm" /> : null
}
