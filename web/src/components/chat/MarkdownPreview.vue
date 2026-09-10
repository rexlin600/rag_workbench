<template>
  <div class="mp-wrapper">
    <MdPreview
      :model-value="displayContent"
      :sanitize="sanitizeHtml"
      language="zh-CN"
      preview-theme="github"
      code-theme="github"
      :show-code-row-number="false"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { MdPreview } from 'md-editor-v3'
import 'md-editor-v3/lib/style.css'
import DOMPurify from 'dompurify'

// sanitize is a component-level prop on MdPreview; the global config({ sanitize }) is not
// honoured by md-editor-v3 v5+. Passing DOMPurify here ensures every rendered answer is
// XSS-cleaned even with html:true enabled in markdown-it.
const sanitizeHtml = (html: string): string =>
  DOMPurify.sanitize(html, {
    ALLOWED_TAGS: [
      'span', 'p', 'br', 'strong', 'em', 'ul', 'ol', 'li', 'a', 
      'code', 'pre', 'div', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
      'table', 'thead', 'tbody', 'tr', 'th', 'td', 'img'
    ],
    ALLOWED_ATTR: ['class', 'data-index', 'data-citation', 'href', 'target', 'rel', 'src', 'alt', 'title', 'role'],
  })

const props = defineProps<{
  content: string
  enableCitations?: boolean
}>()

// Use the content directly; RAG citations are now handled by a native markdown-it 
// plugin configured globally in main.ts. This prevents double-escaping and
// ensures citations are not rendered inside code blocks.
const displayContent = computed(() => {
  if (!props.content) return ''
  
  // If citations are explicitly disabled, we escape the markers to prevent 
  // the global markdown-it plugin from matching them.
  if (props.enableCitations === false) {
    return props.content.replace(
      /\[doc:(\d+)\]|(\bdoc:(\d+)\b)|【doc:(\d+)】|［doc:(\d+)］|\[mem\]|【mem】/gi,
      (match) => `\\${match}`
    )
  }
  
  return props.content
})
</script>

<style scoped>
/* Strip MdPreview's default container padding/background to fit chat bubbles */
:deep(.md-editor-preview-wrapper) {
  padding: 0 !important;
  background: transparent !important;
}

:deep(.md-editor-preview) {
  background: transparent !important;
  padding: 0 !important;
  font-size: var(--text-base);
  line-height: 1.65;
  color: var(--fg-default, #1f2937);
}

/* 恢复被 Tailwind 重置的列表样式 */
:deep(.md-editor-preview ul) {
  list-style-type: disc !important;
  padding-left: 1.5rem !important;
  margin-top: 0.5rem !important;
  margin-bottom: 0.5rem !important;
}

:deep(.md-editor-preview ol) {
  list-style-type: decimal !important;
  padding-left: 1.5rem !important;
  margin-top: 0.5rem !important;
  margin-bottom: 0.5rem !important;
}

:deep(.md-editor-preview li) {
  margin-bottom: 0.25rem !important;
  display: list-item !important;
}

/* 标题——收紧到与正文匹配的尺寸 */
:deep(.md-editor-preview h1) {
  font-size: var(--text-xl) !important;
  font-weight: 700 !important;
  line-height: 1.4 !important;
  margin-top: 1.25rem !important;
  margin-bottom: 0.6rem !important;
}

:deep(.md-editor-preview h2) {
  font-size: var(--text-lg) !important;
  font-weight: 700 !important;
  line-height: 1.4 !important;
  margin-top: 1.1rem !important;
  margin-bottom: 0.5rem !important;
}

:deep(.md-editor-preview h3) {
  font-size: var(--text-md) !important;
  font-weight: 700 !important;
  line-height: 1.4 !important;
  margin-top: 1rem !important;
  margin-bottom: 0.4rem !important;
}

:deep(.md-editor-preview h4) {
  font-size: var(--text-base) !important;
  font-weight: 600 !important;
  line-height: 1.4 !important;
  margin-top: 0.9rem !important;
  margin-bottom: 0.35rem !important;
}

:deep(.md-editor-preview p) {
  margin-top: 0.5rem !important;
  margin-bottom: 0.5rem !important;
}

/* First and last paragraph margins */
:deep(.md-editor-preview > p:first-child) { margin-top: 0; }
:deep(.md-editor-preview > p:last-child) { margin-bottom: 0; }
:deep(.md-editor-preview > *:last-child) { margin-bottom: 0; }

/* Citation chips — styled consistently with existing inline citations */
:deep(.citation-anchor) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #4f46e5;
  background: #eef2ff;
  padding: 0 4px;
  border-radius: 4px;
  font-size: var(--text-xs);
  font-weight: 700;
  margin: 0 2px;
  vertical-align: super;
  transition: background 0.15s;
  user-select: none;
  text-decoration: none;
  line-height: 1.4;
}
:deep(.citation-anchor:hover) { background: #e0e7ff; }
:deep(.citation-mem) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #4f46e5;
  background: #eef2ff;
  padding: 0 4px;
  border-radius: 4px;
  font-size: var(--text-xs);
  font-weight: 700;
  margin: 0 2px;
  vertical-align: super;
  user-select: none;
  line-height: 1.4;
  transition: background 0.15s;
}
:deep(.citation-mem:hover) { background: #e0e7ff; }
</style>
