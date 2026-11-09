/**
 * CitationPanel 单测：图谱关联缩略仅在本场回答含图谱证据时展示——
 * 纯向量/混合检索（知识库未启用图谱）不渲染图谱入口；
 * 口径与后端 D6 对齐（stage=graph 或 chunk_id=null 即图证据）。
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { CitationPanel } from '../CitationPanel'
import type { Citation } from '@/api/generated/model'

const vectorCitation: Citation = {
  doc_id: 'c712947d7e12bc28185247103e08f1ec',
  document_name: '凡人修仙传.txt',
  chunk_id: '470199457377032081',
  stage: 'vector',
  score: 0.37,
  snippet: '其实韩立的医术比起墨大夫来还差了许多。',
  preview: '其实韩立的医术比起墨大夫来还差了许多。',
}

const graphCitation: Citation = {
  doc_id: 'graph:entity:han-li',
  document_name: '韩立（实体）',
  chunk_id: null,
  stage: 'graph',
  score: null,
  snippet: '韩立是《凡人修仙传》的主角。',
}

function setup(citations: Citation[]) {
  return render(<CitationPanel citations={citations} activeNo={null} onSelect={vi.fn()} />)
}

describe('CitationPanel', () => {
  it('纯向量引用不展示图谱关联入口（知识库未启用图谱时无意义）', () => {
    setup([vectorCitation])

    expect(screen.getByText('引用')).toBeInTheDocument()
    expect(screen.getByText('向量检索')).toBeInTheDocument()
    expect(screen.queryByText('图谱关联')).not.toBeInTheDocument()
    expect(screen.queryByText('打开探索 →')).not.toBeInTheDocument()
  })

  it('含 stage=graph 的图证据引用时展示图谱关联缩略与探索入口', () => {
    setup([vectorCitation, graphCitation])

    expect(screen.getByText('图谱关联')).toBeInTheDocument()
    expect(screen.getByText('打开探索 →')).toBeInTheDocument()
    expect(screen.getByText('图谱扩展')).toBeInTheDocument()
  })

  it('chunk_id=null 的引用按图证据口径处理，同样展示图谱关联', () => {
    setup([{ ...vectorCitation, stage: 'vector', chunk_id: null }])

    expect(screen.getByText('图谱关联')).toBeInTheDocument()
  })

  it('点击引用项回调选中序号', () => {
    const onSelect = vi.fn()
    render(<CitationPanel citations={[vectorCitation]} activeNo={null} onSelect={onSelect} />)

    fireEvent.click(screen.getByText(/其实韩立的医术/).closest('.cite-item')!)
    expect(onSelect).toHaveBeenCalledWith(1)
  })
})
