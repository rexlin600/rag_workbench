import {
  Bot,
  Boxes,
  Building2,
  Database,
  FileText,
  Folder,
  Gauge,
  History,
  KeyRound,
  List,
  MessageSquareText,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import type { WorkerFeatureKey } from '@/app/layout/useWorkerFeatures'

/** 全局导航的唯一事实源：SideNav 渲染分组、Topbar 派生面包屑、⌘K 命令面板消费扁平清单。 */
export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

export interface NavGroup {
  group: string
  items: NavItem[]
  /** 依赖的后台 worker：对应进程未运行时，整组导航与路由一并隐藏（见 useWorkerFeatures）。 */
  feature?: WorkerFeatureKey
}

export const NAV_GROUPS: NavGroup[] = [
  {
    group: '工作台',
    items: [
      { to: '/workbench/chat', label: '知识问答', icon: MessageSquareText },
      { to: '/pipeline/libraries', label: '知识库', icon: Folder },
    ],
  },
  {
    group: '评测分析',
    feature: 'eval_worker',
    items: [
      { to: '/eval/datasets', label: '数据集', icon: List },
      { to: '/eval/runs', label: '评测任务', icon: History },
      { to: '/eval/analysis', label: '分析看板', icon: Gauge },
    ],
  },
  {
    group: '配置中心',
    items: [
      { to: '/credentials', label: '凭据库', icon: KeyRound },
      { to: '/prompts', label: '提示词管理', icon: FileText },
      { to: '/models', label: '模型管理', icon: Boxes },
      { to: '/data', label: '数据与扩展', icon: Database },
    ],
  },
  {
    group: '系统配置',
    items: [
      { to: '/system/qa-presets', label: '问答预设', icon: Zap },
      { to: '/system/task-models', label: '任务模型', icon: Bot },
      { to: '/system/providers', label: '厂商管理', icon: Building2 },
    ],
  },
]

/** 扁平页面清单（⌘K 面板用）。 */
export const NAV_PAGES: (NavItem & { group: string })[] = NAV_GROUPS.flatMap((g) =>
  g.items.map((item) => ({ ...item, group: g.group })),
)

/**
 * 面包屑解析：按 NAV_PAGES 最长前缀匹配当前路径。
 * 深链（如 /pipeline/kb/3）落在最近父级上，顶栏显示「分组 / 页面名」。
 */
export function resolveCrumbs(pathname: string): { group: string; label: string } {
  let best: { to: string; label: string; group: string } | null = null
  for (const p of NAV_PAGES) {
    if (pathname === p.to || pathname.startsWith(p.to + '/') || pathname.startsWith(p.to + '?')) {
      if (!best || p.to.length > best.to.length) best = p
    }
  }
  return { group: best?.group ?? '工作台', label: best?.label ?? '工作台' }
}
