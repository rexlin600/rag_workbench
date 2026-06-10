<template>
  <div class="llm-parameters-editor space-y-4">
    <!-- 工具栏 -->
    <div class="flex items-center justify-between gap-2 flex-wrap">
      <div class="text-sm font-medium text-gray-700">参数配置</div>
      <div class="flex items-center gap-2">
        <!-- 填入示例下拉 -->
        <div class="relative" v-click-outside="() => (showExampleMenu = false)">
          <button
            type="button"
            class="px-3 py-1.5 text-xs font-medium text-white bg-blue-600 rounded hover:bg-blue-700 transition-colors"
            @click="showExampleMenu = !showExampleMenu"
          >
            填入示例 ▾
          </button>
          <div
            v-if="showExampleMenu"
            class="absolute right-0 mt-1 w-56 bg-white border border-gray-200 rounded-md shadow-lg z-10 py-1"
          >
            <button
              v-for="key in providerKeys"
              :key="key"
              type="button"
              class="block w-full text-left px-3 py-2 text-xs hover:bg-gray-100"
              @click="applyExample(key)"
            >
              {{ PROVIDER_EXAMPLES[key].display_name }}
            </button>
          </div>
        </div>

        <!-- 清空 -->
        <button
          type="button"
          class="px-3 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 rounded hover:bg-gray-200 transition-colors"
          @click="clearAll"
        >
          清空
        </button>

        <!-- 查看文档 -->
        <a
          v-if="currentExample.docs_url"
          :href="currentExample.docs_url"
          target="_blank"
          rel="noopener noreferrer"
          class="px-3 py-1.5 text-xs font-medium text-gray-700 border border-gray-300 rounded hover:bg-gray-50 transition-colors"
        >
          查看文档 ↗
        </a>
      </div>
    </div>

    <!-- default_parameters 区块 -->
    <div>
      <div class="flex items-center justify-between mb-1">
        <label class="block text-xs font-medium text-gray-700">
          标准参数 default_parameters
          <span class="text-gray-400 ml-1">(OpenAI 标准参数：temperature/top_p/max_tokens 等)</span>
        </label>
        <button
          v-if="currentExample.known_fields.length"
          type="button"
          class="text-xs text-blue-600 hover:underline"
          @click="showStdFields = !showStdFields"
        >
          {{ showStdFields ? '隐藏' : '展开' }}该厂商常见字段
        </button>
      </div>
      <div
        v-if="showStdFields && stdKnownFields.length"
        class="mb-2 p-2 bg-blue-50 border border-blue-200 rounded text-xs"
      >
        <div v-for="f in stdKnownFields" :key="f.key" class="flex gap-2 py-0.5">
          <code class="font-mono text-blue-700 cursor-pointer" @click="insertKey('default', f.key, f.type)">{{ f.key }}</code>
          <span class="text-gray-600">{{ f.type }}</span>
          <span class="text-gray-500">— {{ f.description }}</span>
        </div>
      </div>
      <JsonEditor
        v-model="defaultParametersText"
        mode="object"
        height="180px"
        hint="JSON 对象格式 (key/value)"
      />
    </div>

    <!-- provider_extra 区块 -->
    <div>
      <div class="flex items-center justify-between mb-1">
        <label class="block text-xs font-medium text-gray-700">
          厂商私有字段 provider_extra
          <span class="text-gray-400 ml-1">(thinking_budget/enable_thinking 等，透传到 extra_body)</span>
        </label>
        <button
          v-if="currentExample.known_fields.length"
          type="button"
          class="text-xs text-blue-600 hover:underline"
          @click="showExtFields = !showExtFields"
        >
          {{ showExtFields ? '隐藏' : '展开' }}该厂商常见字段
        </button>
      </div>
      <div
        v-if="showExtFields && extKnownFields.length"
        class="mb-2 p-2 bg-amber-50 border border-amber-200 rounded text-xs"
      >
        <div v-for="f in extKnownFields" :key="f.key" class="flex gap-2 py-0.5">
          <code class="font-mono text-amber-700 cursor-pointer" @click="insertKey('extra', f.key, f.type)">{{ f.key }}</code>
          <span class="text-gray-600">{{ f.type }}</span>
          <span class="text-gray-500">— {{ f.description }}</span>
        </div>
      </div>
      <JsonEditor
        v-model="providerExtraText"
        mode="object"
        height="160px"
        hint="JSON 对象格式 (key/value)"
      />
    </div>

    <!-- extra_headers 区块（默认折叠） -->
    <div v-if="showExtraHeaders">
      <button
        type="button"
        class="text-xs text-gray-600 hover:text-gray-900 mb-1"
        @click="collapseHeaders = !collapseHeaders"
      >
        {{ collapseHeaders ? '展开' : '折叠' }} HTTP 请求头 extra_headers ▾
      </button>
      <div v-if="!collapseHeaders">
        <JsonEditor
          v-model="extraHeadersText"
          mode="object"
          height="120px"
          hint="厂商私有 HTTP 请求头（兜底）"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import JsonEditor from '@/components/ui/JsonEditor.vue'
