import { marked } from 'marked'
import DOMPurify from 'dompurify'
import type { Citation, ChatMessage } from '@/api/generated/model'

marked.setOptions({ gfm: true, breaks: true })

/**
 * 助手 markdown → 安全 HTML：
 * - marked 渲染 + DOMPurify 消毒（XSS 防线）
 * - 引用角标 [doc:N] → 可点击 .cite-ref 按钮（点击事件由 ChatStream 事件委托处理）
 */
export function renderAnswerHtml(markdown: string): string {
  const raw = marked.parse(markdown ?? '', { async: false }) as string
  const clean = DOMPurify.sanitize(raw, { USE_PROFILES: { html: true } })
  return clean.replace(/\[doc:(\d{1,3})\]/g, (_match, digits: string) =>
    `<button class="cite-ref" type="button" data-cite="${digits}" aria-label="查看引用 ${digits}">${digits}</button>`,
  )
}

/** 引用展示序号：优先服务端 index，缺省按列表顺序 1..n。 */
export function citeNo(citation: Citation, order: number): number {
  return citation.index ?? order + 1
}

/** 按角标号在引用列表中定位（index 优先，回退顺序位）。 */
export function findCitation(citations: Citation[], no: number): { citation: Citation; order: number } | null {
  const byIndex = citations.findIndex((c) => (c.index ?? NaN) === no)
  if (byIndex !== -1) return { citation: citations[byIndex], order: byIndex }
  const byOrder = citations[no - 1]
  return byOrder ? { citation: byOrder, order: no - 1 } : null
}

/** 导出会话 Markdown（页头「导出」与会话菜单共用）。 */
export function buildSessionMarkdown(title: string, messages: ChatMessage[]): string {
  const out: string[] = [`# ${title}`, '', `> 由 GraphRAG Workbench 导出 · ${new Date().toLocaleString('zh-CN', { hour12: false })}`, '']
  for (const m of messages) {
    out.push(`## ${m.role === 'user' ? '我' : 'AI 助手'}`, '')
    if (m.content?.trim()) out.push(m.content.trim(), '')
    if (m.reasoning?.trim()) out.push('> 思考过程：' + m.reasoning.trim().slice(0, 400), '')
  }
  return out.join('\n')
}

/** 触发浏览器下载文本文件。 */
export function downloadTextFile(filename: string, text: string, mime = 'text/markdown;charset=utf-8') {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
