import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { Search } from 'lucide-react'
import { NAV_GROUPS, NAV_PAGES } from '@/app/layout/nav'
import { useTheme } from '@/app/layout/ThemeProvider'
import { useWorkerFeatures } from '@/app/layout/useWorkerFeatures'

interface PaletteItem {
  key: string
  group: string
  label: string
  hint: string
  go?: string
  act?: () => void
}

/** ⌘K 命令面板：跨页面跳转 + 全局动作。↑↓ 选择 · ⏎ 执行 · ESC 关闭。
 *  页面清单来自 nav.ts（与 SideNav 同源，随 worker 存活状态过滤）；动作区当前含主题切换。 */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate()
  const { toggle } = useTheme()
  const { features } = useWorkerFeatures()
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const items = useMemo<PaletteItem[]>(() => {
    const pages: PaletteItem[] = NAV_PAGES.filter((p) => {
      // 与 SideNav 同一过滤口径：依赖未运行 worker 的分组不入清单
      const group = NAV_GROUPS.find((g) => g.group === p.group)
      return !group?.feature || features[group.feature]
    }).map((p) => ({
      key: `page:${p.to}`,
      group: '页面',
      label: p.label,
      hint: p.group,
      go: p.to,
    }))
    const actions: PaletteItem[] = [
      { key: 'act:theme', group: '操作', label: '切换 Light / Dark 主题', hint: '⌘⇧L', act: toggle },
    ]
    const all = [...pages, ...actions]
    const q = query.trim().toLowerCase()
    if (!q) return all
    return all.filter((item) => `${item.label}${item.group}${item.hint}`.toLowerCase().includes(q))
  }, [query, toggle, features])

  useEffect(() => {
    if (open) {
      setQuery('')
      setSelected(0)
      // 等挂载后聚焦，避免被外层 transition 吞掉焦点
      requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [open])

  useEffect(() => {
    setSelected(0)
  }, [query])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onOpenChange(false)
        return
      }
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSelected((s) => Math.min(s + 1, items.length - 1))
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSelected((s) => Math.max(s - 1, 0))
      }
      if (e.key === 'Enter') {
        e.preventDefault()
        const item = items[selected]
        if (!item) return
        onOpenChange(false)
        if (item.go) navigate(item.go)
        item.act?.()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, items, selected, navigate, onOpenChange])

  if (!open) return null

  let lastGroup = ''
  return (
    <div
      className="palette-mask open"
      onClick={(e) => {
        if (e.target === e.currentTarget) onOpenChange(false)
      }}
    >
      <div className="palette" role="dialog" aria-label="命令面板" aria-modal="true">
        <div className="palette-in">
          <Search className="ic" aria-hidden />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索页面或执行操作…"
            aria-label="搜索页面或执行操作"
          />
          <span className="kbd">ESC</span>
        </div>
        <div className="palette-list" role="listbox" aria-label="命令结果">
          {items.length === 0 ? <div className="palette-empty">没有匹配结果</div> : null}
          {items.map((item, i) => {
            const header = item.group !== lastGroup ? item.group : null
            lastGroup = item.group
            return (
              <div key={item.key}>
                {header ? <div className="palette-grp">{header}</div> : null}
                <button
                  type="button"
                  role="option"
                  aria-selected={i === selected}
                  className={`palette-item${i === selected ? ' sel' : ''}`}
                  onMouseEnter={() => setSelected(i)}
                  onClick={() => {
                    onOpenChange(false)
                    if (item.go) navigate(item.go)
                    item.act?.()
                  }}
                >
                  <b>{item.label}</b>
                  <span className="palette-hint">{item.hint}</span>
                </button>
              </div>
            )
          })}
        </div>
        <div className="palette-foot">
          <span><span className="kbd">↑↓</span> 选择</span>
          <span><span className="kbd">⏎</span> 跳转</span>
          <span className="flex1" />
          <span><span className="kbd">⌘K</span> 随时唤起</span>
        </div>
      </div>
    </div>
  )
}
