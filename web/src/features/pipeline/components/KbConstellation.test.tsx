import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { KbConstellation } from './KbConstellation'

describe('KbConstellation', () => {
  it('渲染 6 星 6 边的确定性星座（同种子输出一致，渐变 id 随种子唯一）', () => {
    const { container } = render(<KbConstellation seed={42} />)
    const svg = container.querySelector('svg')
    expect(svg).not.toBeNull()
    expect(svg?.querySelectorAll('circle')).toHaveLength(6)
    expect(svg?.querySelectorAll('line')).toHaveLength(6)
    expect(svg?.querySelector('linearGradient')?.id).toBe('kbg-42')
  })

  it('不同种子产生不同渐变 id，避免同页多卡片 id 冲突', () => {
    const a = render(<KbConstellation seed={1} />)
    const b = render(<KbConstellation seed={2} />)
    expect(a.container.querySelector('linearGradient')?.id).toBe('kbg-1')
    expect(b.container.querySelector('linearGradient')?.id).toBe('kbg-2')
  })
})
