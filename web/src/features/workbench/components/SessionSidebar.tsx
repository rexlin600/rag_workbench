import { useEffect, useRef, useState } from 'react'
import { Loader2, MessageSquareText, MoreHorizontal, Pencil, Plus, Search, Star, Download, Trash2, X } from 'lucide-react'
import type { Session } from '@/api/generated/model'
import { formatSessionStamp, groupSessions } from '../lib/sessionGroup'

export interface SessionSidebarProps {
  sessions: Session[]
  activeId: number | null
  loading?: boolean
  /** 后台仍在生成回答的会话 ID：行内以转圈图标提示，切走后生成不中断 */
  streamingIds?: number[]
  search: string
  paneOpen: boolean
  onSearchChange: (value: string) => void
  onClosePane: () => void
  onSelect: (session: Session) => void
  onNew: () => void
  onRename: (session: Session, title: string) => void
  onTogglePin: (session: Session) => void
  onExport: (session: Session) => void
  onDelete: (session: Session) => void
}

/** 左栏：会话列表（分组 已置顶/今天/昨天/更早；行内重命名 / 置顶 / 导出 / 删除）。 */
export function SessionSidebar(props: SessionSidebarProps) {
  const { sessions, activeId, loading, search, paneOpen } = props
  const [menuFor, setMenuFor] = useState<number | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [draft, setDraft] = useState('')
  const editRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (editingId != null) editRef.current?.focus()
  }, [editingId])

  useEffect(() => {
    if (menuFor == null) return
    const close = () => setMenuFor(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuFor])

  const q = search.trim().toLowerCase()
  const filtered = q
    ? sessions.filter((s) => s.title.toLowerCase().includes(q) || String(s.id).includes(q))
    : sessions
  const groups = groupSessions(filtered)

  const commitRename = (session: Session) => {
    const name = draft.trim()
    setEditingId(null)
    if (name && name !== session.title) props.onRename(session, name)
  }

  return (
    <aside
      className={'pane pane-pad' + (paneOpen ? ' slide-open' : '')}
      id="qa-session-pane"
      aria-label="会话列表"
    >
      <button
        type="button"
        className="btn"
        style={{ width: '100%', justifyContent: 'flex-start', borderStyle: 'dashed', background: 'transparent' }}
        onClick={props.onNew}
      >
        <Plus className="ic-sm ic" />
        新会话
      </button>
      <div className="search-wrap" style={{ margin: '12px 0 4px' }}>
        <Search className="ic" />
        <input
          className="input with-ic"
          placeholder="搜索会话…"
          value={search}
          onChange={(e) => props.onSearchChange(e.target.value)}
        />
      </div>

      {!loading && groups.length > 0 && <div className="session-recents-title">最近会话</div>}

      {loading && (
        <div className="muted" style={{ padding: 16, fontSize: 12 }}>
          加载会话中…
        </div>
      )}
      {!loading && groups.length === 0 && (
        <div className="muted" style={{ padding: '16px 8px', fontSize: 12 }}>
          暂无会话
        </div>
      )}

      {groups.map((group) => (
        <div key={group.key}>
          <div
            className="mono"
            style={{
              padding: '16px 8px 5px',
              color: 'var(--muted-fg)',
              fontSize: 10,
              fontWeight: 700,
              letterSpacing: '.08em',
              textTransform: 'uppercase',
            }}
          >
            {group.label}
          </div>
          {group.items.map((s) => {
            const active = s.id === activeId
            const streaming = props.streamingIds?.includes(s.id) ?? false
            return (
              <div
                key={s.id}
                className={'sess' + (active ? ' active' : '')}
                aria-current={active ? 'page' : undefined}
                style={{ position: 'relative', minHeight: 34, fontSize: 11.5 }}
                onClick={(e) => {
                  if (e.target instanceof Element && e.target.closest('.dropdown, .btn, input')) return
                  props.onSelect(s)
                }}
              >
                {streaming ? (
                  <span title="回答生成中" style={{ display: 'inline-flex', alignItems: 'center' }}>
                    <Loader2 className="ic-sm ic ic-spin" />
                  </span>
                ) : (
                  <MessageSquareText className="ic-sm ic" />
                )}
                {editingId === s.id ? (
                  <input
                    ref={editRef}
                    className="input"
                    style={{ height: 24, fontSize: 11.5, padding: '0 6px', flex: 1, minWidth: 0 }}
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        commitRename(s)
                      }
                      if (e.key === 'Escape') setEditingId(null)
                    }}
                    onBlur={() => commitRename(s)}
                    maxLength={200}
                  />
                ) : (
                  <span className="t truncate" title={s.title}>
                    {s.pinned ? '★ ' : ''}
                    {s.title}
                  </span>
                )}
                <span className="tm num muted" style={{ fontSize: 10 }}>
                  {formatSessionStamp(s.updated_at)}
                </span>
                {/* open 类必带：旧 .menu 基类 display:none，仅 .dropdown.open 可显（缺失即菜单永久不可见） */}
                <div
                  className={'dropdown more' + (menuFor === s.id ? ' open' : '')}
                  style={{ display: editingId === s.id ? 'none' : undefined }}
                >
                  <button
                    type="button"
                    className="btn ghost icon sm"
                    aria-label={`会话操作 ${s.title}`}
                    onClick={(e) => {
                      e.stopPropagation()
                      setMenuFor(menuFor === s.id ? null : s.id)
                    }}
                  >
                    <MoreHorizontal className="ic-sm ic" />
                  </button>
                  {menuFor === s.id && (
                    <div className="menu" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        className="item"
                        onClick={() => {
                          setMenuFor(null)
                          setDraft(s.title)
                          setEditingId(s.id)
                        }}
                      >
                        <Pencil className="ic-sm ic" />
                        重命名
                      </button>
                      <button
                        type="button"
                        className="item"
                        onClick={() => {
                          setMenuFor(null)
                          props.onTogglePin(s)
                        }}
                      >
                        <Star className="ic-sm ic" />
                        {s.pinned ? '取消置顶' : '置顶'}
                      </button>
                      <button
                        type="button"
                        className="item"
                        onClick={() => {
                          setMenuFor(null)
                          props.onExport(s)
                        }}
                      >
                        <Download className="ic-sm ic" />
                        导出
                      </button>
                      <div className="sep" />
                      <button
                        type="button"
                        className="item danger"
                        onClick={() => {
                          setMenuFor(null)
                          props.onDelete(s)
                        }}
                      >
                        <Trash2 className="ic-sm ic" />
                        删除
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      ))}

      {paneOpen && (
        <button type="button" className="btn ghost sm" style={{ marginTop: 12 }} onClick={props.onClosePane}>
          <X className="ic-sm ic" />
          关闭列表
        </button>
      )}
    </aside>
  )
}
