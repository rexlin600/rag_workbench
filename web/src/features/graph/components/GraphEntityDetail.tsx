import { useState } from 'react'
import { CircleHelp, GitFork, Pencil, Sparkles, Star, Trash2, X } from 'lucide-react'
import { formatRelativeTime } from '@/lib/format'
import type { GraphEntity, GraphRelation } from '@/api/generated/model'

/** 右栏：EntityDetail —— 实体属性 + 展开邻居 + 以此为起点提问 + 关系列表 + 纠偏编辑/合并/删除。 */

export interface EntityRelationRow {
  relation: GraphRelation
  dir: '→' | '←'
  otherId: string
  otherName: string
}

interface GraphEntityDetailProps {
  entity: GraphEntity | null
  /** 实体数据最近拉取时间（详情接口 dataUpdatedAt）。 */
  updatedAt?: string | null
  relationRows: EntityRelationRow[]
  starred: boolean
  onToggleStar: () => void
  onExpand: () => void
  onAskFromEntity: () => void
  onSelectOther: (id: string) => void
  onRelHover: (relationId: string | null) => void
  onEditSave: (patch: { name: string; type: string; aliases: string; description: string }) => void
  editing: boolean
  onMerge: (mergedEntityId: string) => void
  onDelete: () => void
  onDeleteRelation: (relation: GraphRelation) => void
}

