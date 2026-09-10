<template>
  <div class="space-y-4">
    <p v-if="hint" class="text-xs text-slate-400">{{ hint }}</p>
    <section>
      <p class="mb-1.5 text-xs font-semibold text-slate-500">系统提示词</p>
      <pre class="whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 font-mono text-xs leading-5 text-slate-700">{{ template?.system_prompt || '（未配置）' }}</pre>
    </section>
    <section>
      <p class="mb-1.5 text-xs font-semibold text-slate-500">用户提示词</p>
      <pre class="whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 font-mono text-xs leading-5 text-slate-700">{{ template?.user_prompt_template || '（未配置）' }}</pre>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { PromptTemplate } from '@/services/ai-config/promptTemplateApi'

const props = defineProps<{
  template?: PromptTemplate | null
}>()

const hint = computed(() => {
  if (!props.template) return ''
  const parts = [props.template.template_name]
  if (props.template.template_type_name) parts.push(props.template.template_type_name)
  if (props.template.version) parts.push(`v${props.template.version}`)
  return parts.join(' · ')
})
</script>
