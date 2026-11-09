/**
 * 表单 v2 共享件（全站 新增/编辑/详情 统一设计语言，设计稿 form-system-v2）：
 * - 前景输入件（.input 重边框）与单位内嵌（UnitWrap）、背景注释（.help 弱灰 / .note 语义色）的原语在 tokens.css
 * - FormCard：分节卡 = 主次载体（卡头 = 图标 + 标题 + 状态药丸 meta，可折叠；详情面板用 collapsible={false}）
 * - FormToc + useScrollSpy：长表单锚点目录，卡片区滚动联动高亮
 * - FormFooter：底部条（errors 校验 chips + chips 附加信息 + 右侧动作按钮）
 * - Pill / Kv：状态药丸与只读键值网格
 */
import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { Check, ChevronDown, CircleAlert, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'

export type PillTone = 'good' | 'bad' | 'on' | 'muted'
const PILL_ICON: Record<PillTone, LucideIcon | null> = { good: Check, bad: CircleAlert, on: null, muted: null }

/** 状态药丸：good=绿✓ / bad=红⚠ / on=主色 / muted=中性 */
export function Pill({ tone = 'muted', children, className }: { tone?: PillTone; children: ReactNode; className?: string }) {
  const Icon = PILL_ICON[tone]
  return (
    <span className={cn('fpill', tone !== 'muted' && tone, className)}>
      {Icon ? <Icon aria-hidden /> : null}
      {children}
    </span>
  )
}

/** 分节卡：可折叠（默认展开）；详情面板传 collapsible={false}。受控用法传 open + onToggle。 */
export function FormCard({
  icon: Icon,
  title,
  meta,
  open: openProp,
  defaultOpen = true,
  collapsible = true,
  id,
  className,
  onToggle,
  children,
}: {
  icon?: LucideIcon
  title: ReactNode
  meta?: ReactNode
  open?: boolean
  defaultOpen?: boolean
  collapsible?: boolean
  id?: string
  className?: string
  onToggle?: (open: boolean) => void
  children: ReactNode
}) {
  const [inner, setInner] = useState(defaultOpen)
  const open = openProp ?? inner
  const toggle = () => {
    if (!collapsible) return
    const next = !open
    if (openProp === undefined) setInner(next)
    onToggle?.(next)
  }
  return (
    <section id={id} className={cn('fcard', open && 'open', className)}>
      <button
        type="button"
        className="fcard-h"
        aria-expanded={collapsible ? open : undefined}
        disabled={!collapsible}
        onClick={toggle}
      >
        {Icon ? (
          <span className="fcard-ic">
            <Icon aria-hidden />
          </span>
        ) : null}
        <span className="fcard-t">{title}</span>
        <span className="fcard-meta">
          {meta}
          {collapsible ? <ChevronDown className="fcard-chev" aria-hidden /> : null}
        </span>
      </button>
      {open ? <div className="fcard-b">{children}</div> : null}
    </section>
  )
}

export interface TocItem {
  id: string
  label: string
  /** true = 该节存在待完善项（红点） */
  alert?: boolean
}

/** 长表单锚点目录：与 .f-cards 滚动联动（activeId 由 useScrollSpy 或受控传入） */
export function FormToc({
  items,
  activeId,
  onSelect,
  className,
  label = '分节目录',
}: {
  items: TocItem[]
  activeId?: string
  onSelect: (id: string) => void
  className?: string
  label?: string
}) {
  return (
    <nav className={cn('f-toc', className)} aria-label={label}>
      {items.map((it) => (
        <button
          key={it.id}
          type="button"
          className={cn('f-toc-b', it.id === activeId && 'cur')}
          aria-current={it.id === activeId ? 'true' : undefined}
          onClick={() => onSelect(it.id)}
        >
          {it.label}
          {it.alert ? <span className="f-toc-err" aria-hidden /> : null}
        </button>
      ))}
    </nav>
  )
}

/** 滚动联动：监听卡片区滚动，返回当前应高亮的分节 id 与程序化跳转方法。
 *  点击目录用 scrollTo(id)：立即高亮目标节，平滑滚动期间抑制联动，滚动停止后再校准，
 *  修复点击后高亮被中途落点/相邻节覆盖的问题。 */
export function useScrollSpy(ref: RefObject<HTMLElement | null>, ids: readonly string[], offset = 24) {
  const [active, setActive] = useState(ids[0] ?? '')
  const key = ids.join('|')
  const measureRef = useRef<() => void>(() => {})
  const lockRef = useRef<number | null>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const list = key ? key.split('|') : []
    const measure = () => {
      const top = el.getBoundingClientRect().top
      let best = list[0] ?? ''
      for (const id of list) {
        const node = document.getElementById(id)
        if (node && node.getBoundingClientRect().top - top <= offset) best = id
      }
      // 滚到底时末尾节可能永远无法越线（剩余高度不足以让它到顶）：直接高亮最后一节
      if (list.length && el.scrollTop + el.clientHeight >= el.scrollHeight - 1) best = list[list.length - 1]
      setActive(best)
    }
    measureRef.current = measure
    const onScroll = () => {
      // scrollTo 平滑滚动中：只刷新静默计时器，停稳后校准一次
      if (lockRef.current != null) {
        window.clearTimeout(lockRef.current)
        lockRef.current = window.setTimeout(() => { lockRef.current = null; measure() }, 120)
        return
      }
      measure()
    }
    onScroll()
    el.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      el.removeEventListener('scroll', onScroll)
      if (lockRef.current != null) window.clearTimeout(lockRef.current)
    }
  }, [ref, key, offset])
  const scrollTo = useCallback((id: string) => {
    if (!ids.includes(id)) return
    setActive(id)
    const el = ref.current
    if (!el) return
    if (lockRef.current != null) window.clearTimeout(lockRef.current)
    // 兜底：目标已在视口内无滚动事件时也要释放锁并校准
    lockRef.current = window.setTimeout(() => { lockRef.current = null; measureRef.current() }, 400)
    document.getElementById(id)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [ref, ids])
  return { active, scrollTo }
}

/** 抽屉底部条：左侧校验错误 chips（errors 实时驱动）+ 附加 chips + 右侧动作按钮 */
export function FormFooter({
  alerts,
  chips,
  children,
  className,
}: {
  alerts?: readonly string[]
  chips?: ReactNode
  children: ReactNode
  className?: string
}) {
  const count = alerts?.length ?? 0
  return (
    <div className={cn('drawer-f', className)}>
      {count > 0 ? (
        <span className="fpill bad">
          <CircleAlert aria-hidden />
          {count > 1 ? `${count} 项待完善` : alerts![0]}
        </span>
      ) : null}
      {chips}
      <span className="spacer" />
      {children}
    </div>
  )
}

/** 只读详情键值网格（详情面板统一用 .f-kv，替代散落的 field+disabled input） */
export function Kv({ rows, className }: { rows: Array<[ReactNode, ReactNode]>; className?: string }) {
  return (
    <div className={cn('f-kv', className)}>
      {rows.map(([k, v], i) => (
        <Fragment key={i}>
          <span className="k">{k}</span>
          <span className="v">{v}</span>
        </Fragment>
      ))}
    </div>
  )
}

/** 数字/数值输入的单位内嵌（0–2 / tokens / ≥20 …） */
export function UnitWrap({ unit, children }: { unit: string; children: ReactNode }) {
  return (
    <span className="f-unit-w">
      {children}
      <span className="f-unit" aria-hidden>
        {unit}
      </span>
    </span>
  )
}
