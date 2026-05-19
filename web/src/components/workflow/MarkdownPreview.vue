<template>
  <div class="mp-wrapper">
    <MdPreview
      :model-value="processedContent"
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
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'link', 'meta'],
    FORBID_ATTR: ['style'],
  })

const props = defineProps<{
  content: string
  enableCitations?: boolean
}>()

// Pre-process RAG citation markers into HTML spans before passing to MdPreview.
// MdPreview uses markdown-it with html:true (configured globally in main.ts),
// so these spans are preserved as-is through the render pipeline.
const processedContent = computed(() => {
  if (!props.content) return ''
  if (props.enableCitations === false) return props.content

  return props.content.replace(
    /\[doc:(\d+)\]|\bdoc:(\d+)\b|\[mem\]/gi,
    (match, p1, p2) => {
      if (/^\[mem\]$/i.test(match)) {
        return '<span class="citation-mem">[mem]</span>'
      }
      const index = p1 || p2
      return `<span class="citation-anchor" data-index="${index}">[${index}]</span>`
    }
  )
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
  font-size: var(--text-md, 0.875rem);
  line-height: 1.65;
  color: var(--fg-default, #1f2937);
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
  font-size: 9px;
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
  color: #4f46e5;
  background: #eef2ff;
  padding: 0 4px;
  border-radius: 4px;
  font-size: 9px;
  font-weight: 700;
  margin: 0 2px;
  vertical-align: super;
  user-select: none;
  line-height: 1.4;
}
</style>
