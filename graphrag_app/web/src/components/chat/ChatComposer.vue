<template>
  <div style="padding: 12px 24px 20px; background: var(--bg-surface);">
    <div style="max-width: 820px; margin: 0 auto;">
      <div style="border: 1px solid var(--border-strong); border-radius: 20px; background: var(--bg-surface); padding: 12px 16px; box-shadow: var(--shadow-md); transition: border-color 0.2s;">
        <textarea
          v-model="inputText"
          ref="textareaRef"
          rows="2"
          :maxlength="maxLength"
          :placeholder="placeholder"
          :disabled="disabled"
          style="width: 100%; border: 0; outline: 0; resize: none; font: inherit; font-size: var(--text-md); color: var(--fg-default); background: transparent; line-height: 1.5; max-height: 200px;"
          @input="onInput"
          @keydown.enter.prevent="onEnterKey"
        ></textarea>

        <div class="row-between" style="margin-top: 4px;">
          <div class="row" style="gap: 6px;">
            <button class="btn btn-ghost btn-sm" title="附件" disabled style="padding: 0 8px; color: var(--fg-muted);">
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" />
              </svg>
            </button>
            <span
              v-for="(chip, i) in chips"
              :key="i"
              class="chip chip-outline"
              style="font-family: var(--font-mono);"
            >
              {{ chip }}
            </span>
          </div>

          <div class="row" style="gap: 8px; align-items: center;">
            <span v-if="inputText.length > 0 && !isProcessing" class="t-caption" style="font-family: var(--font-mono); color: var(--fg-subtle);">
              {{ inputText.length }}/{{ maxLength }}
            </span>
            <!-- 停止按钮：生成中始终显示 -->
            <button
              v-if="isProcessing"
              @click="onPrimaryAction"
              title="停止生成"
              style="width: 36px; height: 36px; border-radius: 50%; border: none; background: var(--ink-950); color: var(--ink-0); display: grid; place-items: center; cursor: pointer; flex-shrink: 0; transition: opacity 0.15s;"
            >
              <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
                <rect x="6" y="6" width="12" height="12" rx="2"/>
              </svg>
            </button>
            <!-- 发送按钮：仅在有有效内容时显示 -->
            <button
              v-else-if="inputText.trim().length > 0"
              :disabled="primaryDisabled"
              @click="onPrimaryAction"
              title="发送问题 (Enter)"
              :style="`width: 36px; height: 36px; border-radius: 50%; border: none; background: var(--accent-600); color: #fff; display: grid; place-items: center; cursor: pointer; flex-shrink: 0; transition: opacity 0.15s; ${primaryDisabled ? 'opacity: 0.4; cursor: not-allowed;' : ''}`"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 19V5m0 0l-7 7m7-7l7 7"/>
              </svg>
            </button>
          </div>
        </div>
      </div>

      <div class="t-caption" style="text-align: center; margin-top: 8px;">
        {{ hintText || '回答可能包含错误信息 · 引用来源以原始文档为准' }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'

const props = withDefaults(defineProps<{
  disabled?: boolean
  placeholder?: string
  isProcessing?: boolean
  maxLength?: number
  chips?: string[]
  hintText?: string
  modelValue?: string
}>(), {
  disabled: false,
  placeholder: '输入问题...',
  isProcessing: false,
  maxLength: 200,
  chips: () => [],
  hintText: '',
  modelValue: ''
})

const emit = defineEmits<{
  send: [message: string]
  stop: []
  'update:modelValue': [value: string]
}>()

const inputText = ref(props.modelValue)
const textareaRef = ref<HTMLTextAreaElement>()

watch(() => props.modelValue, (val) => {
  if (val !== inputText.value) {
    inputText.value = val
  }
})

const primaryDisabled = computed(() => {
  if (props.isProcessing) return false
  return props.disabled || !inputText.value.trim()
})

const onInput = (event: Event) => {
  const target = event.target as HTMLTextAreaElement
  target.style.height = 'auto'
  const newHeight = Math.min(target.scrollHeight, 200)
  target.style.height = newHeight + 'px'
  emit('update:modelValue', inputText.value)
}

const onEnterKey = (event: KeyboardEvent) => {
  if (event.shiftKey) return
  onPrimaryAction()
}

const onPrimaryAction = () => {
  if (props.isProcessing) {
    emit('stop')
    return
  }
  const text = inputText.value.trim()
  if (!text || props.disabled) return
  emit('send', text)
}

defineExpose({ textareaRef })
</script>
