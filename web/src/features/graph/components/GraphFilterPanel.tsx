import { Filter, Search } from 'lucide-react'
import type { GraphEntity } from '@/api/generated/model'

/** 左栏：实体搜索 + 类型/关系/度数筛选 + 图例（原型 graph-explore.html 左栏直译）。 */

export interface TypeFilterRow {
  label: string
  color: string
  shape: 'circle' | 'rect'
  count: number
  checked: boolean
}

interface GraphFilterPanelProps {
  searchValue: string
  onSearchChange: (value: string) => void
  onSearchEnter: () => void
  searchLoading: boolean
  searchResults: GraphEntity[]
  onPickResult: (entity: GraphEntity) => void
  typeRows: TypeFilterRow[]
  onToggleType: (label: string, checked: boolean) => void
  relationTypes: string[]
  relationFilter: string
  onRelationFilter: (value: string) => void
  degMin: string
  degMax: string
  onDegMin: (value: string) => void
  onDegMax: (value: string) => void
}

export function GraphFilterPanel({
  searchValue,
  onSearchChange,
  onSearchEnter,
  searchLoading,
  searchResults,
  onPickResult,
  typeRows,
  onToggleType,
  relationTypes,
  relationFilter,
  onRelationFilter,
  degMin,
  degMax,
  onDegMin,
  onDegMax,
}: GraphFilterPanelProps) {
  const squareTypes = typeRows.filter((r) => r.checked && r.shape === 'rect').map((r) => r.label)
  return (
    <aside className="pane">
      <div className="pane-pad">
        {/* 顶部搜索：输入实时高亮，Enter 定位首个匹配 */}
        <div className="search-wrap" style={{ marginBottom: 12 }}>
          <Search className="ic" aria-hidden />
          <input
            className="input with-ic"
            value={searchValue}
            placeholder="搜索实体 / 关系…（Enter 定位）"
            aria-label="搜索实体 / 关系，按 Enter 定位"
            onChange={(e) => onSearchChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                onSearchEnter()
              }
            }}
          />
        </div>

        {searchValue.trim() ? (
          <div style={{ marginBottom: 12 }} aria-live="polite">
            <div className="label" style={{ marginBottom: 5 }}>
              搜索结果 {searchLoading ? '…' : <span className="num muted">{searchResults.length}</span>}
            </div>
            {searchResults.length === 0 && !searchLoading ? (
              <p className="muted" style={{ fontSize: 12.5, margin: 0 }}>
                未找到匹配实体
              </p>
            ) : (
              searchResults.slice(0, 8).map((r) => (
                <div className="rel" key={r.id} onClick={() => onPickResult(r)}>
                  <span className="truncate">{r.name}</span>
                  <span className="spacer flex1" />
                  <span className="badge neutral">{r.type}</span>
                </div>
              ))
            )}
          </div>
        ) : null}

        <div className="row" style={{ marginBottom: 6 }}>
          <Filter className="ic ic-sm" aria-hidden />
          <span className="label" style={{ margin: 0 }}>
            筛选
          </span>
        </div>

        <div className="label" style={{ marginTop: 8 }}>
          实体类型
        </div>
        {typeRows.length === 0 ? <p className="muted" style={{ fontSize: 12.5 }}>暂无类型（可在 Schema 管理中维护词表）</p> : null}
        {typeRows.map((row) => (
          <label className="filter-row" key={row.label}>
            <input
              type="checkbox"
              className="checkbox"
              checked={row.checked}
              onChange={(e) => onToggleType(row.label, e.target.checked)}
            />
            <span>{row.label}</span>
            <span className="spacer flex1" />
            <span className="num muted">{row.count.toLocaleString('zh-CN')}</span>
          </label>
        ))}

        <div className="field" style={{ marginTop: 14 }}>
          <label className="label" htmlFor="g-rel">
            关系类型
          </label>
          <select className="select" id="g-rel" value={relationFilter} onChange={(e) => onRelationFilter(e.target.value)}>
            <option value="">全部关系</option>
            {relationTypes.map((rt) => (
              <option key={rt} value={rt}>
                {rt}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label className="label" htmlFor="g-deg-min">
            度数范围
          </label>
          <div className="row" style={{ gap: 6 }}>
            <input
              className="input num"
              id="g-deg-min"
              type="number"
              min={0}
              value={degMin}
              aria-label="最小度数"
              onChange={(e) => onDegMin(e.target.value)}
            />
            <span className="muted">–</span>
            <input
              className="input num"
              type="number"
              min={1}
              value={degMax}
              aria-label="最大度数"
              onChange={(e) => onDegMax(e.target.value)}
            />
          </div>
          <span className="help">过滤孤立点与超枢纽节点</span>
        </div>

        {/* 图例 */}
        <div className="card" style={{ marginTop: 14 }}>
          <div className="card-b" style={{ padding: 12 }}>
            <div className="label" style={{ marginBottom: 7 }}>
              图例
            </div>
            <div>
              {typeRows
                .filter((r) => r.checked)
                .map((r) => (
                  <div className="lg-row" key={r.label}>
                    <span
                      className={'legend-dot' + (r.shape === 'rect' ? ' sq' : '')}
                      style={{ background: r.color }}
                    />
                    {r.label}
                    <span className="spacer flex1" />
                    <span className="num muted">{r.shape === 'rect' ? '方形' : '圆形'}</span>
                  </div>
                ))}
              {typeRows.every((r) => !r.checked) ? (
                <div className="muted" style={{ fontSize: 12 }}>
                  所有实体类型均已停用
                </div>
              ) : null}
            </div>
            <hr className="divider" style={{ margin: '8px 0' }} />
            <p className="muted" style={{ fontSize: 11, lineHeight: 1.7, margin: 0 }}>
              类型同时以形状区分（{squareTypes.length ? `方形：${squareTypes.join('、')}，其余圆形` : '当前均为圆形'}），不只依赖颜色。
              <br />
              高亮边 = 选中实体的关联 · 灰色 = 已筛除
            </p>
          </div>
        </div>
      </div>
    </aside>
  )
}
