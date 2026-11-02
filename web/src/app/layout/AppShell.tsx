import { Outlet, useLocation } from 'react-router'
import { useEffect, useState } from 'react'
import { SideNav } from '@/app/layout/SideNav'
import { CommandPalette } from '@/app/layout/CommandPalette'
import { Topbar } from '@/app/layout/Topbar'

/** 应用壳：侧栏（250px）+ 顶栏（面包屑 / ⌘K / 主题）+ 内容区 + ⌘K 命令面板。 */
export function AppShell() {
  const { pathname } = useLocation()
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)

  // ⌘K / Ctrl+K 唤起命令面板（输入框聚焦时同样生效，路由切换不关闭）
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((open) => !open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className={`shell${sidebarCollapsed ? ' shell-collapsed' : ''}`}>
      <SideNav collapsed={sidebarCollapsed} onCollapsedChange={() => setSidebarCollapsed((c) => !c)} />
      <div className="frame-wrap">
        <Topbar onOpenPalette={() => setPaletteOpen(true)} />
        <Outlet key={pathname.startsWith('/workbench/chat') ? 'chat' : pathname} />
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  )
}
