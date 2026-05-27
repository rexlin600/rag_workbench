<template>
  <div style="padding: 16px 24px 24px; background: var(--bg-surface); border-top: 1px solid var(--border-soft);">
    <div style="max-width: 820px; margin: 0 auto;">
      <div style="border: 1px solid var(--border-strong); border-radius: var(--radius-lg); background: var(--bg-surface); padding: 10px 12px; box-shadow: var(--shadow-sm); transition: border-color 0.2s;">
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
        
        <div class="row-between" style="margin-top: 6px;">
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

          <div class="row" style="gap: 8px;">
            <span v-if="inputText.length > 0" class="t-caption" style="font-family: var(--font-mono);">
              {{ inputText.length }}/{{ maxLength }}
            </span>
            <button
              class="btn btn-sm"
              :class="isProcessing ? '' : 'btn-primary'"
              :disabled="primaryDisabled"
              @click="onPrimaryAction"
              :title="isProcessing ? '停止生成' : '发送问题'"
              :style="isProcessing ? 'background: var(--ink-950); color: var(--ink-0); border-color: var(--ink-950);' : ''"
            >
              <template v-if="!isProcessing">
                发送 <span class="kbd" style="margin-left: 4px; background: rgba(255,255,255,0.1); border-color: transparent; color: var(--ink-0);">↵</span>
              </template>
              <template v-else>
                停止 <span class="blink" style="display: inline-block; width: 6px; height: 6px; background: currentColor; border-radius: 50%; margin-left: 4px;"></span>
              </template>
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
