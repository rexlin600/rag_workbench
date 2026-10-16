/**
 * 厂商标识图标 · 三级回退（原型注释：内置 SVG > 自链 > 首字母）：
 * 1. 后端 icon 字段（CatalogProvider.icon_url；未传时按 provider 推导
 *    /models/providers/{id}/icon，未知厂商由后端回退 generic.svg）→ <img>，
 *    加载失败自动降级；
 * 2. 品牌首字母 avatar + brand_color（--bd-* 未定义时回退主色）；
 * 3. 未知厂商 → 中性 avatar。
 * 尺寸/底衬全部内联：组件在 .mm 作用域之外（工作台/系统/评估）也要正确显小号；
 * 浅色圆角底片保证 currentColor 单色图标（openai/zhipu 等）在暗色主题下可见。
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown } from 'lucide-react'
import { providerBrand, providerIconUrl } from '../lib/catalog'

/** 三档尺寸按场景选用：md 独立头像（凭据列表）· sm 触发器/表格行（32px 控件旁）· xs 下拉选项行/紧凑指标行。 */
const SIZE = {
  md: { width: 26, height: 26, fontSize: 12, padding: 3 },
  sm: { width: 20, height: 20, fontSize: 10, padding: 3 },
  xs: { width: 16, height: 16, fontSize: 9, padding: 2 },
} as const

export function ModelMgmtProviderIcon({
  provider,
  displayName,
  iconUrl,
  size = 'md',
}: {
  provider: string | null | undefined
  displayName?: string | null
  /** 覆盖图标地址（默认按 provider 推导后端 icon 接口） */
  iconUrl?: string | null
  size?: 'md' | 'sm' | 'xs'
}) {
  const [imgFailed, setImgFailed] = useState(false)
  const brand = providerBrand(provider)
  const letter = (displayName || brand.label || '?').trim().charAt(0).toUpperCase()
  const { padding, ...dim } = SIZE[size]

  if (!imgFailed) {
    const url = iconUrl ?? (provider ? providerIconUrl(provider) : null)
    if (url) {
      return (
        <img
          src={url}
          alt={brand.label}
          className="avatar sq"
          style={{
            ...dim,
            background: 'color-mix(in oklab, #ffffff 86%, var(--foreground))',
            objectFit: 'contain',
            padding,
          }}
          onError={() => setImgFailed(true)}
        />
      )
    }
  }
  return (
    <span
      className="avatar sq"
      style={{
        ...dim,
        // 用 av 别名键取色（dashscope→--bd-qwen 等），未定义时回退主色
        background: `var(--bd-${brand.av.replace('av-', '')}, var(--primary))`,
      }}
    >
      {letter}
    </span>
  )
}

/* ============ ProviderIconSelect · 带厂商图标的下拉(统一 Combobox 形态) ============ */

export interface ProviderSelectOption {
  value: string
  label: string
  /** 图标取哪个厂商（缺省 = value；显式 null 表示该行不显示图标） */
  iconProvider?: string | null
  /** 覆盖图标地址（默认按 iconProvider 走后端 icon 接口） */
  iconUrl?: string | null
  /** 非厂商实体（如场景）的受控图标；优先于厂商标识图。 */
  icon?: ReactNode
  /** 行内不附注标识原文（内部键/能力键等对用户无意义的 value） */
  noValueHint?: boolean
}

/**
 * 全站「厂商 / 模型 / 实体」下拉的统一形态（参考样式：白卡片弹层 + 扁平选项行 +
 * 选中 ✓）。历史实现为 radix Select——原生 <select> 无法在 option 内渲染图标，且
 * radix 弹层与 ProviderCombobox 两套形态并存，现收敛为一套；保留导出名与既有
 * props 以维持全部调用方（模型配置 / 评测 / 系统角色 / 工作台预设等）。
 */
