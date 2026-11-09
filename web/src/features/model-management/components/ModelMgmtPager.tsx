// R2-D: 已迁移 shadcn 标准件
/**
 * 模型管理域 · 分页器（原型 .pager：每页 N · 页码窗口 · 共 N 条）。
 * 决策 #10：内部换用 shadcn Pagination 标准件；外观对齐 tokens.css .pager 契约
 * （页码配色由 globals.css 的 .pager a[data-slot='pagination-link'] 规则统一兜底，
 * 避免 tokens.css 未分层 a{color:primary} 压过工具类导致当前页数字不可见）。
 */
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { PAGE_SIZE_OPTIONS } from '@/lib/pagination'
import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
  PaginationLink,
} from '@/components/ui/pagination'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

export function ModelMgmtPager({
  total,
  page,
  size = 20,
  onPageChange,
  onSizeChange,
  sizeOptions = PAGE_SIZE_OPTIONS,
}: {
  total: number
  page: number
  size?: number
  onPageChange: (page: number) => void
  /** 传入则展示每页条数选择（缺省为固定 size、不渲染选择器）。 */
  onSizeChange?: (size: number) => void
  sizeOptions?: readonly number[]
}) {
  const pageCount = Math.max(1, Math.ceil(total / size))
  const pages: Array<number | 'gap'> = []
  if (pageCount <= 7) {
    for (let i = 1; i <= pageCount; i++) pages.push(i)
  } else {
    const lo = Math.max(2, page - 1)
    const hi = Math.min(pageCount - 1, page + 1)
    pages.push(1)
    if (lo > 2) pages.push('gap')
    for (let i = lo; i <= hi; i++) pages.push(i)
    if (hi < pageCount - 1) pages.push('gap')
    pages.push(pageCount)
  }
  const go = (p: number) => (e: { preventDefault: () => void }) => {
    e.preventDefault()
    if (p !== page) onPageChange(p)
  }
  const nav = (p: number) => ({
    href: '#',
    'aria-disabled': p < 1 || p > pageCount ? true : undefined,
    title: p < 1 || p > pageCount ? undefined : `第 ${p} 页 / 共 ${pageCount} 页`,
    onClick: go(Math.min(Math.max(p, 1), pageCount)),
    style: p < 1 || p > pageCount ? { opacity: 0.45, pointerEvents: 'none' as const } : undefined,
  })
  return (
    <Pagination className="pager justify-end mx-0 mt-3.5 mb-0.5 w-auto flex-wrap" aria-label="分页">
      <span
        className="info mr-2.5 flex items-center gap-1 text-xs text-muted-foreground"
        title={onSizeChange ? undefined : `分页大小固定 ${size} 条`}
      >
        每页
        {onSizeChange ? (
          <Select value={String(size)} onValueChange={(v) => onSizeChange(Number(v))}>
            <SelectTrigger className="h-[26px] w-[62px] px-1.5 text-xs" aria-label="每页行数">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sizeOptions.map((s) => (
                <SelectItem key={s} value={String(s)}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <span className="num">{size}</span>
        )}
        · 共 {total.toLocaleString('zh-CN')} 条
      </span>
      <PaginationContent>
        {/* 上一页 / 下一页：越界时禁用（aria-disabled 由 globals.css 置灰） */}
        <PaginationItem>
          <PaginationLink {...nav(page - 1)} aria-label="上一页">
            <ChevronLeft className="size-4" />
          </PaginationLink>
        </PaginationItem>
        {pages.map((p, i) =>
          p === 'gap' ? (
            <PaginationItem key={`gap-${i}`}>
              <PaginationEllipsis className="gap size-7 text-muted-foreground" />
            </PaginationItem>
          ) : (
            <PaginationItem key={p}>
              <PaginationLink
                href="#"
                isActive={p === page}
                title={`第 ${p} 页 / 共 ${pageCount} 页`}
                onClick={go(p)}
              >
                {p}
              </PaginationLink>
            </PaginationItem>
          ),
        )}
        <PaginationItem>
          <PaginationLink {...nav(page + 1)} aria-label="下一页">
            <ChevronRight className="size-4" />
          </PaginationLink>
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}
