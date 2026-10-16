/**
 * 模型管理域 · 胶囊族（model-mgmt.css 的 .pill 体系）：
 * - ModelMgmtPill：彩色胶囊（特性 / endpoint / 向量库类型）
 * - ModelMgmtCapabilityPills：能力中文胶囊（深度思考/视觉/JSON 输出/工具调用）
 * - ModelMgmtProviderCapabilityPills：厂商能力彩色胶囊（大模型/嵌入/重排/向量库/搜索）
 * - ModelMgmtConnBadge：连通状态徽章（已连通 ok / 连接失败 err / 未测试 neutral）
 * - ModelMgmtPromptTypePill：提示词类型胶囊
 */
import { Bot, Brain, CircleCheck, CircleX, Code, Database, FileJson, FileStack, Gauge, GitFork, Hash, Image as ImageIcon, Languages, Layers, Lightbulb, MessageSquareText, Mic, Minimize2, Network, PackageOpen, Repeat, ScrollText, Search, Share2, SlidersHorizontal, Sparkles, Split, User, Wand, Wrench, Zap } from 'lucide-react'
import type { CatalogModel } from '@/api/generated/model'
import { LLM_CAPABILITIES, PROVIDER_CAPABILITIES, capabilityValue } from '../lib/catalog'
import { promptTypeMeta } from '../lib/promptTypes'

type PillCls = 'blue' | 'violet' | 'green' | 'orange' | 'gray' | 'cyan' | 'rose'

/** 场景图标唯一映射，供能力胶囊与“场景 → 厂商”选择器共用。 */
const PROVIDER_CAPABILITY_ICONS: Record<string, React.ReactNode> = {
  llm: <Sparkles className="ic ic-sm" />,
  embedding: <Hash className="ic ic-sm" />,
  rerank: <SlidersHorizontal className="ic ic-sm" />,
  vision: <ImageIcon className="ic ic-sm" />,
  asr: <Mic className="ic ic-sm" />,
  vector: <Database className="ic ic-sm" />,
  graph: <Share2 className="ic ic-sm" />,
  storage: <PackageOpen className="ic ic-sm" />,
  parsing: <FileStack className="ic ic-sm" />,
  websearch: <Search className="ic ic-sm" />,
}

export function ModelMgmtProviderCapabilityIcon({ capability }: { capability: string }) {
  return <span aria-hidden="true" style={{ display: 'inline-flex', flexShrink: 0 }}>{PROVIDER_CAPABILITY_ICONS[capability] ?? <Layers className="ic ic-sm" />}</span>
}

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

/** 能力胶囊：LLM_CAPABILITIES 固定顺序（深度思考/视觉/JSON 输出/工具调用），仅展示为 true 的项。 */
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

/** 厂商能力彩色胶囊：注册表 capabilities 按 PROVIDER_CAPABILITIES 固定顺序与配色渲染，
 * 未知能力回退灰胶囊展示原值。仅输出胶囊本身，换行容器（.row.wrap）由调用方提供。 */
export function ModelMgmtProviderCapabilityPills({ capabilities }: { capabilities: string[] }) {
  const known = PROVIDER_CAPABILITIES.filter((p) => capabilities.includes(p.key))
  const unknown = capabilities.filter((c) => !PROVIDER_CAPABILITIES.some((p) => p.key === c))
  return (
    <>
      {known.map((p) => (
        <ModelMgmtPill key={p.key} cls={p.cls} icon={<ModelMgmtProviderCapabilityIcon capability={p.key} />}>
          {p.label}
        </ModelMgmtPill>
      ))}
      {unknown.map((c) => (
        <ModelMgmtPill key={c} cls="gray">
          {c}
        </ModelMgmtPill>
      ))}
    </>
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

/** 提示词类型胶囊。 */
export function ModelMgmtPromptTypePill({ code }: { code: number | null | undefined }) {
  const meta = promptTypeMeta(code)
  const icon = promptTypeIcon(meta.key)
  return (
    <ModelMgmtPill cls={meta.cls} icon={icon}>
      {meta.label}
    </ModelMgmtPill>
  )
}

/** 提示词类型图标（key 对应 promptTypes.ts PROMPT_TYPES 的 key）。 */
const PROMPT_TYPE_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  rag: MessageSquareText,
  plan: Search,
  hyde: Lightbulb,
  rerank: SlidersHorizontal,
  summary: ScrollText,
  expand: Layers,
  decompose: Split,
  code_qa: Code,
  translate: Languages,
  refine: Sparkles,
  format: Repeat,
  intent: GitFork,
  doc_classify: FileStack,
  optimize: Wand,
  compress: Minimize2,
  direct: Zap,
  profile: User,
  memory: Brain,
  graph_extract: Network,
  ragas: Gauge,
  graph_keyword: Hash,
}

function promptTypeIcon(key: string): React.ReactNode {
  const Icon = PROMPT_TYPE_ICONS[key]
  return Icon ? <Icon className="ic ic-sm" /> : null
}