export function GraphEntityDetail({
  entity,
  updatedAt,
  relationRows,
  starred,
  onToggleStar,
  onExpand,
  onAskFromEntity,
  onSelectOther,
  onRelHover,
  onEditSave,
  editing,
  onMerge,
  onDelete,
  onDeleteRelation,
}: GraphEntityDetailProps) {
  const [editOpen, setEditOpen] = useState(false)
  const [form, setForm] = useState({ name: '', type: '', aliases: '', description: '' })
  const [mergeId, setMergeId] = useState('')

  if (!entity) {
    return (
      <aside className="pane">
        <div className="pane-pad">
          <div className="empty" style={{ padding: '40px 12px' }}>
            <div className="e-ic">
              <CircleHelp className="ic ic-lg" aria-hidden />
            </div>
            <div className="e-t">未选中实体</div>
            <p>点击画布节点或搜索定位后，在此查看实体详情。</p>
          </div>
        </div>
      </aside>
    )
  }

  const startEdit = () => {
    setForm({
      name: entity.name,
      type: entity.type,
      aliases: entity.aliases.join(' · '),
      description: entity.description ?? '',
    })
    setEditOpen((v) => !v)
  }

  return (
    <aside className="pane">
      <div className="pane-pad">
        <div className="row" style={{ gap: 8 }}>
          <h3 style={{ fontSize: 15 }}>{entity.name}</h3>
          <span className="badge info">{entity.type}</span>
          <span className="spacer flex1" />
          <button className="btn ghost icon sm" title="收藏实体" aria-label="收藏实体" onClick={onToggleStar}>
            <Star className="ic ic-sm" aria-hidden fill={starred ? 'currentColor' : 'none'} />
          </button>
          <button className="btn ghost icon sm" title="纠偏编辑" aria-label="纠偏编辑" onClick={startEdit}>
            <Pencil className="ic ic-sm" aria-hidden />
          </button>
        </div>
        <div className="num muted break-anywhere" style={{ margin: '3px 0 10px' }}>
          {entity.id} · 出现于 {entity.sources.length} 个分块
        </div>
        <p style={{ fontSize: 12.5, lineHeight: 1.75 }}>{entity.description || '（暂无描述）'}</p>

        {editOpen ? (
          <div className="card" style={{ margin: '12px 0' }}>
            <div className="card-b" style={{ padding: 12 }}>
              <div className="row" style={{ marginBottom: 8 }}>
                <b style={{ fontSize: 13 }}>纠偏编辑</b>
                <span className="spacer flex1" />
                <button className="btn ghost icon sm" title="收起" aria-label="收起编辑" onClick={() => setEditOpen(false)}>
                  <X className="ic ic-sm" aria-hidden />
                </button>
              </div>
              <div className="field">
                <label className="label" htmlFor="ge-name">
                  名称
                </label>
                <input className="input" id="ge-name" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
              </div>
              <div className="field">
                <label className="label" htmlFor="ge-type">
                  类型
                </label>
                <input className="input" id="ge-type" value={form.type} onChange={(e) => setForm((f) => ({ ...f, type: e.target.value }))} />
              </div>
              <div className="field">
                <label className="label" htmlFor="ge-aliases">
                  别名（· 分隔）
                </label>
                <input className="input" id="ge-aliases" value={form.aliases} onChange={(e) => setForm((f) => ({ ...f, aliases: e.target.value }))} />
              </div>
              <div className="field">
                <label className="label" htmlFor="ge-desc">
                  描述
                </label>
                <textarea className="textarea" id="ge-desc" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
              </div>
              <div className="row">
                <button
                  className="btn primary sm"
                  disabled={editing}
                  onClick={() => onEditSave(form)}
                >
                  {editing ? '保存中…' : '保存'}
                </button>
                <button className="btn sm" onClick={() => setEditOpen(false)}>
                  取消
                </button>
              </div>
              <hr className="divider" style={{ margin: '12px 0 10px' }} />
              <div className="label">合并实体（并入当前，别名并集、边重挂）</div>
              <div className="row" style={{ gap: 6 }}>
                <input
                  className="input mono"
                  placeholder="被合并实体 ID"
                  aria-label="被合并实体 ID"
                  value={mergeId}
                  onChange={(e) => setMergeId(e.target.value)}
                />
                <button className="btn sm" disabled={!mergeId.trim()} onClick={() => onMerge(mergeId.trim())}>
                  合并
                </button>
              </div>
              <div className="row" style={{ marginTop: 12 }}>
                <span className="spacer flex1" />
                <button className="btn danger sm" onClick={onDelete}>
                  <Trash2 className="ic ic-sm" aria-hidden />
                  删除实体
                </button>
              </div>
            </div>
          </div>
        ) : null}

        <div className="label" style={{ marginTop: 14 }}>
          属性
        </div>
        <dl className="kv">
          <dt>别名</dt>
          <dd>
            {entity.aliases.length ? (
              <>
                {entity.aliases.slice(0, 3).join(' · ')} <span className="muted">（{entity.aliases.length} 个）</span>
              </>
            ) : (
              <span className="muted">—</span>
            )}
          </dd>
          <dt>首次出现</dt>
          <dd>
            {entity.sources[0] ? (
              <>
                {/* /pipeline/documents/:id 已退役（详情收敛至知识库工作台抽屉），此处仅展示检索侧标识 */}
                <span className="mono">文档 {entity.sources[0].doc_id.slice(0, 8)}</span> · 块{' '}
                <span className="mono">#{entity.sources[0].chunk_id.slice(0, 8)}</span>
              </>
            ) : (
              <span className="muted">—</span>
            )}
          </dd>
          <dt>类型</dt>
          <dd>{entity.type}</dd>
          <dt>最近更新</dt>
          <dd className="num">{formatRelativeTime(updatedAt ?? null)}</dd>
        </dl>

        <div className="label" style={{ marginTop: 14 }}>
          关联关系 <span className="num muted">{relationRows.length}</span>
        </div>
        {relationRows.map(({ relation, dir, otherId, otherName }) => (
          <div
            className="rel"
            key={relation.id}
            onMouseEnter={() => onRelHover(relation.id)}
            onMouseLeave={() => onRelHover(null)}
          >
            <span className="dir">{dir}</span>
            <a
              href="#"
              onClick={(e) => {
                e.preventDefault()
                onSelectOther(otherId)
              }}
            >
              {otherName}
            </a>
            <span className="spacer flex1" />
            <span className="badge neutral">{relation.type}</span>
            <button
              className="btn ghost icon sm del"
              title="删除关系"
              aria-label={`删除关系 ${relation.type}`}
              onClick={() => onDeleteRelation(relation)}
            >
              <Trash2 className="ic ic-sm" aria-hidden />
            </button>
          </div>
        ))}
        {relationRows.length === 0 ? <p className="muted" style={{ fontSize: 12.5 }}>当前子图内暂无关联关系</p> : null}

        <div className="row wrap" style={{ marginTop: 16 }}>
          <button className="btn primary sm" onClick={onAskFromEntity}>
            <Sparkles className="ic ic-sm" aria-hidden />
            以此为起点提问
          </button>
          <button className="btn sm" onClick={onExpand}>
            <GitFork className="ic ic-sm" aria-hidden />
            展开邻居
          </button>
        </div>

        <hr className="divider" style={{ margin: '16px 0 10px' }} />
        <p className="muted" style={{ fontSize: 11, lineHeight: 1.7, margin: 0 }}>
          <CircleHelp className="ic ic-sm" style={{ verticalAlign: -2 }} aria-hidden />
          关系行 hover 会在画布中高亮对应边；点击实体切换右侧详情；双击节点展开邻居。
        </p>
      </div>
    </aside>
  )
}
