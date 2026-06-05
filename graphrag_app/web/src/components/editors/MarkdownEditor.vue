<template>
  <div class="markdown-editor-wrapper">
    <MdEditor
      :model-value="modelValue"
      @update:model-value="handleUpdate"
      :language="language"
      :theme="theme"
      :preview="preview"
      :toolbars="toolbars"
      :placeholder="placeholder"
      :class="editorClass"
      :sanitize="sanitizeHtml"
    />
  </div>
</template>

<script setup lang="ts">
import { MdEditor, type ToolbarNames } from 'md-editor-v3'
import 'md-editor-v3/lib/style.css'
import { computed } from 'vue'
import DOMPurify from 'dompurify'

// html:true is enabled globally in main.ts (needed for RAG citation spans).
// Guard the editor's preview panel with the same DOMPurify policy so that
// raw HTML typed into a prompt template cannot execute when previewed.
const sanitizeHtml = (html: string): string =>
  DOMPurify.sanitize(html, {
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'link', 'meta'],
    FORBID_ATTR: ['style'],
  })

interface Props {
  modelValue: string
  language?: 'zh-CN' | 'en-US'
  theme?: 'light' | 'dark'
  preview?: boolean
  placeholder?: string
  height?: string
}

interface Emits {
  (e: 'update:modelValue', value: string): void
}

const props = withDefaults(defineProps<Props>(), {
  language: 'zh-CN',
  theme: 'light',
  preview: false,  // 默认关闭预览
  placeholder: '请输入 Markdown 内容...',
  height: '400px'
})

const emit = defineEmits<Emits>()

// 简化的工具栏，只保留常用功能
const toolbars: ToolbarNames[] = [
  'bold',
  'underline',
  'italic',
  'strikeThrough',
  '-',
  'title',
  'sub',
  'sup',
  'quote',
  'unorderedList',
  'orderedList',
  'task',
  '-',
  'codeRow',
  'code',
  'link',
  'image',
  'table',
  '-',
  'revoke',
  'next',
  'save',
  '=',
  'pageFullscreen',
  'fullscreen',
  'preview',
  'htmlPreview',
  'catalog'
]

const handleUpdate = (value: string) => {
  emit('update:modelValue', value)
}

const editorClass = computed(() => {
  return `md-editor-custom-height`
})
</script>

<style>
/* 强制使用浅色主题 */
.markdown-editor-wrapper {
  /* 编辑器背景色 - 白色 */
  --md-bk-color: #ffffff;
  --md-bk-color-out: #ffffff;
  /* 菜单背景色 - 浅灰 */
  --md-bk-color-menu: #f9fafb;
  --md-bk-color-hover: #f3f4f6;
  --md-bk-color-active: #e5e7eb;
  /* 边框颜色 */
  --md-border-color: #e5e7eb;
  --md-border-color-active: #3b82f6;
  /* 文字颜色 - 深色 */
  --md-text-color: #1f2937;
  --md-text-color-active: #111827;
  /* 主色调 */
  --md-primary-color: #3b82f6;
  --md-hover-bg: #f3f4f6;
  /* 代码块背景 */
  --md-code-bg: #f3f4f6;
  /* 引用块颜色 */
  --md-quote-color: #6b7280;
  /* 链接颜色 */
  --md-link-color: #3b82f6;
  --md-link-hover-color: #2563eb;
}

/* 覆盖默认高度 */
.markdown-editor-wrapper .md-editor {
  height: v-bind(height);
}

/* 自定义样式 */
.md-editor-custom-height .md-editor {
  height: 100%;
}

/* 编辑器整体样式 */
.markdown-editor-wrapper .md-editor {
  background-color: #ffffff;
  color: #1f2937;
  border-radius: 0.5rem;
  border: 1px solid #e5e7eb;
}

/* 编辑区域 */
.md-editor .md-editor-content {
  background-color: #ffffff;
}

/* 文本输入区域 */
.md-editor .md-editor-textarea {
  background-color: #ffffff !important;
  color: #1f2937 !important;
  caret-color: #3b82f6;
  font-size: 14px;  /* 编辑区字体大小 */
}

/* 预览区域 */
.md-editor .md-editor-preview {
  background-color: #ffffff !important;
  color: #1f2937 !important;
}

/* 预览区域内容 - 调整字体大小 */
.md-editor-preview {
  color: #1f2937;
  background-color: #ffffff;
  font-size: 14px;  /* 预览区基础字体大小 */
  line-height: 1.6;  /* 行高 */
}