import { PROVIDER_EXAMPLES, PROVIDER_KEYS, getProviderExample } from '@/constants/providerExamples'

interface LLMParameters {
  default_parameters?: Record<string, unknown>
  provider_extra?: Record<string, unknown>
  extra_headers?: Record<string, string> | null
}

interface Props {
  providerKey: string
  modelValue: LLMParameters
  showExtraHeaders?: boolean
  supportsReasoning?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  showExtraHeaders: false,
  supportsReasoning: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: LLMParameters]
  'parse-error': [hasError: boolean]
}>()

const showExampleMenu = ref(false)
const showStdFields = ref(false)
const showExtFields = ref(false)
const collapseHeaders = ref(true)

const providerKeys = PROVIDER_KEYS
const currentExample = computed(() => getProviderExample(props.providerKey))

const stdKnownFields = computed(() => {
  const stdKeys = new Set([
    'temperature', 'top_p', 'max_tokens', 'max_completion_tokens',
    'presence_penalty', 'frequency_penalty', 'seed', 'reasoning_effort',
    'stop', 'response_format', 'store', 'n',
  ])
  return currentExample.value.known_fields.filter((f) => stdKeys.has(f.key))
})

const extKnownFields = computed(() =>
  currentExample.value.known_fields.filter(
    (f) => !stdKnownFields.value.find((s) => s.key === f.key)
  )
)

// ── 字符串 ↔ 对象互转 ────────────────────────────────────────────────────
function objToText(obj: Record<string, unknown> | null | undefined): string {
  if (!obj || Object.keys(obj).length === 0) return ''
  return JSON.stringify(obj, null, 2)
}

type ParseResult =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false }

/** 尝试把文本解析为对象。空文本视为合法的空对象。 */
function tryParseObj(text: string): ParseResult {
  if (!text.trim()) return { ok: true, value: {} }
  try {
    const parsed = JSON.parse(text)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return { ok: true, value: parsed as Record<string, unknown> }
    }
  } catch {
    // fallthrough
  }
  return { ok: false }
}

/** 语义相等判断：递归深比较，对象按排序后的 key 序列对比 —— 避免 key 顺序差异
 * 触发父级回写而覆盖用户正在编辑的草稿（如调整字段顺序、刚刚 insertKey）。 */
function semanticEqual(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (a === null || b === null) return a === b
  if (typeof a !== typeof b) return false
  if (typeof a !== 'object') return a === b
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b)) return false
    if (a.length !== b.length) return false
    return a.every((x, i) => semanticEqual(x, b[i]))
  }
  const ka = Object.keys(a as Record<string, unknown>).sort()
  const kb = Object.keys(b as Record<string, unknown>).sort()
  if (ka.length !== kb.length || ka.some((k, i) => k !== kb[i])) return false
  return ka.every((k) =>
    semanticEqual(
      (a as Record<string, unknown>)[k],
      (b as Record<string, unknown>)[k],
    )
  )
}

const defaultParametersText = ref(objToText(props.modelValue.default_parameters))
const providerExtraText = ref(objToText(props.modelValue.provider_extra))
const extraHeadersText = ref(objToText((props.modelValue.extra_headers as Record<string, unknown>) || null))

// 解析状态：true 表示当前文本无效（非空且无法解析为对象）
const defaultParametersInvalid = ref(false)
const providerExtraInvalid = ref(false)
const extraHeadersInvalid = ref(false)
const hasParseError = computed(
  () => defaultParametersInvalid.value || providerExtraInvalid.value || extraHeadersInvalid.value
)

