<template>
  <div
    class="rag-node"
    :class="{
      'rag-node--terminal': isTerminal,
      'rag-node--disabled': data.status === 'disabled',
    }"
    :style="nodeStyleVars"
  >
    <!-- Target Handles (输入端连接点) -->
    <Handle type="target" :position="Position.Left" id="t-left" class="rag-handle" />
    <Handle type="target" :position="Position.Right" id="t-right" class="rag-handle" />
    <Handle type="target" :position="Position.Top" id="t-top" class="rag-handle" />
    <Handle type="target" :position="Position.Bottom" id="t-bottom" class="rag-handle" />

    <!-- Source Handles (输出端连接点) -->
    <Handle type="source" :position="Position.Left" id="s-left" class="rag-handle" />
    <Handle type="source" :position="Position.Right" id="s-right" class="rag-handle" />
    <Handle type="source" :position="Position.Top" id="s-top" class="rag-handle" />
    <Handle type="source" :position="Position.Bottom" id="s-bottom" class="rag-handle" />

    <!-- Left Accent Line (非终端节点展示，用于标示大阶段) -->
    <div v-if="!isTerminal" class="rag-node__accent" />

    <!-- Content Container -->
    <div class="rag-node__content flex flex-col justify-between h-full w-full">
      <!-- Top Line: Icon + Label + Status Badge -->
      <div class="flex items-center justify-between w-full min-w-0 gap-1.5">
        <div class="flex items-center gap-1.5 min-w-0">
          <component :is="nodeIcon" v-if="!isTerminal" class="w-4 h-4 flex-shrink-0 opacity-90" />
          <span class="rag-node__label truncate">{{ data.label }}</span>
        </div>
        
        <span
          v-if="data.milestone"
          class="rag-node__status-badge shrink-0"
          title="该检索路径尚未上线（可见但不可用）"
        >开发中·{{ data.milestone }}</span>
        <span v-if="isDisabled" class="rag-node__reason shrink-0">未启用</span>
        <span
          v-else-if="parsedMetadata?.statusHint"
          class="rag-node__status-badge shrink-0"
        >
          {{ parsedMetadata.statusHint }}
        </span>
      </div>

      <!-- Bottom Line: Structured Metadata Badges -->
      <div
        v-if="!isDisabled && parsedMetadata && (parsedMetadata.models.length || parsedMetadata.params.length)"
        class="rag-node__meta"
      >
        <span
          v-for="model in parsedMetadata.models"
          :key="model"
          class="rag-badge rag-badge--model"
          :title="model"
        >
          <svg class="w-2.5 h-2.5 opacity-60 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" />
          </svg>
          {{ model.split('/').pop() }}
        </span>

        <span
          v-for="param in parsedMetadata.params"
          :key="param"
          class="rag-badge rag-badge--param"
          :title="param"
        >
          {{ param }}
        </span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import { 
  User, Settings, Cpu, Brain, Search, Database,
  Sparkles, Sliders, CheckCircle2, AlertCircle, Activity,
  Globe, Network
} from 'lucide-vue-next'

interface RagNodeData {
  kind: string
  label: string
  subtitle?: string | null
  status: 'active' | 'disabled'
  disabled_reason?: string | null
  /** 该路径所属的检索模式（G1a 模式系统下发，旧数据缺省） */
  modes?: string[]
  /** 最早上线里程碑；非空表示路径未上线（前端灰显「开发中」） */
  milestone?: string | null
}

const props = defineProps<{
  data: RagNodeData
}>()

// Node icons mapping based on node kind
const NODE_ICONS: Record<string, any> = {
  start:        User,
  end:          CheckCircle2,
  config:       Settings,
  intent:       Activity,
  gate:         Activity,
  preload:      Brain,
  memory:       Brain,
  rewrite:      Sparkles,
  expand:       Sparkles,
  vector:       Search,
  bm25:         Search,
  graph:        Network,
  merge:        Database,
  conflict:     AlertCircle,
  rerank:       Sliders,
  topk:         Sliders,
  inject:       Database,
  grade:        CheckCircle2,
  crag:         AlertCircle,
  cragrewrite:  Sparkles,
  websearch:    Globe,
  compress:     Cpu,
  generate:     Cpu,
  early:        AlertCircle
}

const nodeIcon = computed(() => NODE_ICONS[props.data.kind] || Settings)

