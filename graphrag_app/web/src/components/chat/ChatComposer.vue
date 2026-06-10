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
          <!-- 左侧：模型选择器 + 思考 toggle -->
          <div class="row" style="gap: 6px; position: relative;">
            <!-- 模型切换按钮（仅有 presets 时显示） -->
            <div v-if="presets.length > 0" style="position: relative;">
              <button
                class="btn btn-ghost btn-sm"
                style="padding: 0 8px; gap: 4px; font-size: var(--text-sm); color: var(--fg-muted);"
                @click.stop="openPresetMenu($event)"
                :title="'切换应答模型'"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
                </svg>
                <span>{{ selectedPreset?.model_display_name || selectedPreset?.label || '选择模型' }}</span>
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/>
                </svg>
              </button>

              <!-- Preset 下拉菜单 -->
              <Teleport to="body">
                <div
                  v-if="showPresetMenu"
                  style="position: fixed; z-index: 9999; min-width: 200px; background: var(--bg-surface); border: 1px solid var(--border-strong); border-radius: var(--radius-xl); box-shadow: var(--shadow-lg); padding: 4px 0; overflow: hidden;"
                  :style="menuStyle"
                  @click.stop
                >
                  <button
                    v-for="p in presets"
                    :key="p.id"
                    @click="selectPreset(p.id)"
                    style="width: 100%; text-align: left; padding: 8px 12px; font-size: var(--text-sm); cursor: pointer; display: flex; align-items: center; gap: 8px; border: none; background: none; transition: background 0.1s;"
                    :style="p.id === selectedPresetId ? 'background: var(--bg-surface-2); color: var(--fg-default); font-weight: 600;' : 'color: var(--fg-default);'"
                    @mouseenter="($event.currentTarget as HTMLElement).style.background = 'var(--bg-surface-2)'"
                    @mouseleave="($event.currentTarget as HTMLElement).style.background = p.id === selectedPresetId ? 'var(--bg-surface-2)' : 'transparent'"
                  >
                    <svg v-if="p.id === selectedPresetId" class="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 20 20" style="color: var(--accent-600); flex-shrink: 0;">
                      <path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd"/>
                    </svg>
                    <span v-else style="width: 14px; flex-shrink: 0;"></span>
                    <span>{{ p.model_display_name || p.label || p.id }}</span>
                    <span v-if="p.thinking?.supported" style="margin-left: auto; font-size: 10px; color: var(--fg-subtle);">思考</span>
                  </button>
                </div>
              </Teleport>
            </div>

            <!-- 思考模式 toggle（当前 preset 支持思考时显示） -->
            <button
              v-if="selectedPreset?.thinking?.supported"
              @click="toggleThinking"
              class="btn btn-ghost btn-sm"
              style="padding: 0 8px; gap: 4px; font-size: var(--text-sm);"
              :style="localThinkingEnabled
                ? 'color: var(--accent-600); background: var(--accent-50);'
                : 'color: var(--fg-muted);'"
              :title="localThinkingEnabled ? '思考模式已开启（点击关闭）' : '点击开启思考模式'"
            >
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
              </svg>
              <span>{{ localThinkingEnabled ? '思考中' : '思考' }}</span>
            </button>

            <!-- chips -->
            <span v-for="(chip, i) in chips" :key="i" class="chip chip-outline" style="font-family: var(--font-mono);">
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
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'

interface ThinkingConfig {
  supported: boolean
  enabled_by_default: boolean
  budget: number
}

interface AnswerLLMPreset {
  id: string
  label: string
  llm_config_id: number
  thinking?: ThinkingConfig
  is_default: boolean
}

const props = withDefaults(defineProps<{
  disabled?: boolean
  placeholder?: string
  isProcessing?: boolean
  maxLength?: number
  chips?: string[]
  hintText?: string
  modelValue?: string
  presets?: AnswerLLMPreset[]
  selectedPresetId?: string | null
  thinkingEnabled?: boolean | null
}>(), {
  disabled: false,
  placeholder: '输入问题...',
  isProcessing: false,
  maxLength: 200,
  chips: () => [],
  hintText: '',
  modelValue: '',
  presets: () => [],
  selectedPresetId: null,
  thinkingEnabled: null,
})

const emit = defineEmits<{
  send: [message: string]
  stop: []
  'update:modelValue': [value: string]
  'update:selectedPresetId': [value: string | null]
  'update:thinkingEnabled': [value: boolean]
}>()

const inputText = ref(props.modelValue)
const textareaRef = ref<HTMLTextAreaElement>()
const showPresetMenu = ref(false)
const menuStyle = ref({ top: '0px', left: '0px' })

// 本地 thinking 状态：初始值来自 prop，后续由用户切换
const localThinkingEnabled = ref<boolean>(false)

const selectedPreset = computed(() =>
  props.presets.find(p => p.id === props.selectedPresetId)
  ?? props.presets.find(p => p.is_default)
  ?? props.presets[0]
  ?? null
)

// 切换 preset 时，以父组件传入的 thinkingEnabled prop 为准（DocumentRetrieval 从 provider_extra 读取）
watch(selectedPreset, (preset) => {
  if (preset?.thinking?.supported) {
    localThinkingEnabled.value = props.thinkingEnabled ?? false
  } else {
    localThinkingEnabled.value = false
  }
}, { immediate: true })

watch(() => props.modelValue, (val) => {
  if (val !== inputText.value) inputText.value = val
})

const primaryDisabled = computed(() => {
  if (props.isProcessing) return false
  return props.disabled || !inputText.value.trim()
})

const selectPreset = (id: string) => {
  emit('update:selectedPresetId', id)
  showPresetMenu.value = false
}

const toggleThinking = () => {
  localThinkingEnabled.value = !localThinkingEnabled.value
  emit('update:thinkingEnabled', localThinkingEnabled.value)
}

// 计算菜单位置（弹出在按钮正上方）
const openPresetMenu = (event: MouseEvent) => {
  if (showPresetMenu.value) {
    showPresetMenu.value = false
    return
  }
  const btn = event.currentTarget as HTMLElement
  const rect = btn.getBoundingClientRect()
  // 先设 top 为按钮顶部，再由 translateY(-100%) 把菜单整体上移
  menuStyle.value = {
    top: `${rect.top}px`,
    left: `${rect.left}px`,
    transform: 'translateY(-100%)',
  } as any
  showPresetMenu.value = true
}

const closeMenuOnClickOutside = () => {
  showPresetMenu.value = false
}

onMounted(() => document.addEventListener('click', closeMenuOnClickOutside))
onUnmounted(() => document.removeEventListener('click', closeMenuOnClickOutside))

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

defineExpose({ textareaRef, localThinkingEnabled })
</script>
