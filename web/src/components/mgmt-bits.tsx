/**
 * MgmtBits — 配置管理页（模型管理 / 数据与扩展）共用的小部件：
 * 工具栏搜索框、行内操作链接、启停徽章与删除确认。
 * 样式沿用 tokens.css 契约类（.search-wrap/.input/.op-link/.badge）。
 */
import { Search } from 'lucide-react'

export function ToolbarSearch({
  value,
  onChange,
  placeholder,
  width = 220,
  ariaLabel,
}: {
  value: string
  onChange: (v: string) => void
  placeholder: string
  width?: number
  ariaLabel?: string
}) {
  return (
    <div className="search-wrap" style={{ width }}>
      <Search className="ic" />
      <input
        className="input with-ic"
        aria-label={ariaLabel || placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

export function OpLink({
  onClick,
  title,
  icon,
  label,
  danger,
  disabled,
}: {
  onClick: () => void
  title: string
  icon: React.ReactNode
  label: string
  danger?: boolean
  disabled?: boolean
}) {
  return (
    <button type="button" className={`op-link${danger ? ' danger' : ''}`} title={title} onClick={onClick} disabled={disabled}>
      {icon}
      <span>{label}</span>
    </button>
  )
}

/** 启用状态徽章（is_enabled/enable/enabled 口径统一）。 */
export function EnabledBadge({ on }: { on: boolean }) {
  return on ? (
    <span className="badge ok">
      <span className="dot" />
      启用中
    </span>
  ) : (
    <span className="badge neutral">已停用</span>
  )
}

export function confirmDelete(name: string): boolean {
  return window.confirm(`确认删除「${name}」？该操作不可恢复。`)
}
