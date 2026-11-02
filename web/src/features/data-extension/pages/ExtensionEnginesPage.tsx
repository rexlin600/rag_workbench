// Tab 与评测任务页同款下划线样式（tokens.css .tabs/.tab/.cnt）
/**
 * ExtensionEnginesPage — /data/engines/:kind（kind ∈ parsing·web-search）。
 * 「数据与扩展 → 扩展引擎」：解析引擎（内置 loader + 远程引擎）/ 网络搜索 两 Tab。
 */
import '@/features/model-management/model-mgmt.css'
import { useState } from 'react'
import {
  useListParsingEngines,
  useListWebSearchConfigs,
} from '@/api/generated/model-management/model-management'
import { cn } from '@/lib/utils'
import type { ParsingEngineView, WebSearchConfigView } from '@/api/generated/model'
import { ParsingEngineDrawer } from '../components/ParsingEngineDrawer'
import { ParsingEngineTab } from '../components/ParsingEngineTab'
import { WebSearchDrawer } from '../components/WebSearchDrawer'
import { WebSearchTab } from '../components/WebSearchTab'

type PageKind = 'parsing' | 'web-search'

const KIND_TABS: Array<{ kind: PageKind; label: string }> = [
  { kind: 'parsing', label: '解析引擎' },
  { kind: 'web-search', label: '网络搜索' },
]

export function ExtensionEnginesPage({ kind: kindProp = 'parsing', onKindChange }: {
  kind?: PageKind
  onKindChange?: (kind: PageKind) => void
}) {
  const active = (KIND_TABS.some((t) => t.kind === kindProp) ? kindProp : 'parsing') as PageKind

  /* Tab 计数（轻量 size=1 查询） */
  const parsingCount = useListParsingEngines({ page: 1, size: 1 }).data?.data?.total
  const webCount = useListWebSearchConfigs({ page: 1, size: 1 }).data?.data?.total
  const counts: Record<PageKind, number | undefined> = {
    parsing: parsingCount,
    'web-search': webCount,
  }

  /* 抽屉状态 */
  const [parsingDrawer, setParsingDrawer] = useState<{ editing: ParsingEngineView | null; defaultType?: string } | null>(null)
  const [webDrawer, setWebDrawer] = useState<{ editing: WebSearchConfigView | null } | null>(null)

  return (
    <>
        <div className="toolbar">
          <div className="tabs seg2" role="tablist" aria-label="按引擎类型切换">
            {KIND_TABS.map((t) => (
              <button
                key={t.kind}
                type="button"
                role="tab"
                aria-selected={active === t.kind}
                className={cn('tab', active === t.kind && 'active')}
                onClick={() => onKindChange?.(t.kind)}
              >
                {t.label}
                <span className="cnt">{counts[t.kind] ?? '—'}</span>
              </button>
            ))}
          </div>
        </div>

        {active === 'parsing' ? (
          <ParsingEngineTab
            onOpenDrawer={(editing, defaultType) => setParsingDrawer({ editing, defaultType })}
          />
        ) : null}
        {active === 'web-search' ? (
          <WebSearchTab onOpenDrawer={(editing) => setWebDrawer({ editing })} />
        ) : null}

      <ParsingEngineDrawer
        open={!!parsingDrawer}
        editing={parsingDrawer?.editing ?? null}
        defaultType={parsingDrawer?.defaultType}
        onClose={() => setParsingDrawer(null)}
      />
      <WebSearchDrawer
        open={!!webDrawer}
        editing={webDrawer?.editing ?? null}
        onClose={() => setWebDrawer(null)}
      />
    </>
  )
}