// 监听外部 modelValue 变化 → 仅在语义不一致时回写本地文本，避免覆盖用户草稿
//   - 用户正在输入中（草稿无效）：不回写
//   - 用户输入的合法 JSON 与父级 obj 语义相同（只是格式差异）：不回写，保留用户格式
watch(
  () => props.modelValue,
  (val) => {
    if (!defaultParametersInvalid.value) {
      const cur = tryParseObj(defaultParametersText.value)
      const next = { ...(val.default_parameters || {}) } as Record<string, unknown>
      if (cur.ok && !semanticEqual(cur.value, next)) {
        defaultParametersText.value = objToText(next)
      }
    }
    if (!providerExtraInvalid.value) {
      const cur = tryParseObj(providerExtraText.value)
      const next = { ...(val.provider_extra || {}) } as Record<string, unknown>
      if (cur.ok && !semanticEqual(cur.value, next)) {
        providerExtraText.value = objToText(next)
      }
    }
    if (!extraHeadersInvalid.value) {
      const cur = tryParseObj(extraHeadersText.value)
      const next = (val.extra_headers || {}) as Record<string, unknown>
      if (cur.ok && !semanticEqual(cur.value, next)) {
        extraHeadersText.value = objToText(next)
      }
    }
  },
  { deep: true }
)

// 监听内部 text 变化 → 仅在所有区块都合法时向上 emit；无效草稿保留在本地不外泄
function emitUpdate() {
  const std = tryParseObj(defaultParametersText.value)
  const ext = tryParseObj(providerExtraText.value)
  const headers = tryParseObj(extraHeadersText.value)
  defaultParametersInvalid.value = !std.ok
  providerExtraInvalid.value = !ext.ok
  extraHeadersInvalid.value = !headers.ok

  emit('parse-error', hasParseError.value)
  if (!std.ok || !ext.ok || !headers.ok) {
    // 有任一区块草稿无效：不 emit modelValue，避免父级被强制写成 {}
    return
  }
  emit('update:modelValue', {
    default_parameters: std.value,
    provider_extra: ext.value,
    extra_headers: props.showExtraHeaders
      ? (headers.value as Record<string, string>)
      : props.modelValue.extra_headers ?? null,
  })
}

watch([defaultParametersText, providerExtraText, extraHeadersText], () => emitUpdate())

// ── 操作 ────────────────────────────────────────────────────────────────
function applyExample(key: string) {
  showExampleMenu.value = false
  const tpl = PROVIDER_EXAMPLES[key]
  if (!tpl) return
  // 根据当前模型是否支持思考，选择对应的 provider_extra 模板
  const extraTpl = props.supportsReasoning
    ? tpl.thinking_provider_extra_example
    : tpl.provider_extra_example
  // merge：保留用户已填的非冲突字段；草稿无效时以空对象起点
  const curStd = tryParseObj(defaultParametersText.value)
  const curExt = tryParseObj(providerExtraText.value)
  defaultParametersText.value = objToText({
    ...(curStd.ok ? curStd.value : {}),
    ...tpl.default_parameters_example,
  })
  providerExtraText.value = objToText({
    ...(curExt.ok ? curExt.value : {}),
    ...extraTpl,
  })
}

function clearAll() {
  defaultParametersText.value = ''
  providerExtraText.value = ''
  if (props.showExtraHeaders) {
    extraHeadersText.value = ''
  }
}

function defaultValueForType(typeStr: string): unknown {
  const t = (typeStr || '').toLowerCase()
  if (t.startsWith('bool')) return true
  if (t.startsWith('int') || t.startsWith('number')) return 0
  return ''
}

function insertKey(target: 'default' | 'extra', key: string, typeHint = '') {
  const isStd = target === 'default'
  const text = isStd ? defaultParametersText.value : providerExtraText.value
  const parsed = tryParseObj(text)
  const cur = parsed.ok ? { ...parsed.value } : {}
  if (cur[key] === undefined) {
    cur[key] = defaultValueForType(typeHint)
  }
  if (isStd) {
    defaultParametersText.value = objToText(cur)
  } else {
    providerExtraText.value = objToText(cur)
  }
}

// 简易 click-outside directive
const vClickOutside = {
  mounted(el: HTMLElement, binding: { value: () => void }) {
    el._handleClick = (event: MouseEvent) => {
      if (!el.contains(event.target as Node)) binding.value()
    }
    document.addEventListener('click', el._handleClick)
  },
  unmounted(el: HTMLElement) {
    if (el._handleClick) document.removeEventListener('click', el._handleClick)
  },
}

declare global {
  interface HTMLElement {
    _handleClick?: (event: MouseEvent) => void
  }
}
</script>

<style scoped>
.llm-parameters-editor {
  width: 100%;
}
</style>