// Parse subtitle text into model, parameters, and status hints
const parsedMetadata = computed(() => {
  const subtitle = props.data.subtitle
  if (!subtitle) return null

  let statusHint = ''
  let cleanSubtitle = subtitle.trim()
  
  // Match trailing parentheses, e.g. (已关闭) or (已由记忆构建执行)
  const parenMatch = cleanSubtitle.match(/\(([^)]+)\)$/)
  if (parenMatch) {
    statusHint = parenMatch[1]
    cleanSubtitle = cleanSubtitle.replace(/\(([^)]+)\)$/, '').trim()
  }

  // Split by bullet dot or comma
  const parts = cleanSubtitle.split(/[·,]/).map(p => p.trim()).filter(Boolean)
  
  const models: string[] = []
  const params: string[] = []
  
  for (const part of parts) {
    if (part.includes('/')) {
      models.push(part)
    } else if (part.includes('=')) {
      params.push(part)
    } else if (part.toLowerCase() === 'rrf') {
      params.push(part)
    } else {
      models.push(part)
    }
  }

  return {
    models,
    params,
    statusHint
  }
})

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
  graph:        { fill: '#ecfdf5', stroke: '#059669', text: '#065f46' },
  merge:        { fill: '#f3f4ff', stroke: '#8b5cf6', text: '#5b21b6' },
  conflict:     { fill: '#fffbeb', stroke: '#d97706', text: '#92400e' },
  rerank:       { fill: '#ecfdf3', stroke: '#10b981', text: '#065f46' },
  topk:         { fill: '#fffbeb', stroke: '#f59e0b', text: '#92400e' },
  inject:       { fill: '#f0f9ff', stroke: '#0ea5e9', text: '#0369a1' },
  grade:        { fill: '#fffbeb', stroke: '#f59e0b', text: '#92400e' },
  crag:         { fill: '#fff1f2', stroke: '#f87171', text: '#991b1b' },
  cragrewrite:  { fill: '#ffe4e6', stroke: '#f43f5e', text: '#881337' },
  websearch:    { fill: '#e0f9ff', stroke: '#0ea5e9', text: '#0369a1' },
  compress:     { fill: '#f5f3ff', stroke: '#7c3aed', text: '#4c1d95' },
  generate:     { fill: '#f0fdf4', stroke: '#4ade80', text: '#166534' },
  early:        { fill: '#fef2f2', stroke: '#ef4444', text: '#991b1b' },
}

const nodeStyle = computed(() => TYPE_STYLES[props.data.kind] || TYPE_STYLES.config)
const isTerminal = computed(() => props.data.kind === 'start' || props.data.kind === 'end')
const isDisabled = computed(() => props.data.status === 'disabled')

const nodeStyleVars = computed(() => ({
  '--node-fill': nodeStyle.value.fill,
  '--node-stroke': nodeStyle.value.stroke,
  '--node-text': nodeStyle.value.text,
}))
</script>

<style scoped>
.rag-node {
  box-sizing: border-box;
  width: 256px;
  height: 92px;
  padding: 8px 12px 8px 16px;
  background: var(--node-fill);
  border: 1.5px solid var(--node-stroke);
  border-radius: 10px;
  color: var(--node-text);
  display: flex;
  position: relative;
  align-items: center;
  font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, sans-serif;
  box-shadow: 0 2px 4px rgba(15, 23, 42, 0.04);
  transition: all 0.15s ease-in-out;
  overflow: hidden;
}

.rag-node:hover {
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
  transform: translateY(-1px);
}

.rag-node__accent {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 4px;
  background-color: var(--node-stroke);
}

.rag-node--terminal {
  border-radius: 46px;
  padding: 8px 16px;
  justify-content: center;
  text-align: center;
}

.rag-node--terminal .rag-node__content {
  align-items: center;
  justify-content: center;
}

.rag-node--disabled {
  background: #f8fafc !important;
  border-color: #cbd5e1 !important;
  color: #64748b !important;
  border-style: dashed !important;
  border-width: 1.5px !important;
}

.rag-node--disabled .rag-node__accent {
  background-color: #cbd5e1 !important;
}

.rag-node__label {
  font-weight: 700;
  font-size: 15px;
  line-height: 1.3;
  letter-spacing: 0.01em;
}

.rag-node__status-badge {
  font-size: 12px;
  font-weight: 700;
  background: rgba(0, 0, 0, 0.06);
  color: inherit;
  padding: 1px 5px;
  border-radius: 4px;
}

.rag-node--disabled .rag-node__reason {
  color: #dc2626 !important;
}

.rag-node__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  width: 100%;
  margin-top: 2px;
  user-select: none;
}

.rag-badge {
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
  max-width: 100%;
  gap: 3px;
  font-size: 12px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  line-height: 1.25;
  color: inherit;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rag-badge--model {
  background: rgba(0, 0, 0, 0.04);
  color: inherit;
  border: 1px solid rgba(0, 0, 0, 0.03);
}

.rag-badge--param {
  background: rgba(255, 255, 255, 0.5);
  color: inherit;
  border: 1px solid rgba(0, 0, 0, 0.04);
  font-family: monospace;
}

.rag-node--disabled .rag-badge {
  background: #f1f5f9 !important;
  color: #94a3b8 !important;
  border-color: #e2e8f0 !important;
}

.rag-node__reason {
  font-size: 13px;
  color: #dc2626;
  font-weight: 700;
  line-height: 1.25;
}

.rag-handle {
  width: 5px;
  height: 5px;
  background: #cbd5e1;
  border: 1.5px solid #fff;
  border-radius: 50%;
  opacity: 0.2;
  transition: all 0.15s ease;
}

.rag-node:hover .rag-handle {
  opacity: 0.8;
  background: var(--node-stroke);
  transform: scale(1.1);
}
</style>
