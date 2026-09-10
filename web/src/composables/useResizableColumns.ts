const MIN_COL_WIDTH = 48
const HANDLE_HIT_PX = 10
const SKIP_CLOSEST = '.md-editor, .md-preview, .mp-wrapper, .markdown-body'

const boundTables = new WeakSet<HTMLTableElement>()

function headerCells(table: HTMLTableElement): HTMLTableCellElement[] {
  return Array.from(table.tHead?.querySelectorAll('th') ?? [])
}

function shouldBind(table: HTMLTableElement): boolean {
  if (table.closest(SKIP_CLOSEST)) return false
  return headerCells(table).length >= 2
}

function snapshotColumnWidths(table: HTMLTableElement, ths: HTMLTableCellElement[]): number[] {
  const widths = ths.map((th) => th.getBoundingClientRect().width)
  ths.forEach((th, i) => {
    const w = `${widths[i]}px`
    th.style.width = w
    th.style.minWidth = w
    th.style.maxWidth = 'none'
  })
  const total = widths.reduce((sum, w) => sum + w, 0)
  table.style.tableLayout = 'fixed'
  table.style.width = `${total}px`
  table.style.minWidth = `${total}px`
  return widths
}

function startResize(startX: number, table: HTMLTableElement, ths: HTMLTableCellElement[], index: number) {
  const widths = snapshotColumnWidths(table, ths)
  const startWidth = widths[index]
  const startTableWidth = widths.reduce((sum, w) => sum + w, 0)
  const th = ths[index]

  table.classList.add('is-col-resizing')
  th.classList.add('is-col-resize-target')
  document.documentElement.classList.add('col-resizing')

  const onMove = (e: MouseEvent) => {
    const next = Math.max(MIN_COL_WIDTH, startWidth + (e.clientX - startX))
    const px = `${next}px`
    th.style.width = px
    th.style.minWidth = px
    const total = startTableWidth + (next - startWidth)
    table.style.width = `${total}px`
    table.style.minWidth = `${total}px`
  }

  const onUp = () => {
    table.classList.remove('is-col-resizing')
    th.classList.remove('is-col-resize-target')
    document.documentElement.classList.remove('col-resizing')
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }

  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

function onTableMouseDown(e: MouseEvent) {
  if (e.button !== 0) return
  const table = e.currentTarget as HTMLTableElement
  const th = (e.target as HTMLElement | null)?.closest('th')
  if (!th || !table.tHead?.contains(th)) return

  const ths = headerCells(table)
  const index = ths.indexOf(th)
  if (index < 0) return
  if (th.getBoundingClientRect().right - e.clientX > HANDLE_HIT_PX) return

  e.preventDefault()
  e.stopPropagation()
  startResize(e.clientX, table, ths, index)
}

function bindTable(table: HTMLTableElement) {
  if (boundTables.has(table) || !shouldBind(table)) return
  boundTables.add(table)
  table.classList.add('col-resizable')
  table.addEventListener('mousedown', onTableMouseDown)
}

function scan(node: Node) {
  if (node.nodeType !== 1) return
  const el = node as Element
  if (el.tagName === 'TABLE') bindTable(el as HTMLTableElement)
  el.querySelectorAll?.('table').forEach((t) => bindTable(t as HTMLTableElement))
  const nested = el.closest?.('table')
  if (nested) bindTable(nested as HTMLTableElement)
}

export function watchResizableTables(root: ParentNode): () => void {
  scan(root instanceof Element ? root : document.documentElement)
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      mutation.addedNodes.forEach(scan)
    }
  })
  observer.observe(root, { childList: true, subtree: true })
  return () => observer.disconnect()
}
