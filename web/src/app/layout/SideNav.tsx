import { NavLink } from 'react-router'
import {
  MessageSquareText, Boxes, KeyRound, ScanText, Folder, Network,
  List, History, Gauge, Activity, Zap, Bot, Moon, Sun, Database, Blocks,
  PanelLeftClose,
} from 'lucide-react'
import { useTheme } from '@/app/layout/ThemeProvider'

/** 六域导航（与后端六域一一对应；每域 ≤5 项不折叠）。原型 index.html 直译。 */
const NAV: { group: string; items: { to: string; label: string; icon: typeof Boxes; badge?: string; end?: boolean }[] }[] = [
  {
    group: '工作台 · 问答',
    items: [{ to: '/workbench/chat', label: '知识问答', icon: MessageSquareText, badge: '核心' }],
  },
  {
    group: '模型管理',
    items: [
      { to: '/models/credentials', label: '凭据库', icon: KeyRound },
      { to: '/models/configs/llm', label: '模型配置', icon: Boxes },
      { to: '/models/prompts', label: '提示词模板', icon: ScanText },
    ],
  },
  {
    group: '数据与扩展',
    items: [
      { to: '/data/storages/vector', label: '数据存储', icon: Database },
      { to: '/data/engines/parsing', label: '扩展引擎', icon: Blocks },
    ],
  },
  {
    group: '知识加工',
    items: [
      { to: '/pipeline/libraries', label: '知识库', icon: Folder },
      { to: '/graph/explore', label: '图谱探索', icon: Network },
    ],
  },
  {
    group: '评测分析',
    items: [
      { to: '/eval/datasets', label: '数据集', icon: List },
      { to: '/eval/runs', label: '评测任务', icon: History },
      { to: '/eval/analysis', label: '分析看板', icon: Gauge },
    ],
  },
  {
    group: '系统配置',
    items: [
      { to: '/system', label: '服务拓扑', icon: Activity, end: true },
      { to: '/system/agent-presets', label: 'Agent 预设', icon: Zap },
      { to: '/system/task-models', label: '任务模型', icon: Bot },
    ],
  },
]

interface SideNavProps {
  collapsed?: boolean
  onCollapsedChange?: () => void
}

export function SideNav({ collapsed = false, onCollapsedChange }: SideNavProps) {
  const { theme, toggle } = useTheme()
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
        <b className="shell-brand">GraphRAG</b>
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
            {section.items.map(({ to, label, icon: Icon, badge, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => (isActive ? 'active' : undefined)}
                title={collapsed ? label : undefined}
              >
                <Icon className="ic" aria-hidden />
                <span className="shell-nav-label">{label}</span>
                {badge && <span className="bdg">{badge}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="shell-footer">
        <button
          type="button"
          className="shell-theme-btn"
          onClick={toggle}
          title="切换 Light / Dark（⌘⇧L）"
          aria-label="切换主题"
        >
          {theme === 'dark' ? <Sun className="ic ic-sm" aria-hidden /> : <Moon className="ic ic-sm" aria-hidden />}
        </button>
      </div>
    </aside>
  )
}
