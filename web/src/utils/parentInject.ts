export type ParentInjectMode = 'window' | 'full'

export function resolveParentInjectMode(
  ...sources: Array<{ inject_mode?: string; parent_inject_mode?: string } | null | undefined>
): ParentInjectMode {
  for (const source of sources) {
    const raw = source?.inject_mode || source?.parent_inject_mode
    if (raw === 'full' || raw === 'window') return raw
  }
  return 'window'
}

export function parentInjectLabel(mode?: string): string {
  return mode === 'full' ? '父块全文注入' : '窗口截取'
}

export function parentInjectDescription(mode?: string): string {
  return mode === 'full'
    ? '已注入父块全文，超长按上限从章首截断'
    : 'Sentence-Window：以命中子块为中心截取父块上下文窗口'
}

export function parentInjectBadgeTitle(mode?: string, childCount?: number): string {
  const extra = childCount && childCount > 1 ? `（${childCount} 个子块命中同一父块）` : ''
  return `${parentInjectDescription(mode)}${extra}`
}

export function parentInjectCountText(mode?: string, injected?: number): string {
  const count = injected ?? 0
  return mode === 'full' ? `父块全文注入 ${count} 块` : `窗口截取 ${count} 块`
}

export function parentInjectSummary(mode?: string): string {
  return mode === 'full' ? '父块全文注入' : 'Sentence-Window 窗口截取'
}
