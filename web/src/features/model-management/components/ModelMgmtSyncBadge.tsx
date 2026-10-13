/**
 * 目录同步状态（原型 model-configs.html 反馈③：页头保留「手动同步」，
 * 内容区顶部为同步状态 callout；useGetLatestCatalogSync + useCreateCatalogSync）。
 */
import { CircleCheck, Info, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { useCreateCatalogSync, useGetLatestCatalogSync } from '@/api/generated/model-management/model-management'
import { formatDate } from '@/lib/format'

export interface CatalogSyncState {
  status: string | undefined
  finishedAt: string
  modelCount: number | undefined
  syncing: boolean
  trigger: () => void
}

/** 手动同步 + 最近一次目录同步（页头按钮与状态条共用同一状态）。 */
export function useModelMgmtCatalogSync(): CatalogSyncState {
  const { data } = useGetLatestCatalogSync()
  const latest = data?.data
  const sync = useCreateCatalogSync()
  const [synced, setSynced] = useState(false)
  return {
    status: synced ? 'done' : latest?.status,
    finishedAt: synced ? '刚刚' : formatDate(latest?.finished_at ?? null),
    modelCount: latest?.model_count ?? 0,
    syncing: sync.isPending,
    trigger: () => sync.mutate(undefined, { onSuccess: () => setSynced(true) }),
  }
}

/** 页头「手动同步」按钮。 */
export function ModelMgmtSyncButton({ state }: { state: CatalogSyncState }) {
  return (
    <button
      type="button"
      className={`btn${state.syncing ? ' loading' : ''}`}
      disabled={state.syncing}
      onClick={state.trigger}
    >
      <RefreshCw className={`ic ic-sm${state.syncing ? ' ic-spin' : ''}`} />
      {state.syncing ? '同步中…' : '手动同步'}
    </button>
  )
}

/** 内容区顶部同步状态条。 */
export function ModelMgmtSyncBadge({ state }: { state: CatalogSyncState }) {
  const errored = state.status === 'error'
  return (
    <div className={`callout ${errored ? 'warn' : 'ok'}`} style={{ padding: '6px 12px', marginBottom: 'var(--sp-4)' }}>
      {errored ? (
        <Info className="ic" style={{ color: 'var(--warn)' }} />
      ) : (
        <CircleCheck className="ic" style={{ color: 'var(--ok)' }} />
      )}
      <div className="row wrap" style={{ gap: '2px 8px', flex: 1, fontSize: '12.5px' }}>
        <span>
          上次目录同步 <b className="num">{state.finishedAt}</b>
        </span>
        <span className="muted">·</span>
        <span>
          <b className="mono">LiteLLM</b> 源
        </span>
        <span className="muted">·</span>
        <span>
          <b className="num">{(state.modelCount ?? 0).toLocaleString('zh-CN')}</b> 个模型
        </span>
        <span className="muted">·</span>
        <span className="muted">每 2 小时自动同步</span>
      </div>
    </div>
  )
}
