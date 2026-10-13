/**
 * 模型管理域 · 分页器（原型 .pager：每页 20 · 页码窗口 · 共 N 条）。
 */
import { useState } from 'react'

export function ModelMgmtPager({
  total,
  page,
  size = 20,
  onPageChange,
}: {
  total: number
  page: number
  size?: number
  onPageChange: (page: number) => void
}) {
  const [expanded, setExpanded] = useState(false)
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
  return (
    <div className="pager">
      <button
        type="button"
        className="info"
        title={expanded ? '固定每页 20 条' : '分页大小固定 20 条'}
        onClick={() => setExpanded((v) => !v)}
      >
        {expanded ? '每页 20（点击收起）' : '每页 20 ▾'} · 共 {total.toLocaleString('zh-CN')} 条
      </button>
      {pages.map((p, i) =>
        p === 'gap' ? (
          <span key={`gap-${i}`} className="gap">
            …
          </span>
        ) : (
          <button
            key={p}
            type="button"
            className={p === page ? 'on' : ''}
            title={`第 ${p} 页 / 共 ${pageCount} 页`}
            onClick={() => p !== page && onPageChange(p)}
          >
            {p}
          </button>
        ),
      )}
    </div>
  )
}
