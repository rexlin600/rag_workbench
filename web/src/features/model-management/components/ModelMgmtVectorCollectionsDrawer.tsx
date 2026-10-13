/**
 * 集合浏览抽屉（vector Tab 操作列「详情」）：useListVectorCollections(provider, db)
 * 展示该实例下集合清单（名称/维度/度量/混合检索/描述）。
 */
import { Database } from 'lucide-react'
import { useListVectorCollections } from '@/api/generated/pipeline/pipeline'
import type { VectorCollectionView } from '@/api/generated/model'
import { formatDate } from '@/lib/format'
import { ModelMgmtDrawer } from './ModelMgmtOverlay'

export function ModelMgmtVectorCollectionsDrawer({
  open,
  onClose,
  provider,
  db,
  displayName,
}: {
  open: boolean
  onClose: () => void
  provider: string
  db: string
  displayName: string
}) {
  const { data, isLoading } = useListVectorCollections(provider, db, { page: 1, size: 20 }, { query: { enabled: open } })
  const collections: VectorCollectionView[] = data?.data?.items ?? []

  return (
    <ModelMgmtDrawer open={open} onClose={onClose} wide title={`集合浏览 · ${displayName}`} subtitle={`${provider}/${db} · 共 ${data?.data?.total ?? collections.length} 个集合`}>
      {isLoading ? (
        <div className="muted row" style={{ justifyContent: 'center', padding: 32 }}>
          <Database className="ic ic-spin" />
          加载集合中…
        </div>
      ) : collections.length === 0 ? (
        <div className="empty">
          <div className="e-ic">
            <Database className="ic" />
          </div>
          <div className="e-t">暂无集合</div>
          <p>该实例下尚未创建集合；知识库入库时会按「集合前缀 + kb_id」自动建集合。</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>集合</th>
                <th className="num">维度</th>
                <th>度量</th>
                <th>混合检索</th>
                <th>说明</th>
                <th className="sortable">创建时间</th>
              </tr>
            </thead>
            <tbody>
              {collections.map((c) => (
                <tr key={c.name}>
                  <td className="cell-main mono">{c.name}</td>
                  <td className="num">{c.dimension ?? '—'}</td>
                  <td>{c.metric_type ?? '—'}</td>
                  <td>{c.enable_hybrid_search ? <span className="badge ok">BM25 + 向量</span> : <span className="badge neutral">仅向量</span>}</td>
                  <td className="muted">{c.description ?? '—'}</td>
                  <td className="num">{formatDate(c.created_at ?? null)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </ModelMgmtDrawer>
  )
}
