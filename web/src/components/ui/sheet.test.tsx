/**
 * Sheet 抽屉层级宽度契约单测（全局宽度收敛，见 CHANGELOG Unreleased）：
 * - 一级（页面直开）默认 45vw，二级（抽屉上再开）42vw，三级 39vw，四级起 36vw 封底；
 * - 层级由「当前挂载的侧滑抽屉数」决定：关闭任一层后其余抽屉自动重算层级与宽度；
 * - 调用方显式给过宽度类（wide/xwide 档的 w-…/max-w-…）时不注入默认宽度；
 * - 顶/底方向抽屉不参与层级宽度。
 */
import { render, screen } from '@testing-library/react'
import { Fragment } from 'react'
import { describe, expect, it } from 'vitest'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from './sheet'

function Drawer({
  open,
  label,
  className,
}: {
  open: boolean
  label: string
  className?: string
}) {
  return (
    <Sheet open={open}>
      <SheetContent aria-label={label} className={className}>
        <SheetHeader>
          <SheetTitle>{label}</SheetTitle>
        </SheetHeader>
      </SheetContent>
    </Sheet>
  )
}

/** 叠放 N 层抽屉（skip 用于单独关闭某一层，模拟「关闭中层」） */
function Stack({ count, skip = 0 }: { count: number; skip?: number }) {
  const labels = ['一级抽屉', '二级抽屉', '三级抽屉', '四级抽屉']
  return (
    <>
      {labels.slice(0, count).map((label, i) =>
        i + 1 === skip ? null : (
          <Fragment key={label}>
            <Drawer open label={label} />
          </Fragment>
        ),
      )}
    </>
  )
}

function drawerEl(label: string): HTMLElement {
  const el = screen.getByText(label).closest('[data-slot="sheet-content"]')
  expect(el).not.toBeNull()
  return el as HTMLElement
}

describe('Sheet 层级宽度契约', () => {
  // 层级注册表是模块级单例：RTL 自动清理会真实卸载组件（触发 ref 注销），
  // 用例间注册表自然清空，无需手动清场
  it('一级抽屉默认 45vw', () => {
    render(<Drawer open label="一级抽屉" />)
    const el = drawerEl('一级抽屉')
    expect(el.dataset.drawerDepth).toBe('0')
    expect(el.style.width).toBe('45vw')
    expect(el.style.maxWidth).toBe('45vw')
  })

  it('叠放二/三级时逐层收窄（42vw / 39vw），四级封底 36vw', () => {
    render(<Stack count={4} />)
    expect(drawerEl('一级抽屉').style.width).toBe('45vw')
    expect(drawerEl('二级抽屉').style.width).toBe('42vw')
    expect(drawerEl('三级抽屉').style.width).toBe('39vw')
    expect(drawerEl('四级抽屉').dataset.drawerDepth).toBe('3')
    expect(drawerEl('四级抽屉').style.width).toBe('36vw')
  })

  it('关闭中层后，其余抽屉层级自动回升', () => {
    const { rerender } = render(<Stack count={3} />)
    expect(drawerEl('三级抽屉').dataset.drawerDepth).toBe('2')
    // 卸载二级：三级从 39vw 回升到 42vw，一级保持 45vw
    rerender(<Stack count={3} skip={2} />)
    expect(drawerEl('一级抽屉').dataset.drawerDepth).toBe('0')
    expect(drawerEl('三级抽屉').dataset.drawerDepth).toBe('1')
    expect(drawerEl('三级抽屉').style.width).toBe('42vw')
  })

  it('显式宽度档（wide/xwide 的 w-*/max-w-*）不注入默认宽度', () => {
    render(
      <Drawer
        open
        label="宽档抽屉"
        className="w-[min(880px,94vw)] sm:max-w-[min(880px,94vw)]"
      />,
    )
    const el = drawerEl('宽档抽屉')
    expect(el.dataset.drawerDepth).toBe('0')
    expect(el.style.width).toBe('')
    expect(el.style.maxWidth).toBe('')
  })

  it('顶/底方向抽屉不参与层级宽度', () => {
    render(
      <Sheet open>
        <SheetContent side="bottom" aria-label="底部抽屉">
          <SheetHeader>
            <SheetTitle>底部抽屉</SheetTitle>
          </SheetHeader>
        </SheetContent>
      </Sheet>,
    )
    const el = drawerEl('底部抽屉')
    expect(el.dataset.drawerDepth).toBeUndefined()
    expect(el.style.width).toBe('')
  })
})