/* 预览区标题 - 调整字体大小 */
.md-editor-preview h1 {
  color: #111827;
  font-weight: 600;
  font-size: 1.75rem;  /* 28px */
  margin-top: 1.5rem;
  margin-bottom: 1rem;
  line-height: 1.3;
}

.md-editor-preview h2 {
  color: #111827;
  font-weight: 600;
  font-size: 1.5rem;  /* 24px */
  margin-top: 1.25rem;
  margin-bottom: 0.75rem;
  line-height: 1.4;
}

.md-editor-preview h3 {
  color: #111827;
  font-weight: 600;
  font-size: 1.25rem;  /* 20px */
  margin-top: 1rem;
  margin-bottom: 0.5rem;
  line-height: 1.4;
}

.md-editor-preview h4 {
  color: #111827;
  font-weight: 600;
  font-size: 1.125rem;  /* 18px */
  margin-top: 0.75rem;
  margin-bottom: 0.5rem;
}

.md-editor-preview h5 {
  color: #111827;
  font-weight: 600;
  font-size: 1rem;  /* 16px */
  margin-top: 0.5rem;
  margin-bottom: 0.5rem;
}

.md-editor-preview h6 {
  color: #6b7280;
  font-weight: 600;
  font-size: 0.875rem;  /* 14px */
  margin-top: 0.5rem;
  margin-bottom: 0.5rem;
}

/* 预览区段落 */
.md-editor-preview p {
  color: #374151;
  margin-bottom: 0.75rem;
  font-size: 0.875rem;  /* 14px */
}

/* 预览区列表 */
.md-editor-preview ul {
  list-style-type: disc;
  color: #374151;
  margin-bottom: 0.75rem;
  padding-left: 1.5rem;
  font-size: 0.875rem;
}

.md-editor-preview ol {
  list-style-type: decimal;
  color: #374151;
  margin-bottom: 0.75rem;
  padding-left: 1.5rem;
  font-size: 0.875rem;
}

.md-editor-preview li {
  margin-bottom: 0.25rem;
}

/* 行内代码 */
.md-editor-preview code {
  background-color: #f3f4f6;
  color: #dc2626;
  padding: 0.125rem 0.375rem;
  border-radius: 0.25rem;
  font-size: 0.813em;  /* 相对稍小 */
}

/* 代码块 */
.md-editor-preview pre {
  background-color: #1f2937 !important;
  color: #f9fafb !important;
  padding: 1rem;
  border-radius: 0.5rem;
  overflow-x: auto;
  margin-bottom: 1rem;
  font-size: 0.875rem;  /* 14px */
  line-height: 1.5;
}

.md-editor-preview pre code {
  background-color: transparent;
  color: #f9fafb;
  padding: 0;
  font-size: 1em;
}

/* 引用块 */
.md-editor-preview blockquote {
  border-left: 4px solid #3b82f6;
  background-color: #eff6ff;
  color: #1e40af;
  padding: 0.75rem 1rem;
  margin: 1rem 0;
  font-size: 0.875rem;  /* 14px */
}

/* 表格 */
.md-editor-preview table {
  border-collapse: collapse;
  width: 100%;
  margin: 1rem 0;
  font-size: 0.875rem;  /* 14px */
}

.md-editor-preview table th,
.md-editor-preview table td {
  border: 1px solid #e5e7eb;
  padding: 0.5rem 0.75rem;
}

.md-editor-preview table th {
  background-color: #f9fafb;
  font-weight: 600;
}

.md-editor-preview table tr:hover {
  background-color: #f9fafb;
}

/* 链接 */
.md-editor-preview a {
  color: #3b82f6;
  text-decoration: none;
  font-size: 0.875rem;  /* 14px */
}

.md-editor-preview a:hover {
  color: #2563eb;
  text-decoration: underline;
}

/* 隐藏底部状态栏 */
.md-editor .md-editor-footer {
  display: none;
}

/* 工具栏 */
.md-editor .md-editor-toolbar {
  background-color: #f9fafb;
  border-bottom: 1px solid #e5e7eb;
}

/* 工具栏按钮 */
.md-editor-toolbar-item {
  color: #4b5563;
}

.md-editor-toolbar-item:hover {
  color: #3b82f6;
  background-color: #f3f4f6;
}

/* 滚动条样式 */
.md-editor ::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

.md-editor ::-webkit-scrollbar-track {
  background: #f9fafb;
}

.md-editor ::-webkit-scrollbar-thumb {
  background: #d1d5db;
  border-radius: 4px;
}

.md-editor ::-webkit-scrollbar-thumb:hover {
  background: #9ca3af;
}
</style>
