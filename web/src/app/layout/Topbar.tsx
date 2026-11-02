import { Moon, Search, Sun } from 'lucide-react'
import { useLocation } from 'react-router'
import { resolveCrumbs } from '@/app/layout/nav'
import { useTheme } from '@/app/layout/ThemeProvider'

/** 全局顶栏：面包屑（由 nav.ts 派生）+ ⌘K 搜索入口 + 主题切换。 */
export function Topbar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { pathname } = useLocation()
  const { theme, toggle } = useTheme()
  const crumbs = resolveCrumbs(pathname)
  return (
    <header className="topbar">
      <div className="crumb">
        <span>{crumbs.group}</span>
        <span className="sep">/</span>
        <b>{crumbs.label}</b>
      </div>
      <div className="top-spacer" />
      <button type="button" className="ksearch" onClick={onOpenPalette} aria-label="打开命令面板">
        <Search className="ic ic-sm" aria-hidden />
        <span className="lbl">搜索或跳转…</span>
        <span className="kbd">⌘K</span>
      </button>
      <button
        type="button"
        className="icon-btn"
        onClick={toggle}
        title="切换 Light / Dark（⌘⇧L）"
        aria-label="切换主题"
      >
        {theme === 'dark' ? <Sun className="ic ic-sm" aria-hidden /> : <Moon className="ic ic-sm" aria-hidden />}
      </button>
    </header>
  )
}