export function ProviderIconSelect({
  options,
  value,
  onValueChange,
  placeholder = '请选择…',
  disabled,
  invalid,
  ariaLabel,
  id,
  searchable = true,
  searchPlaceholder,
  emptyHint,
}: {
  options: ProviderSelectOption[]
  value: string
  onValueChange: (value: string) => void
  placeholder?: string
  disabled?: boolean
  /** 校验失败态（红色边框，配 .err-msg 使用） */
  invalid?: boolean
  ariaLabel?: string
  id?: string
  /** 模糊搜索框：默认常驻（统一形态），与 ProviderCombobox 同义 */
  searchable?: boolean | 'auto'
  searchPlaceholder?: string
  emptyHint?: string
}) {
  return (
    <ProviderCombobox
      options={options}
      value={value}
      onValueChange={onValueChange}
      placeholder={placeholder}
      disabled={disabled}
      searchable={searchable}
      searchPlaceholder={searchPlaceholder}
      emptyHint={emptyHint}
      invalid={invalid}
      ariaLabel={ariaLabel}
      id={id}
    />
  )
}

/* ============ ProviderCombobox · 可搜索厂商下拉（浏览 + 搜索一体） ============ */

/**
 * 全站「厂商 / 模型 / 实体」下拉的统一引擎（参考样式：白卡片弹层 + 扁平选项行 +
 * 选中 ✓，触发器为描边按钮 + caret）。弹层内模糊搜索框常驻（默认可搜，全站形态
 * 一致不随选项数量变化）；↑↓ + Enter 键盘导航（搜索框或触发器上均可），
 * Escape / 点击外部关闭。
 * 弹层 fixed 定位（按触发器矩形计算）。挂载点分派：触发器在 Dialog/Sheet 内时挂进
 * 该弹层节点——留在 Radix FocusScope / DismissableLayer / 滚动锁域内，搜索框可输入、
 * 列表可滚动、点击不会被误判为外部交互；弹窗外则挂 body（配合弹层根的 pointer-events
 * 恢复与 focusin/pointerdown 截停）。宿主弹窗不得携带常驻 transform（transform 祖先
 * 会成为 fixed 后代的包含块，致视口定位整体偏移），ModelMgmtDialog 居中已改 margin 方案。
 * 选项行带厂商标识图标；value 与 label 不同且非纯数字（内部 id 不给用户看）时
 * 附注标识原文；厂商选择默认隐藏内部 provider slug。
 */
