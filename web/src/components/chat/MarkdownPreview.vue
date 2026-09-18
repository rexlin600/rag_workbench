<template>
  <div ref="rootEl" class="mp-wrapper" @click="handleCitationClick">
    <div class="md-editor-preview markdown-content" v-html="renderedHtml" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'

// A small renderer keeps every visible stream frame identical to the settled
// Markdown output. MdPreview reparses and reflows a large editor tree on each
// delta, which is perceptibly delayed for long reasoning text.
const sanitizeHtml = (html: string): string =>
  DOMPurify.sanitize(html, {
    ALLOWED_TAGS: [
      'span', 'button', 'p', 'br', 'strong', 'em', 'ul', 'ol', 'li', 'a',
      'code', 'pre', 'div', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
      'table', 'thead', 'tbody', 'tr', 'th', 'td', 'img'
    ],
    ALLOWED_ATTR: ['class', 'data-index', 'data-citation', 'href', 'target', 'rel', 'src', 'alt', 'title', 'role', 'type', 'aria-label'],
  })

const props = withDefaults(defineProps<{
  content: string
  enableCitations?: boolean
  streaming?: boolean
}>(), {
  // Vue casts an absent Boolean prop to false. Citations are enabled by default
  // for chat content, so make that contract explicit instead of accidentally
  // treating every unbound preview as plain text.
  enableCitations: true,
  streaming: false,
})
const emit = defineEmits<{ 'citation-click': [index: number] }>()
const rootEl = ref<HTMLElement | null>(null)
const renderedContent = ref('')
let animationFrame: number | undefined

const markdown = new MarkdownIt({ html: true, breaks: true, linkify: true })

// Replace citation markers before Markdown parses a frame. An inline ruler can
// run after markdown-it's built-in link rule, letting `[doc:1]` become ordinary
// text first; controlled button markup avoids that ordering dependency.
const citationPattern = /\[doc:(\d+)\]|\bdoc:(\d+)\b|【doc:(\d+)】|［doc:(\d+)］/gi
function citationButton(index: string) {
  const escapedIndex = index.replace(/[^0-9]/g, '')
  return `<button class="citation-anchor" data-index="${escapedIndex}" type="button" aria-label="查看原文证据 ${escapedIndex}" title="查看原文证据 ${escapedIndex}">[${escapedIndex}]</button>`
}
function prepareCitations(content: string) {
  return content.replace(citationPattern, (_match, bracketed, bare, fullWidth, altFullWidth) =>
    citationButton(bracketed || bare || fullWidth || altFullWidth),
  )
}

function syncRenderedContent() {
  if (!props.streaming) {
    if (animationFrame !== undefined) cancelAnimationFrame(animationFrame)
    animationFrame = undefined
    renderedContent.value = props.content
    return
  }
  if (animationFrame !== undefined) return
  animationFrame = requestAnimationFrame(() => {
    animationFrame = undefined
    renderedContent.value = props.content
  })
}

watch(() => [props.content, props.streaming], syncRenderedContent, { immediate: true })
onBeforeUnmount(() => { if (animationFrame !== undefined) cancelAnimationFrame(animationFrame) })

const renderedHtml = computed(() => {
  if (!renderedContent.value) return ''
  if (props.enableCitations === false) {
    return sanitizeHtml(markdown.render(renderedContent.value.replace(/\[doc:(\d+)\]|\bdoc:(\d+)\b|【doc:(\d+)】|［doc:(\d+)］/gi, match => `\\${match}`)))
  }
  // Source HTML stays untrusted: it is only enabled here so the controlled
  // citation buttons survive markdown-it, then DOMPurify applies the allowlist.
  return sanitizeHtml(markdown.render(prepareCitations(renderedContent.value)))
})

function handleCitationClick(event: MouseEvent) {
  const citation = (event.target as HTMLElement).closest<HTMLElement>('.citation-anchor')
  const index = Number(citation?.dataset.index || 0)
  if (!citation || index < 1) return
  event.preventDefault()
  emit('citation-click', index)
}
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
  border: 0;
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
