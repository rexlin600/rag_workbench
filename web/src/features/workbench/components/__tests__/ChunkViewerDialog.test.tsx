/**
 * ChunkViewerDialog 单测：引用详情只展示原文片段本身——
 * 不提供「打开来源」跳转（/pipeline/documents/:id 已退役，且 Citation 不含库 ID 无法深链）。
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChunkViewerDialog } from '../ChunkViewerDialog'
import type { Citation } from '@/api/generated/model'

const citation: Citation = {
  doc_id: 'c712947d7e12bc28185247103e08f1ec',
  document_name: '凡人修仙传.txt',
  chunk_id: '470199457377031953',
  stage: 'vector',
  score: 0.17,
  snippet: '“在七绝堂内，就没有不用真气就能克敌制胜的武学吗？”',
}

function setup(citationProp: Citation) {
  const onClose = vi.fn()
  render(<ChunkViewerDialog citation={{ citation: citationProp, order: 25 }} onClose={onClose} />)
  return onClose
}

describe('ChunkViewerDialog', () => {
  it('展示来源名、相关度与原文引述，不再提供「打开来源」死链跳转', () => {
    setup(citation)

    expect(screen.getByText('凡人修仙传.txt')).toBeInTheDocument()
    expect(screen.getByText(/在七绝堂内/)).toBeInTheDocument()
    expect(screen.queryByText('打开来源')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: /打开来源/ }),
    ).not.toBeInTheDocument()
    // 全弹窗无任何指向已退役路由的链接
    for (const a of document.querySelectorAll('a')) {
      expect(a.getAttribute('href')).not.toContain('/pipeline/documents/')
    }
  })

  it('点击关闭回调 onClose', () => {
    const onClose = setup(citation)
    fireEvent.click(screen.getByRole('button', { name: '关闭' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('无正文片段时展示兜底文案而非引导跳转来源', () => {
    setup({ ...citation, snippet: undefined, preview: undefined })

    expect(screen.getByText('该引用未携带正文片段，仅保留引用指针。')).toBeInTheDocument()
    expect(screen.queryByText(/打开来源/)).not.toBeInTheDocument()
  })
})