export function ProviderCombobox({
  options,
  value,
  onValueChange,
  placeholder = '请选择…',
  ariaLabel,
  id,
  invalid,
  disabled,
  searchable = true,
  searchPlaceholder = '搜索名称或标识…',
  emptyHint,
  topContent,
  footerContent,
  showValueHint = !/(厂商|提供方|供应商)/.test(ariaLabel ?? ''),
}: {
  options: ProviderSelectOption[]
  value: string
  onValueChange: (value: string) => void
  placeholder?: string
  ariaLabel?: string
  id?: string
  invalid?: boolean
  disabled?: boolean
  /** 弹层内模糊搜索框:默认常驻(统一形态);特殊场景可传 false 关闭 */
  searchable?: boolean | 'auto'
  searchPlaceholder?: string
  /** 无匹配时的空态文案（默认「没有匹配「query」的选项」） */
  emptyHint?: string
  /** 弹层顶部附加内容（如场景筛选 chips），点击不关闭弹层 */
  topContent?: React.ReactNode
  /** 弹层底部附加内容（如「手动输入」入口） */
  footerContent?: React.ReactNode
  /** 是否展示内部标识副标题；厂商选择默认隐藏 provider slug。 */
  showValueHint?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [hi, setHi] = useState(0)
  const [rect, setRect] = useState<{ left: number; top: number; width: number } | null>(null)
  /** 弹层挂载点:触发器在 Dialog/Sheet 内时挂进该弹层节点(留在 Radix FocusScope/
   * DismissableLayer 域内——搜索框不会被抢焦点、点击不会被当外部交互误关),否则挂 body */
  const [portalEl, setPortalEl] = useState<HTMLElement | null>(null)
  const trigRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const popRef = useRef<HTMLDivElement>(null)
  const hiRef = useRef<HTMLButtonElement>(null)

  /** 模糊搜索框默认常驻:全站统一下拉的固定形态(对齐大模型页面的厂商/模型下拉),
   * 不随选项数量增减——避免「同样的控件有的能搜有的不能」;显隐在打开瞬间锁定 */
  const [searchVisible, setSearchVisible] = useState(false)
  useEffect(() => {
    if (open) setSearchVisible(searchable === true || (searchable === 'auto' && options.length > 10))
    // 刻意只在打开瞬间取值(闭包捕获当时的选项规模)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter((o) => `${o.label} ${o.value}`.toLowerCase().includes(q))
  }, [options, query])

  useEffect(() => {
    setHi(0)
  }, [query])

  // 列表收缩(场景过滤/搜索)时高亮索引随之钳回范围
  useEffect(() => {
    setHi((h) => Math.min(h, Math.max(0, filtered.length - 1)))
  }, [filtered.length])

  // 键盘高亮行始终可见(列表 max-height 内部滚动)
  useEffect(() => {
    hiRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [hi, open])

  useEffect(() => {
    if (!open) return
    const position = () => {
      const r = trigRef.current?.getBoundingClientRect()
      if (!r) return
      // 挂载点在打开时确定;Dialog/Sheet 打开动画(短暂 transform)结束后 fixed 定位精确
      const host = trigRef.current?.closest<HTMLElement>('[role="dialog"]') ?? document.body
      setPortalEl((prev) => (prev === host ? prev : host))
      // 视口坐标;弹层 fixed,transform-free 祖先链下按视口解释(挂弹窗内同理)
      setRect((prev) =>
        prev && prev.left === r.left && prev.top === r.bottom + 4 && prev.width === r.width
          ? prev
          : { left: r.left, top: r.bottom + 4, width: r.width },
      )
    }
    position()
    setQuery('')
    setHi(0)
    requestAnimationFrame(() => inputRef.current?.focus())
    const onDocMouseDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement
      if (trigRef.current?.contains(target)) return
      if (target?.closest?.('.pcombo-pop')) return
      setOpen(false)
    }
    const onDocKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDocMouseDown)
    document.addEventListener('keydown', onDocKey)
    window.addEventListener('resize', position)
    // 弹层跟随触发器：页面 / 抽屉体内滚动时重算（capture 捕获所有滚动容器）
    document.addEventListener('scroll', position, { capture: true, passive: true })
    return () => {
      document.removeEventListener('mousedown', onDocMouseDown)
      document.removeEventListener('keydown', onDocKey)
      window.removeEventListener('resize', position)
      document.removeEventListener('scroll', position, { capture: true })
    }
  }, [open])

  // 弹层渲染后按实际高度做视口钳制：下方放不下翻到触发器上方，仍不够则贴顶
  // （列表自带 max-height 滚动，极端矮窗口只溢出不丢内容）
  useLayoutEffect(() => {
    const pop = popRef.current
    if (!open || !pop) return
    const overflow = pop.getBoundingClientRect().bottom - (window.innerHeight - 8)
    if (overflow <= 0) return
    setRect((prev) => (prev ? { ...prev, top: Math.max(prev.top - overflow, 8) } : prev))
  }, [open, rect])

  const selected = options.find((o) => o.value === value) ?? null
  const choose = (v: string) => {
    onValueChange(v)
    setOpen(false)
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      // 弹层开着时仅关弹层:阻断冒泡,避免 Dialog/Sheet 的 document 级 Escape 监听把整个弹窗一起关掉
      if (open) e.stopPropagation()
      setOpen(false)
      return
    }
    const target = e.target as HTMLElement
    const onTrigger = target === trigRef.current
    // 触发器上直接开弹层(无搜索框的小下拉没有输入框可聚焦,键盘全靠触发器)
    if (!open && onTrigger && (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Enter')) {
      e.preventDefault()
      setOpen(true)
      return
    }
    // 键盘导航作用于搜索输入框与触发器;弹层内其他控件(如场景下拉)用原生行为
    if (target.tagName !== 'INPUT' && !onTrigger) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHi((h) => Math.min(h + 1, filtered.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHi((h) => Math.max(h - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (filtered[hi]) choose(filtered[hi].value)
    }
  }

  return (
    <div onKeyDown={onKeyDown}>
      <button
        ref={trigRef}
        type="button"
        id={id}
        aria-label={ariaLabel}
        aria-expanded={open}
        aria-haspopup="listbox"
        disabled={disabled}
        data-invalid={invalid || undefined}
        className="iselect-trig pcombo-trig"
        onClick={() => setOpen((o) => !o)}
      >
        {selected ? (
          <span className="row" style={{ minWidth: 0, gap: 8 }}>
            {selected.icon ?? (selected.iconProvider !== null && (
              <ModelMgmtProviderIcon
                provider={selected.iconProvider ?? selected.value}
                iconUrl={selected.iconUrl}
                size="sm"
              />
            ))}
            <span className="truncate">{selected.label}</span>
          </span>
        ) : (
          <span className="truncate" style={{ color: 'var(--muted-fg)' }}>
            {placeholder}
          </span>
        )}
        <ChevronDown
          className="ic ic-sm"
          style={{ flexShrink: 0, transition: 'transform .12s', transform: open ? 'rotate(180deg)' : undefined }}
        />
      </button>
      {open && rect && portalEl
        ? createPortal(
          <div
            ref={popRef}
            className="pcombo-pop"
            role="listbox"
            aria-label={ariaLabel}
            style={{ position: 'fixed', left: rect.left, top: rect.top, width: rect.width, pointerEvents: 'auto' }}
            /* 与 Radix 模态弹窗(Dialog/Sheet)共存的三道闸,缺一即出现
             * 「点不动 / 输不了 / 一点弹层整个弹窗被关」:
             * 1. 模态滚动锁会给 body 设 pointer-events:none,portal 子树继承后被整体点穿,
             *    必须在弹层根上显式恢复 auto;
             * 2. 弹窗 FocusScope 在 document 上监听 focusin,焦点落到弹层外会被抢回弹窗,
             *    捕获段截停后搜索框才能保持焦点、键盘才能输入;
             * 3. 弹窗 DismissableLayer 把弹层内 pointerdown 当「外部点击」,
             *    捕获段截停后点选项/滚动才不会误关整个弹窗(关弹层由本组件自己负责)。 */
            onPointerDownCapture={(e) => e.stopPropagation()}
            onFocusCapture={(e) => e.stopPropagation()}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.stopPropagation()
                setOpen(false)
              }
            }}
          >
            {topContent}
            {searchVisible ? (
              <input
                ref={inputRef}
                className="input"
                aria-label={ariaLabel ? `${ariaLabel}搜索` : '下拉搜索'}
                placeholder={searchPlaceholder}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            ) : null}
            <div className="pcombo-list">
              {filtered.map((o, i) => (
                <button
                  key={o.value}
                  ref={i === hi ? hiRef : undefined}
                  type="button"
                  role="option"
                  aria-selected={o.value === value}
                  className={`pcombo-item${i === hi ? ' act' : ''}${o.value === value ? ' sel' : ''}`}
                  onMouseEnter={() => setHi(i)}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => choose(o.value)}
                >
                  {o.icon ?? (o.iconProvider !== null && (
                    <ModelMgmtProviderIcon
                      provider={o.iconProvider ?? o.value}
                      iconUrl={o.iconUrl}
                      size="xs"
                    />
                  ))}
                  <span className="truncate">{o.label}</span>
                  {/* 附注标识原文辅助区分同名实体；厂商选择、纯数字内部 id、label 已含
                      标识原文、筛选哨兵值（all）及显式 noValueHint 均不展示。 */}
                  {showValueHint
                    && o.value !== o.label
                    && !o.noValueHint
                    && o.value !== 'all'
                    && !/^\d+$/.test(o.value)
                    && !o.label.toLowerCase().includes(o.value.toLowerCase()) ? (
                    <span className="cell-sub mono" style={{ fontSize: 11 }}>
                      {o.value}
                    </span>
                  ) : null}
                  {o.value === value ? (
                    <Check className="ic ic-sm" style={{ marginLeft: 'auto', flexShrink: 0 }} />
                  ) : (
                    <span style={{ marginLeft: 'auto' }} />
                  )}
                </button>
              ))}
              {filtered.length === 0 ? (
                <div className="pcombo-empty">{emptyHint ?? `没有匹配「${query.trim()}」的选项`}</div>
              ) : null}
            </div>
            {footerContent}
          </div>,
          portalEl,
        )
        : null}
    </div>
  )
}
