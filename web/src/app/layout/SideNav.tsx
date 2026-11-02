import { NavLink } from 'react-router'
import { Network, PanelLeftClose } from 'lucide-react'
import { NAV_GROUPS } from '@/app/layout/nav'

const NAV = NAV_GROUPS

interface SideNavProps {
  collapsed?: boolean
  onCollapsedChange?: () => void
}

export function SideNav({ collapsed = false, onCollapsedChange }: SideNavProps) {
  return (
    <aside className="shell-side" aria-label="主导航侧边栏">
      <div className="shell-logo">
        {collapsed ? (
          <button
            type="button"
            className="mark shell-expand-mark"
            onClick={onCollapsedChange}
            aria-label="展开侧边栏"
            title="展开侧边栏"
          >
            <Network className="ic" aria-hidden />
          </button>
        ) : (
          <span className="mark">
            <Network className="ic" aria-hidden />
          </span>
        )}
        <div className="shell-brand-wrap">
          <b className="shell-brand">GraphRAG</b>
          <span className="shell-brand-env">NEBULA · v4</span>
        </div>
        {!collapsed && (
          <button
            type="button"
            className="shell-collapse-btn"
            onClick={onCollapsedChange}
            aria-label="收起侧边栏"
            aria-expanded="true"
            title="收起侧边栏"
          >
            <PanelLeftClose className="ic ic-sm" aria-hidden />
          </button>
        )}
      </div>
      <nav className="shell-nav" aria-label="主导航">
        {NAV.map((section) => (
          <div key={section.group}>
            <div className="grp">{section.group}</div>
            {section.items.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) => (isActive ? 'active' : undefined)}
                title={collapsed ? label : undefined}
              >
                <Icon className="ic" aria-hidden />
                <span className="shell-nav-label">{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
    </aside>
  )
}