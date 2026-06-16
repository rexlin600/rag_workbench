<template>
  <div
    class="rag-node"
    :class="{
      'rag-node--terminal': isTerminal,
      'rag-node--disabled': data.status === 'disabled',
    }"
    :style="nodeStyleVars"
  >
    <Handle type="target" :position="Position.Left" class="rag-handle" />
    <div class="rag-node__label">{{ data.label }}</div>
    <div v-if="data.subtitle" class="rag-node__subtitle">{{ data.subtitle }}</div>
    <div v-if="data.disabled_reason" class="rag-node__reason">
      （{{ data.disabled_reason }}）
    </div>
    <Handle type="source" :position="Position.Right" class="rag-handle" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'

interface RagNodeData {
  kind: string
  label: string
  subtitle?: string | null
  status: 'active' | 'disabled'
  disabled_reason?: string | null
}

const props = defineProps<{
  data: RagNodeData
}>()

const TYPE_STYLES: Record<string, { fill: string; stroke: string; text: string }> = {
  start:        { fill: '#f8fafc', stroke: '#94a3b8', text: '#334155' },
  end:          { fill: '#ede9fe', stroke: '#8b5cf6', text: '#5b21b6' },
  config:       { fill: '#eef2ff', stroke: '#818cf8', text: '#3730a3' },
  intent:       { fill: '#fff7ed', stroke: '#fb923c', text: '#c2410c' },
  gate:         { fill: '#fff7ed', stroke: '#f97316', text: '#9a3412' },
  preload:      { fill: '#fdf4ff', stroke: '#d946ef', text: '#86198f' },
  memory:       { fill: '#f5f3ff', stroke: '#a78bfa', text: '#6d28d9' },
  rewrite:      { fill: '#ecfeff', stroke: '#2dd4bf', text: '#0f766e' },
  expand:       { fill: '#ecfeff', stroke: '#0891b2', text: '#0e7490' },
  vector:       { fill: '#e0f2fe', stroke: '#06b6d4', text: '#0e7490' },
  bm25:         { fill: '#eef2ff', stroke: '#6366f1', text: '#4338ca' },
  merge:        { fill: '#f3f4ff', stroke: '#8b5cf6', text: '#5b21b6' },
  rerank:       { fill: '#ecfdf3', stroke: '#10b981', text: '#065f46' },
  topk:         { fill: '#fffbeb', stroke: '#f59e0b', text: '#92400e' },
  inject:       { fill: '#f0f9ff', stroke: '#0ea5e9', text: '#0369a1' },
  grade:        { fill: '#fffbeb', stroke: '#f59e0b', text: '#92400e' },
  crag:         { fill: '#fff1f2', stroke: '#f87171', text: '#991b1b' },
  cragrewrite:  { fill: '#ffe4e6', stroke: '#f43f5e', text: '#881337' },
  compress:     { fill: '#f5f3ff', stroke: '#7c3aed', text: '#4c1d95' },
  generate:     { fill: '#f0fdf4', stroke: '#4ade80', text: '#166534' },
  early:        { fill: '#fef2f2', stroke: '#ef4444', text: '#991b1b' },
}

const nodeStyle = computed(() => TYPE_STYLES[props.data.kind] || TYPE_STYLES.config)
const isTerminal = computed(() => props.data.kind === 'start' || props.data.kind === 'end')

const nodeStyleVars = computed(() => ({
  '--node-fill': nodeStyle.value.fill,
  '--node-stroke': nodeStyle.value.stroke,
  '--node-text': nodeStyle.value.text,
}))
</script>

<style scoped>
.rag-node {
  width: 280px;
  min-height: 68px;
  padding: 10px 16px;
  background: var(--node-fill);
  border: 1.5px solid var(--node-stroke);
  border-radius: 10px;
  color: var(--node-text);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, sans-serif;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  transition: box-shadow 0.15s;
}

.rag-node:hover {
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
}

.rag-node--terminal {
  border-radius: 34px;
  align-items: center;
  text-align: center;
}

.rag-node--disabled {
  background: #f1f5f9 !important;
  border-color: #cbd5e1 !important;
  color: #94a3b8 !important;
  border-style: dashed;
}

.rag-node__label {
  font-weight: 600;
  font-size: 14px;
  line-height: 1.3;
}

.rag-node__subtitle {
  font-size: 11px;
  color: #64748b;
  font-weight: 400;
  line-height: 1.3;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-all;
}

.rag-node--disabled .rag-node__subtitle {
  color: #94a3b8;
}

.rag-node__reason {
  font-size: 10px;
  color: #94a3b8;
  line-height: 1.2;
}

.rag-handle {
  width: 7px;
  height: 7px;
  background: #94a3b8;
  border: 1.5px solid #fff;
}
</style>
