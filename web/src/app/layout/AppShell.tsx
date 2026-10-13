import { Outlet, useLocation } from 'react-router'
import { SideNav } from '@/app/layout/SideNav'

/** 应用壳：侧栏（250px）+ 内容区。原型 index.html 的 .shell 直译。 */
export function AppShell() {
  const { pathname } = useLocation()
  return (
    <div className="shell">
      <SideNav />
      <div className="frame-wrap">
        <Outlet key={pathname.startsWith('/workbench/chat') ? 'chat' : pathname} />
      </div>
    </div>
  )
}
