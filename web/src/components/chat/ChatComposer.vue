<template>
  <div style="padding: 12px 24px 20px; background: var(--bg-surface);">
    <div style="max-width: 820px; margin: 0 auto;">
      <div style="border: 1px solid var(--border-strong); border-radius: 20px; background: var(--bg-surface); padding: 12px 16px; box-shadow: var(--shadow-md); transition: border-color 0.2s;">
        <textarea
          v-model="inputText"
          ref="textareaRef"
          rows="2"
          class="unstyled"
          :maxlength="maxLength"
          :placeholder="placeholder"
          :disabled="disabled"
          style="width: 100%; border: 0; outline: 0; resize: none; font: inherit; font-size: var(--text-md); color: var(--fg-default); background: transparent; line-height: 1.5; max-height: 200px;"
          @input="onInput"
          @keydown.enter.prevent="onEnterKey"
        ></textarea>

        <div class="row-between" style="margin-top: 4px;">
          <!-- 左侧：chips -->
          <div class="row" style="gap: 6px;">
            <span v-for="(chip, i) in chips" :key="i" class="chip chip-outline" style="font-family: var(--font-mono);">
              {{ chip }}
            </span>
          </div>

          <!-- 右侧：模型选择 pill + 字数 + 停止/发送 -->
          <div class="row" style="gap: 8px; align-items: center;">
            <span v-if="inputText.length > 0 && !isProcessing" class="t-caption" style="font-family: var(--font-mono); color: var(--fg-subtle);">
              {{ inputText.length }}/{{ maxLength }}
            </span>

            <!-- 模型 + 思考 组合 Pill（仅有 preset 时显示） -->
            <div v-if="presets.length > 0" style="position: relative;" ref="pillRef">
              <button
                class="btn btn-ghost btn-sm"
                style="padding: 0 10px 0 8px; gap: 5px; font-size: var(--text-sm); color: var(--fg-muted); border: 1px solid var(--border-default); border-radius: 999px; height: 30px; white-space: nowrap;"
                @click.stop="openPresetMenu($event)"
                :title="'切换模型 / 思考模式'"
              >
                <!-- 思考已启用时在模型名前显示标记 -->
                <span
                  v-if="selectedPreset?.thinking?.supported && localThinkingEnabled"
                  style="display: inline-flex; align-items: center; gap: 2px; font-size: var(--text-xs); font-weight: 600; color: var(--accent-600); background: var(--accent-50); border-radius: 5px; padding: 1px 5px; line-height: 1.4;"
                >
                  <svg width="10" height="10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
                  </svg>
                  思考
                </span>
                <span>{{ selectedPreset?.model_display_name || selectedPreset?.label || '选择模型' }}</span>
                <svg style="flex-shrink:0;" width="10" height="10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/>
                </svg>
              </button>

              <!-- 下拉菜单（Teleport to body，从右侧定位） -->
              <Teleport to="body">
                <div
                  v-if="showPresetMenu"
                  style="position: fixed; z-index: 9999; min-width: 220px; background: var(--bg-surface); border: 1px solid var(--border-strong); border-radius: var(--radius-xl); box-shadow: var(--shadow-lg); overflow: hidden;"
                  :style="menuStyle"
                  @click.stop
                >
                  <!-- 模型列表 -->
                  <div style="padding: 4px 0;">
                    <button
                      v-for="p in presets"
                      :key="p.id"
                      @click="selectPreset(p.id)"
                      style="width: 100%; text-align: left; padding: 9px 14px; font-size: var(--text-sm); cursor: pointer; display: flex; align-items: center; gap: 8px; border: none; background: none; transition: background 0.1s;"
                      :style="p.id === selectedPresetId ? 'background: var(--bg-surface-2);' : ''"
                      @mouseenter="($event.currentTarget as HTMLElement).style.background = 'var(--bg-surface-2)'"
                      @mouseleave="($event.currentTarget as HTMLElement).style.background = p.id === selectedPresetId ? 'var(--bg-surface-2)' : 'transparent'"
                    >
                      <!-- 选中勾 -->
                      <svg v-if="p.id === selectedPresetId" width="14" height="14" fill="currentColor" viewBox="0 0 20 20" style="color: var(--accent-600); flex-shrink: 0;">
                        <path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd"/>
                      </svg>
                      <span v-else style="width: 14px; flex-shrink: 0;"></span>

                      <div style="flex: 1; min-width: 0;">
                        <div style="font-weight: 500; color: var(--fg-default); line-height: 1.3;">
                          {{ p.model_display_name || p.label || p.id }}
                        </div>
                      </div>

                      <!-- 思考标签 -->
                      <span v-if="p.thinking?.supported"
                        style="flex-shrink: 0; font-size: var(--text-xs); color: var(--fg-subtle); background: var(--bg-surface-2); border: 1px solid var(--border-default); border-radius: 4px; padding: 1px 5px;"
                      >思考</span>
                    </button>
                  </div>

                  <!-- 思考模式开关（仅当前 preset 支持思考时显示） -->
                  <template v-if="selectedPreset?.thinking?.supported">
                    <div style="border-top: 1px solid var(--border-default); margin: 0;"></div>
                    <div
                      style="padding: 10px 14px; display: flex; align-items: center; justify-content: space-between; gap: 8px; cursor: pointer; transition: background 0.1s;"
                      @mouseenter="($event.currentTarget as HTMLElement).style.background = 'var(--bg-surface-2)'"
                      @mouseleave="($event.currentTarget as HTMLElement).style.background = 'transparent'"
                      @click.stop="toggleThinking"
                    >
                      <div style="display: flex; align-items: center; gap: 7px; font-size: var(--text-sm); color: var(--fg-default);">
                        <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24" :style="localThinkingEnabled ? 'color: var(--accent-600);' : 'color: var(--fg-muted);'">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
                        </svg>
                        <span style="font-weight: 500;">思考模式</span>
                      </div>
                      <!-- Toggle switch -->
                      <div
                        style="position: relative; width: 36px; height: 20px; border-radius: 10px; transition: background 0.2s; flex-shrink: 0;"
                        :style="localThinkingEnabled ? 'background: var(--ink-950);' : 'background: var(--ink-200);'"
                      >
                        <div
                          style="position: absolute; top: 2px; width: 16px; height: 16px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.25); transition: left 0.18s;"
                          :style="localThinkingEnabled ? 'left: 18px;' : 'left: 2px;'"
                        ></div>
                      </div>
                    </div>
                  </template>
                </div>
              </Teleport>
            </div>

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
  enabled_by_default?: boolean
  budget?: number
}

