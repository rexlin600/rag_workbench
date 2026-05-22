<template>
  <div class="json-editor-wrapper">
    <div class="flex items-center justify-between mb-2">
      <label v-if="label" class="block text-sm font-medium text-gray-700">
        {{ label }}
        <span v-if="required" class="text-red-500">*</span>
      </label>
      <div class="flex items-center gap-2">
        <button
          @click="formatJson"
          type="button"
          class="text-xs text-gray-600 hover:text-gray-900 px-2 py-1 rounded hover:bg-gray-100 transition-colors"
          title="格式化JSON"
        >
          格式化
        </button>
        <button
          @click="validateJson"
          type="button"
          class="text-xs text-gray-600 hover:text-gray-900 px-2 py-1 rounded hover:bg-gray-100 transition-colors"
          title="验证JSON"
        >
          验证
        </button>
      </div>
    </div>
    <div
      ref="editorContainer"
      class="json-editor-container border border-gray-300 rounded-lg overflow-hidden focus-within:ring-2 focus-within:ring-blue-500 focus-within:border-transparent"
      :class="{ 'border-red-500': hasError }"
    ></div>
    <div v-if="errorMessage" class="mt-1 text-xs text-red-600">
      {{ errorMessage }}
    </div>
    <p v-if="hint" class="text-xs text-gray-500 mt-1">
      {{ hint }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { autocompletion, closeBrackets, closeBracketsKeymap, completionKeymap } from '@codemirror/autocomplete'
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands'
import { json } from '@codemirror/lang-json'
import { bracketMatching, defaultHighlightStyle, foldGutter, foldKeymap, syntaxHighlighting } from '@codemirror/language'
import { lintKeymap } from '@codemirror/lint'
import { highlightSelectionMatches, searchKeymap } from '@codemirror/search'
import { EditorState } from '@codemirror/state'
import { EditorView, drawSelection, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, keymap, lineNumbers } from '@codemirror/view'
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

interface Props {
  modelValue: string
  label?: string
  hint?: string
  required?: boolean
  height?: string
  /** 期望的 JSON 类型：array (默认) / object / any */
  mode?: 'array' | 'object' | 'any'
}

const props = withDefaults(defineProps<Props>(), {
  height: '400px',
  required: false,
  mode: 'array',
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'error': [error: string | null]
}>()

const editorContainer = ref<HTMLElement | null>(null)
let editorView: EditorView | null = null
const hasError = ref(false)
const errorMessage = ref<string | null>(null)

// 创建编辑器
const createEditor = () => {
  if (!editorContainer.value) return

  // 清理旧编辑器
  if (editorView) {
    editorView.destroy()
  }

  const extensions = [
    lineNumbers(),
    highlightActiveLineGutter(),
    highlightSpecialChars(),
    history(),
    foldGutter(),
    drawSelection(),
    EditorState.allowMultipleSelections.of(true),
    syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
    bracketMatching(),
    closeBrackets(),
    autocompletion(),
    highlightActiveLine(),
    highlightSelectionMatches(),
    keymap.of([
      ...closeBracketsKeymap,
      ...defaultKeymap,
      ...searchKeymap,
      ...historyKeymap,
      ...foldKeymap,
      ...completionKeymap,
      ...lintKeymap,
    ]),
    json(),
    EditorView.updateListener.of((update) => {
      if (update.docChanged) {
        const content = update.state.doc.toString()
        emit('update:modelValue', content)
        validateJsonContent(content)
      }
    }),
    EditorView.theme({
      '&': {
        fontSize: '14px',
        height: props.height,
      },
      '.cm-scroller': {
        overflow: 'auto',
        fontFamily: 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace',
      },
      '.cm-content': {
        padding: '12px',
        minHeight: props.height,
      },
      '.cm-focused': {
        outline: 'none',
      },
    }),
  ]

  const state = EditorState.create({
    doc: props.modelValue || '',
    extensions,
  })

  editorView = new EditorView({
    state,
    parent: editorContainer.value,
  })
}

// 验证JSON内容
const validateJsonContent = (content: string) => {
  if (!content.trim()) {
    hasError.value = false
    errorMessage.value = null
    emit('error', null)
    return
  }

  try {
    const parsed = JSON.parse(content)
    if (props.mode === 'array' && !Array.isArray(parsed)) {
      hasError.value = true
      errorMessage.value = 'JSON必须是数组格式'
      emit('error', errorMessage.value)
      return
    }
    if (props.mode === 'object' && (Array.isArray(parsed) || typeof parsed !== 'object' || parsed === null)) {
      hasError.value = true
      errorMessage.value = 'JSON必须是对象格式 (key/value)'
      emit('error', errorMessage.value)
      return
    }
    hasError.value = false
    errorMessage.value = null
    emit('error', null)
  } catch (e: unknown) {
    hasError.value = true
    errorMessage.value = `JSON格式错误: ${e instanceof Error ? e.message : String(e)}`
    emit('error', errorMessage.value)
  }
}

// 格式化JSON
const formatJson = () => {
  if (!editorView) return

  try {
    const content = editorView.state.doc.toString()
    if (!content.trim()) {
      return
    }
    const parsed = JSON.parse(content)
    const formatted = JSON.stringify(parsed, null, 2)
    editorView.dispatch({
      changes: {
        from: 0,
        to: editorView.state.doc.length,
        insert: formatted,
      },
    })
    validateJsonContent(formatted)
  } catch (e: unknown) {
    errorMessage.value = `无法格式化: ${e instanceof Error ? e.message : String(e)}`
    hasError.value = true
  }
}

// 验证JSON
const validateJson = () => {
  if (!editorView) return
  const content = editorView.state.doc.toString()
  validateJsonContent(content)
  
  if (!hasError.value && content.trim()) {
    // 可以显示成功提示
    errorMessage.value = null
  }
}

// 监听外部值变化
watch(
  () => props.modelValue,
  (newValue) => {
    if (editorView) {
      const currentContent = editorView.state.doc.toString()
      if (currentContent !== (newValue || '')) {
        editorView.dispatch({
          changes: {
            from: 0,
            to: editorView.state.doc.length,
            insert: newValue || '',
          },
        })
        // 更新后重新验证
        validateJsonContent(newValue || '')
      }
    }
  },
  { immediate: false }
)

onMounted(() => {
  nextTick(() => {
    createEditor()
  })
})

onBeforeUnmount(() => {
  if (editorView) {
    editorView.destroy()
  }
})
</script>

<style scoped>
.json-editor-wrapper {
  width: 100%;
}

.json-editor-container {
  background: white;
}

:deep(.cm-editor) {
  height: 100%;
}

:deep(.cm-scroller) {
  height: 100%;
}
</style>