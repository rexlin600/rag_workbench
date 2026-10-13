/**
 * 目录快照抽屉（原型 drawer-snapshot*）：操作列 i-eye / 信息卡「完整快照」入口。
 * 数据优先取目录（useGetModel by model_key），无目录命中时回落到配置行自带字段。
 */
import { Info } from 'lucide-react'
import type { CatalogModel } from '@/api/generated/model'
import { useGetModel } from '@/api/generated/model-management/model-management'
import { ModelMgmtCapabilityPills, ModelMgmtPill } from './ModelMgmtPills'
import { ModelMgmtDrawer } from './ModelMgmtOverlay'
import type { SnapshotCard } from './ModelMgmtCatalogPicker'
import { LLM_CAPABILITIES } from '../lib/catalog'

const MODE_PILL: Record<string, { cls: 'blue' | 'cyan' | 'rose'; text: string }> = {
  llm: { cls: 'blue', text: '对话' },
  embedding: { cls: 'cyan', text: '向量化' },
  rerank: { cls: 'rose', text: '重排' },
}

export function ModelMgmtSnapshotDrawer({
  open,
  onClose,
  mode,
  modelKey,
  fallback,
  onRefill,
}: {
  open: boolean
  onClose: () => void
  mode: 'llm' | 'embedding' | 'rerank'
  /** provider/model_name 形式的目录键（空 = 无目录命中） */
  modelKey?: string
  /** 配置行/抽屉拼装的兜底快照 */
  fallback: SnapshotCard
  /** 「按快照回填参数」回调（回填默认参数） */
  onRefill?: () => void
}) {
  const detail = useGetModel({ model_key: modelKey ?? '' }, {
    query: { enabled: open && !!modelKey },
  })
  const catalog: CatalogModel | undefined = open && modelKey ? detail.data?.data : undefined
  const card: SnapshotCard = catalog
    ? {
        ...fallback,
        modelKey: catalog.model_key,
        title: catalog.id || catalog.name,
        from: `来自目录快照 · ${catalog.source || 'litellm'}`,
        capabilities: mode === 'llm' ? catalog : undefined,
      }
    : fallback
  const pill = MODE_PILL[mode]

  return (
    <ModelMgmtDrawer
      open={open}
      onClose={onClose}
      wide
      title={`${card.title} · 目录快照`}
      subtitle={`${card.modelKey || '（无目录条目）'} · LiteLLM 口径`}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            关闭
          </button>
          <button
            type="button"
            className="btn primary"
            onClick={() => {
              onRefill?.()
              onClose()
            }}
          >
            按快照回填参数
          </button>
        </>
      }
    >
      <h4>快照数据</h4>
      <div className="snap-grid" style={{ gridTemplateColumns: `repeat(${Math.min(card.kvs.length, 4)}, minmax(0, 1fr))` }}>
        {card.kvs.map((kv) => (
          <div key={kv.k} className="snap-kv">
            <div className="k">{kv.k}</div>
            <div className="v">{kv.v}</div>
          </div>
        ))}
      </div>
      {card.costNote ? (
        <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
          {card.costNote}
        </div>
      ) : null}

      <h4>能力</h4>
      <div className="row wrap" style={{ gap: 6 }}>
        {mode === 'llm' ? (
          card.capabilities ? (
            <ModelMgmtCapabilityPills model={card.capabilities} />
          ) : (
            <ModelMgmtCapabilityPills {...(card.capabilityFlags ?? { vision: false, reasoning: false, json: false, func: false })} />
          )
        ) : (
          <ModelMgmtPill cls={pill.cls} mono>
            {pill.text}
          </ModelMgmtPill>
        )}
        {mode === 'llm' && !card.capabilities && !card.capabilityFlags?.vision && !card.capabilityFlags?.reasoning && !card.capabilityFlags?.json && !card.capabilityFlags?.func ? (
          <span className="muted" style={{ fontSize: 12 }}>
            目录未声明能力（{LLM_CAPABILITIES.map((c) => c.label).join(' / ')} 以本地配置为准）
          </span>
        ) : null}
      </div>

      <h4>{mode === 'llm' ? '支持参数（supported_openai_params）' : '支持参数'}</h4>
      <span className="mono">{card.params.join(',')}</span>

      <div className="callout info" style={{ marginTop: 'var(--sp-4)' }}>
        <Info className="ic" style={{ color: 'var(--info)' }} />
        <span>目录参数仅用于回填；运行时以当前配置为准。</span>
      </div>
    </ModelMgmtDrawer>
  )
}
