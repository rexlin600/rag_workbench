import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({ gfm: true, breaks: true })

/**
 * 逐题详情正文 markdown → 安全 HTML：
 * - marked 渲染 + DOMPurify 消毒（XSS 防线），与 workbench renderAnswerHtml 同基线；
 * - 不做 [doc:N] 引用角标替换（评测场景无引用面板，避免渲染出无行为的按钮）。
 */
export function renderCaseHtml(markdown: string | null | undefined): string {
  const raw = marked.parse(markdown ?? '', { async: false }) as string
  return DOMPurify.sanitize(raw, { USE_PROFILES: { html: true } })
}