interface AnswerLLMPreset {
  id: string
  label: string
  llm_config_id: number
  thinking?: ThinkingConfig
  is_default: boolean
  model_display_name?: string
  llm_parameters?: {
    provider_extra?: Record<string, unknown>
    default_parameters?: Record<string, unknown>
    extra_headers?: Record<string, string> | null
  }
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
const pillRef = ref<HTMLElement>()
const showPresetMenu = ref(false)
const menuStyle = ref<Record<string, string>>({})

const localThinkingEnabled = ref<boolean>(false)

const selectedPreset = computed(() =>
  props.presets.find(p => p.id === props.selectedPresetId)
  ?? props.presets.find(p => p.is_default)
  ?? props.presets[0]
  ?? null
)

/** 从 preset 的 provider_extra 检测当前思考模式状态（兼容 Alibaba enable_thinking 和 DeepSeek/Bytedance/ZhipuAI thinking.type）*/
function detectThinkingFromPreset(preset: AnswerLLMPreset | null): boolean {
  if (!preset?.thinking?.supported) return false
  const pe = preset.llm_parameters?.provider_extra
  if (!pe) return false
  if (typeof pe.enable_thinking === 'boolean') return pe.enable_thinking
  if (pe.thinking && typeof pe.thinking === 'object' && (pe.thinking as Record<string, unknown>).type === 'enabled') return true
  return false
}

watch(selectedPreset, (preset) => {
  if (preset?.thinking?.supported) {
    localThinkingEnabled.value = detectThinkingFromPreset(preset)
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

// 菜单从 pill 右侧对齐，向上弹出
const openPresetMenu = (event: MouseEvent) => {
  if (showPresetMenu.value) {
    showPresetMenu.value = false
    return
  }
  const btn = event.currentTarget as HTMLElement
  const rect = btn.getBoundingClientRect()
  menuStyle.value = {
    top: `${rect.top}px`,
    right: `${window.innerWidth - rect.right}px`,
    transform: 'translateY(-100%) translateY(-6px)',
  }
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
