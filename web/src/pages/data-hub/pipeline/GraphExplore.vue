<template>
  <div class="flex flex-col h-full min-h-0">
    <PageHead
      title="图谱浏览"
      subtitle="实体搜索 · 邻域子图 · 人工纠偏（编辑 / 删除 / 合并联动索引向量）"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <div class="inline-flex items-center rounded-lg border border-gray-200 bg-white p-0.5">
            <button
              type="button"
              class="px-3 py-1.5 rounded-md text-sm font-medium transition-colors"
              :class="hops === 1 ? 'bg-gray-900 text-white shadow-sm' : 'text-gray-500 hover:text-gray-800'"
              @click="setHops(1)"
            >
              1 hop
            </button>
            <button
              type="button"
              class="px-3 py-1.5 rounded-md text-sm font-medium transition-colors"
              :class="hops === 2 ? 'bg-gray-900 text-white shadow-sm' : 'text-gray-500 hover:text-gray-800'"
              @click="setHops(2)"
            >
              2 hop
            </button>
          </div>
          <button
            type="button"
            class="btn flex items-center gap-1.5"
            :disabled="loadingSubgraph"
            title="重新加载当前子图"
            @click="reloadSubgraph"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loadingSubgraph }" />
            <span>刷新子图</span>
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex flex-1 min-h-0 gap-3 px-4 pb-4">
      <!-- 左栏：作用域 + 搜索 + 结果 -->
      <aside class="w-72 shrink-0 min-h-0 flex flex-col gap-3">
        <div class="card p-3 space-y-2.5 shrink-0">
          <label class="block">
            <span class="field-label">图谱作用域（graph_id = 知识库）</span>
            <input
              v-model.trim="graphId"
              class="input mt-1"
              placeholder="如 knowledge_news"
              spellcheck="false"
            />
          </label>
          <div class="relative">
            <Search class="w-4 h-4 text-gray-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model.trim="keyword"
              class="input pl-8 pr-8"
              placeholder="实体名 / 别名关键字"
              @keydown.enter="doSearch"
            />
            <button
              v-if="keyword"
              type="button"
              class="absolute right-1.5 top-1/2 -translate-y-1/2 w-5 h-5 flex items-center justify-center rounded text-gray-400 hover:text-gray-600 hover:bg-gray-100"
              aria-label="清空搜索"
              @click="clearSearch"
            >
              <X class="w-3.5 h-3.5" />
            </button>
          </div>
          <button
            type="button"
            class="btn btn-primary w-full"
            :disabled="!keyword || loadingSearch"
            @click="doSearch"
          >
            <Loader2 v-if="loadingSearch" class="w-4 h-4 animate-spin" />
            <Search v-else class="w-4 h-4" />
            搜索实体
          </button>
        </div>

        <div class="card flex-1 min-h-0 flex flex-col overflow-hidden">
          <div class="flex items-center justify-between px-3 py-2 border-b border-gray-100 shrink-0">
            <span class="text-[11px] font-semibold text-gray-500 uppercase tracking-wide">搜索结果</span>
            <span v-if="results.length" class="text-[11px] text-gray-400 tabular-nums">{{ results.length }} 条</span>
          </div>
          <div class="flex-1 min-h-0 overflow-y-auto p-1.5 space-y-0.5">
            <p v-if="searchError" class="text-xs text-red-500 px-2 py-1.5">{{ searchError }}</p>
            <p v-else-if="!results.length" class="text-xs text-gray-400 px-2 py-1.5 leading-relaxed">
              {{ searched ? '无匹配实体，换个关键字试试' : '输入关键字搜索实体，点击结果加载其邻域子图' }}
            </p>
            <button
              v-for="item in results"
              :key="item.id"
              type="button"
              class="w-full text-left px-2.5 py-2 rounded-lg transition-colors flex items-start gap-2.5"
              :class="item.id === centerId ? 'bg-indigo-50/80 ring-1 ring-inset ring-indigo-100' : 'hover:bg-gray-50'"
              @click="selectCenter(item)"
            >
              <span class="mt-1 w-2.5 h-2.5 rounded-full shrink-0" :style="{ background: typeColor(item.type) }"></span>
              <span class="min-w-0 flex-1">
                <span class="flex items-center gap-1.5">
                  <span class="text-sm font-medium text-gray-800 truncate">{{ item.name }}</span>
                  <span class="px-1.5 py-0.5 rounded text-[10px] bg-gray-100 text-gray-500 shrink-0">{{ item.type || '未知' }}</span>
                </span>
                <span v-if="item.aliases.length" class="block text-[11px] text-gray-400 truncate">别名：{{ item.aliases.join(' / ') }}</span>
              </span>
            </button>
          </div>
        </div>
      </aside>

      <!-- 中央：子图画布 -->
      <section class="flex-1 min-w-0 min-h-0 card flex flex-col overflow-hidden">
        <header class="flex items-center gap-2 px-3 py-2 border-b border-gray-100 shrink-0">
          <h2 class="text-sm font-semibold text-gray-800 truncate">
            {{ centerName ? `「${centerName}」邻域子图` : '邻域子图' }}
          </h2>
          <span v-if="stats" class="text-[11px] text-gray-400 tabular-nums whitespace-nowrap">
            {{ stats.entities }} 实体 · {{ stats.relations }} 关系
          </span>
          <span v-if="subgraphError" class="ml-auto text-xs text-red-500 truncate max-w-[40%]" :title="subgraphError">
            {{ subgraphError }}
          </span>
        </header>

        <div class="flex-1 min-h-0 relative dot-grid">
          <div ref="canvasRef" class="absolute inset-0"></div>

          <!-- 空态 -->
          <div
            v-if="!subgraph && !loadingSubgraph"
            class="absolute inset-0 z-10 flex flex-col items-center justify-center text-center pointer-events-none"
          >
            <div class="w-12 h-12 rounded-2xl bg-gray-100 flex items-center justify-center mb-3">
              <Network class="w-6 h-6 text-gray-400" />
            </div>
            <p class="text-sm font-medium text-gray-600">尚未加载子图</p>
            <p class="text-xs text-gray-400 mt-1 max-w-[260px] leading-relaxed">
              在左侧输入实体关键字搜索，点击结果即可加载该实体的 1~2 跳邻域子图
            </p>
          </div>

          <!-- 加载遮罩 -->
          <div
            v-if="loadingSubgraph"
            class="absolute inset-0 z-20 flex items-center justify-center bg-white/50 backdrop-blur-[1px]"
          >
            <Loader2 class="w-6 h-6 text-indigo-500 animate-spin" />
          </div>

          <!-- 悬浮控制 -->
          <div class="absolute top-3 right-3 z-20 flex flex-col gap-0.5 rounded-lg border border-gray-200 bg-white/95 shadow-sm p-1">
            <button type="button" class="ctrl-btn" title="适应视图" aria-label="适应视图" @click="fitView">
              <Maximize2 class="w-4 h-4" />
            </button>
            <button type="button" class="ctrl-btn" title="放大" aria-label="放大" @click="zoomBy(1.25)">
              <Plus class="w-4 h-4" />
            </button>
            <button type="button" class="ctrl-btn" title="缩小" aria-label="缩小" @click="zoomBy(0.8)">
              <Minus class="w-4 h-4" />
            </button>
            <div class="h-px bg-gray-100 my-0.5 mx-1"></div>
            <button
              type="button"
              class="ctrl-btn"
              :class="{ 'is-active': labelsVisible }"
              :title="labelsVisible ? '隐藏标签' : '显示标签'"
              aria-label="切换标签显示"
              @click="toggleLabels"
            >
              <Type class="w-4 h-4" />
            </button>
            <button type="button" class="ctrl-btn" title="重新布局" aria-label="重新布局" @click="runLayout">
              <Shuffle class="w-4 h-4" />
            </button>
          </div>

          <!-- 图例 -->
          <div
            v-if="legend.length"
            class="absolute bottom-3 left-3 z-20 w-52 max-w-[calc(100%-1.5rem)] rounded-lg border border-gray-200 bg-white/95 shadow-sm p-2.5"
          >
            <p class="text-[11px] font-semibold text-gray-500 uppercase tracking-wide mb-1.5">实体类型</p>
            <div class="space-y-0.5 max-h-44 overflow-y-auto pr-1">
              <button
                v-for="l in legend"
                :key="l.type"
                type="button"
                class="flex items-center gap-2 w-full rounded-md px-1.5 py-1 hover:bg-gray-50 transition-colors"
                :class="{ 'opacity-45': l.hidden }"
                :title="`点击${l.hidden ? '显示' : '隐藏'}「${l.type}」类型`"
                @click="toggleType(l.type)"
              >
                <span class="w-2.5 h-2.5 rounded-full shrink-0 ring-1 ring-inset ring-black/5" :style="{ background: l.color }"></span>
                <span class="text-xs text-gray-700 truncate flex-1 text-left">{{ l.type }}</span>
                <span class="text-[11px] text-gray-400 tabular-nums">{{ l.count }}</span>
              </button>
            </div>
          </div>

          <!-- 悬浮提示 -->
          <div
            v-if="tooltip.visible"
            class="fixed z-[200] pointer-events-none w-60 rounded-lg border border-gray-200 bg-white shadow-lg px-3 py-2.5"
            :style="{ left: tooltip.x + 'px', top: tooltip.y + 'px' }"
          >
            <div v-if="tooltip.kind === 'node'" class="space-y-1">
              <div class="flex items-center gap-1.5">
                <span class="w-2 h-2 rounded-full shrink-0" :style="{ background: tooltip.color }"></span>
                <span class="text-xs font-semibold text-gray-800 truncate">{{ tooltip.title }}</span>
              </div>
              <div class="flex items-center gap-2 text-[11px] text-gray-400">
                <span v-if="tooltip.type" class="px-1.5 py-0.5 rounded bg-gray-100 text-gray-500">{{ tooltip.type }}</span>
                <span v-if="tooltip.meta">{{ tooltip.meta }}</span>
              </div>
              <p v-if="tooltip.desc" class="text-[11px] text-gray-500 leading-relaxed line-clamp-3">{{ tooltip.desc }}</p>
            </div>
            <div v-else class="space-y-0.5">
              <span class="text-xs font-semibold text-indigo-600">{{ tooltip.title }}</span>
              <p class="text-[11px] text-gray-500 truncate">{{ tooltip.meta }}</p>
            </div>
          </div>
        </div>

        <p class="text-[11px] text-gray-400 px-3 py-1.5 shrink-0 border-t border-gray-100">
          点选节点查看 / 编辑实体 · 点选边删除关系 · 悬停聚焦邻域 · 拖拽平移 · 滚轮缩放
        </p>
      </section>

      <!-- 右栏：纠偏面板 -->
      <aside class="w-80 shrink-0 min-h-0 flex flex-col">
        <div class="card h-full flex flex-col overflow-hidden">
          <template v-if="panel === 'entity' && detail">
            <header class="px-4 py-3 border-b border-gray-100 shrink-0">
              <div class="flex items-center gap-2">
                <span class="w-2.5 h-2.5 rounded-full shrink-0" :style="{ background: typeColor(detail.type) }"></span>
                <span class="text-[11px] font-semibold uppercase tracking-wide text-gray-500">{{ detail.type || '未知' }}</span>
                <span class="ml-auto font-mono text-[10px] text-gray-300" :title="detail.id">{{ shortId(detail.id) }}</span>
              </div>
              <h3 class="mt-1.5 text-base font-semibold text-gray-900 leading-snug break-all">{{ detail.name }}</h3>
              <div class="mt-2 flex items-center gap-3 text-[11px] text-gray-400">
                <span class="inline-flex items-center gap-1"><Link2 class="w-3 h-3" /> {{ detail.edges.length }} 关联边</span>
                <span class="inline-flex items-center gap-1"><FileText class="w-3 h-3" /> {{ detail.sources.length }} 溯源</span>
              </div>
              <div v-if="detail.aliases.length" class="mt-2 flex flex-wrap gap-1">
                <span v-for="a in detail.aliases" :key="a" class="chip">{{ a }}</span>
              </div>
            </header>

            <div class="flex-1 min-h-0 overflow-y-auto px-4 py-3 space-y-3">
              <div class="space-y-2">
                <label class="block">
                  <span class="field-label">名称</span>
                  <input v-model.trim="form.name" class="input mt-1" spellcheck="false" />
                </label>
                <label class="block">
                  <span class="field-label">类型</span>
                  <input v-model.trim="form.type" class="input mt-1" spellcheck="false" />
                </label>
                <label class="block">
                  <span class="field-label">别名（逗号分隔）</span>
                  <input v-model="form.aliasesText" class="input mt-1" spellcheck="false" />
                </label>
                <label class="block">
                  <span class="field-label">描述</span>
                  <textarea v-model="form.description" rows="3" class="textarea mt-1 resize-none"></textarea>
                </label>
              </div>

              <div class="flex gap-2">
                <button type="button" class="btn btn-primary flex-1" :disabled="saving" @click="saveEntity">
                  保存修改
                </button>
                <button
                  type="button"
                  class="btn btn-danger"
                  :disabled="saving"
                  title="删除该实体（级联关联边）"
                  aria-label="删除实体"
                  @click="removeEntity"
                >
                  <Trash2 class="w-4 h-4" />
                </button>
              </div>

              <div class="border-t border-gray-100 pt-3">
                <p class="field-label mb-1.5 flex items-center gap-1.5">
                  <GitMerge class="w-3 h-3" /> 合并到该实体
                </p>
                <div class="flex gap-2">
                  <input
                    v-model.trim="mergeTargetId"
                    class="input flex-1"
                    placeholder="被并实体 id"
                    spellcheck="false"
                  />
                  <button type="button" class="btn" :disabled="!mergeTargetId || saving" @click="mergeInto">
                    合并
                  </button>
                </div>
              </div>

              <div class="border-t border-gray-100 pt-3">
                <p class="field-label mb-1.5">关联边（{{ detail.edges.length }}）</p>
                <div class="space-y-0.5">
                  <div
                    v-for="edge in detail.edges"
                    :key="edge.id"
                    class="group flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-gray-50"
                  >
                    <span class="px-1.5 py-0.5 rounded text-[10px] bg-indigo-50 text-indigo-600 shrink-0">{{ edge.type }}</span>
                    <span class="text-xs text-gray-600 truncate flex-1 min-w-0">{{ edge.from_name }} → {{ edge.to_name }}</span>
                    <button
                      type="button"
                      class="opacity-0 group-hover:opacity-100 text-red-400 hover:text-red-600 transition-opacity shrink-0"
                      title="删除该关系"
                      aria-label="删除该关系"
                      @click="removeEdge(edge)"
                    >
                      <Trash2 class="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <p v-if="!detail.edges.length" class="text-xs text-gray-300 px-2 py-1">无关联边</p>
                </div>
              </div>

              <div v-if="detail.sources.length" class="border-t border-gray-100 pt-3">
                <p class="field-label mb-1.5 flex items-center gap-1.5">
                  <FileText class="w-3 h-3" /> 溯源（{{ detail.sources.length }}）
                </p>
                <div class="space-y-1.5">
                  <div
                    v-for="(s, i) in detail.sources.slice(0, 6)"
                    :key="i"
                    class="rounded-md border border-gray-100 bg-gray-50/60 px-2 py-1.5"
                  >
                    <p class="font-mono text-[10px] text-gray-400 truncate">{{ s.doc_id }} / {{ s.chunk_id }}</p>
                    <p v-if="s.quote" class="text-[11px] text-gray-500 mt-0.5 leading-relaxed line-clamp-2">{{ s.quote }}</p>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <template v-else>
            <div class="flex-1 flex flex-col items-center justify-center text-center px-6 py-10">
              <div class="w-12 h-12 rounded-2xl bg-gray-100 flex items-center justify-center mb-3">
                <Tag class="w-6 h-6 text-gray-400" />
              </div>
              <h3 class="text-sm font-semibold text-gray-700">纠偏面板</h3>
              <p class="text-xs text-gray-400 leading-relaxed mt-1.5 max-w-[230px]">
                点选画布节点或左侧实体进入纠偏：编辑名称 / 类型 / 别名 / 描述，删除、合并实体，删除关系。纠偏会联动同步图检索索引向量。
              </p>
            </div>
          </template>

          <p
            v-if="panelMessage"
            class="m-3 text-xs rounded-md px-2.5 py-2 shrink-0"
            :class="panelOk ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-600'"
          >
            {{ panelMessage }}
          </p>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import cytoscape, { type Core, type ElementDefinition, type EventObject } from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {
  FileText,
  GitMerge,
  Link2,
  Loader2,
  Maximize2,
  Minus,
  Network,
  Plus,
  RefreshCw,
  Search,
  Shuffle,
  Tag,
  Trash2,
  Type,
  X,
} from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

import {
  deleteGraphEntity,
  deleteGraphRelation,
  editGraphEntity,
  getGraphEntityDetail,
  getGraphSubgraph,
  mergeGraphEntity,
  searchGraphEntities,
  type GraphEdgeBrief,
  type GraphEntity,
  type GraphEntityDetail,
  type GraphSubgraph,
} from '@/services/pipeline/graphDataApi'

cytoscape.use(fcose)

const GRAPH_ID_KEY = 'graph-explore:graph-id'

const graphId = ref(localStorage.getItem(GRAPH_ID_KEY) || 'knowledge_news')
const keyword = ref('')
const hops = ref(1)

const loadingSearch = ref(false)
const loadingSubgraph = ref(false)
const searchError = ref('')
const subgraphError = ref('')
const searched = ref(false)
const results = ref<GraphEntity[]>([])

const centerId = ref('')
const centerName = ref('')
const subgraph = ref<GraphSubgraph | null>(null)

const panel = ref<'entity' | 'empty'>('empty')
const detail = ref<GraphEntityDetail | null>(null)
const form = reactive({ name: '', type: '', aliasesText: '', description: '' })
const mergeTargetId = ref('')
const saving = ref(false)
const panelMessage = ref('')
const panelOk = ref(false)

const canvasRef = ref<HTMLDivElement | null>(null)
let cy: Core | null = null

const selectedId = ref('')
const selectedEdgeId = ref('')
const labelsVisible = ref(true)
const hiddenTypes = ref<Set<string>>(new Set())
const tooltip = ref<{
  visible: boolean
  x: number
  y: number
  kind: 'node' | 'edge'
  title: string
  type?: string
  color?: string
  meta?: string
  desc?: string
}>({ visible: false, x: 0, y: 0, kind: 'node', title: '' })

/* ------------------------------------------------------------------ */
/* 类型配色：已知类型固定映射，其余类型确定性哈希到调色板               */
/* ------------------------------------------------------------------ */
const KNOWN_TYPE_COLORS: Record<string, string> = {
  人物: '#6366f1', // indigo-500
  组织: '#0ea5e9', // sky-500
  机构: '#0ea5e9',
  事件: '#f59e0b', // amber-500
  地点: '#10b981', // emerald-500
  政策: '#ec4899', // pink-500
  时间: '#8b5cf6', // violet-500
  产品: '#14b8a6', // teal-500
  概念: '#f97316', // orange-500
}

const TYPE_PALETTE = [
  '#6366f1',
  '#0ea5e9',
  '#10b981',
  '#f59e0b',
  '#ef4444',
  '#8b5cf6',
  '#ec4899',
  '#14b8a6',
  '#f97316',
  '#84cc16',
  '#06b6d4',
  '#a855f7',
]

function typeColor(type: string): string {
  const key = type || ''
  if (KNOWN_TYPE_COLORS[key]) return KNOWN_TYPE_COLORS[key]
  if (!key) return '#94a3b8'
  let hash = 0
  for (const ch of key) hash = (hash * 31 + (ch.codePointAt(0) ?? 0)) >>> 0
  return TYPE_PALETTE[hash % TYPE_PALETTE.length]
}

function sizeFor(deg: number): number {
  if (!deg) return 22
  return Math.min(48, 22 + Math.sqrt(deg) * 6)
}

function shortId(id: string): string {
  return id.length > 10 ? `${id.slice(0, 8)}…` : id
}

function truncate(text: string, n: number): string {
  return text.length > n ? `${text.slice(0, n)}…` : text
}

/* ------------------------------------------------------------------ */
/* 派生状态                                                             */
/* ------------------------------------------------------------------ */
const stats = computed(() => {
  if (!subgraph.value) return null
  const types = new Map<string, number>()
  for (const e of subgraph.value.entities) {
    const t = e.type || '未知'
    types.set(t, (types.get(t) ?? 0) + 1)
  }
  return {
    entities: subgraph.value.entities.length,
    relations: subgraph.value.relations.length,
    types,
  }
})

const legend = computed(() => {
  if (!stats.value) return []
  return [...stats.value.types.entries()]
    .map(([type, count]) => ({
      type,
      count,
      color: typeColor(type),
      hidden: hiddenTypes.value.has(type),
    }))
    .sort((a, b) => b.count - a.count)
})

watch(graphId, (value) => {
  localStorage.setItem(GRAPH_ID_KEY, value)
})

onMounted(() => {
  renderCanvas()
})

onBeforeUnmount(() => {
  cy?.destroy()
  cy = null
})

/* ------------------------------------------------------------------ */
/* 数据加载                                                             */
/* ------------------------------------------------------------------ */
function clearSearch() {
  keyword.value = ''
  results.value = []
  searched.value = false
  searchError.value = ''
}

async function doSearch() {
  if (!keyword.value) return
  loadingSearch.value = true
  searchError.value = ''
  searched.value = true
  try {
    results.value = await searchGraphEntities({ graph_id: graphId.value, q: keyword.value })
  } catch (error) {
    searchError.value = error instanceof Error ? error.message : '实体搜索失败'
    results.value = []
  } finally {
    loadingSearch.value = false
  }
}

async function selectCenter(entity: GraphEntity) {
  centerId.value = entity.id
  centerName.value = entity.name
  await reloadSubgraph()
}

function setHops(value: number) {
  if (hops.value === value) return
  hops.value = value
  if (centerId.value) reloadSubgraph()
}

async function reloadSubgraph() {
  if (!centerId.value) return
  loadingSubgraph.value = true
  subgraphError.value = ''
  hiddenTypes.value = new Set()
  try {
    subgraph.value = await getGraphSubgraph({
      graph_id: graphId.value,
      entity_id: centerId.value,
      hops: hops.value,
    })
    renderCanvas()
    applyNodeSelection(centerId.value)
    await openEntityPanel(centerId.value)
  } catch (error) {
    subgraphError.value = error instanceof Error ? error.message : '查询子图失败'
  } finally {
    loadingSubgraph.value = false
  }
}

/* ------------------------------------------------------------------ */
/* 画布渲染                                                             */
/* ------------------------------------------------------------------ */
function renderCanvas() {
  if (!canvasRef.value) return
  const elements: ElementDefinition[] = []
  const deg = new Map<string, number>()

  if (subgraph.value) {
    for (const r of subgraph.value.relations) {
      deg.set(r.from_entity_id, (deg.get(r.from_entity_id) ?? 0) + 1)
      deg.set(r.to_entity_id, (deg.get(r.to_entity_id) ?? 0) + 1)
    }
    for (const e of subgraph.value.entities) {
      elements.push({
        data: {
          id: e.id,
          label: e.name,
          type: e.type || '未知',
          deg: deg.get(e.id) ?? 0,
          color: typeColor(e.type),
        },
        classes: e.id === centerId.value ? 'center' : undefined,
      })
    }
    for (const r of subgraph.value.relations) {
      elements.push({
        data: {
          id: r.id,
          source: r.from_entity_id,
          target: r.to_entity_id,
          label: r.type,
        },
      })
    }
  }

  cy?.destroy()
  cy = cytoscape({
    container: canvasRef.value,
    elements,
    style: [
      {
        selector: 'node',
        style: {
          'background-color': (ele: cytoscape.NodeSingular) => String(ele.data('color')),
          'border-width': 2,
          'border-color': '#ffffff',
          width: (ele: cytoscape.NodeSingular) => sizeFor(Number(ele.data('deg'))),
          height: (ele: cytoscape.NodeSingular) => sizeFor(Number(ele.data('deg'))),
          label: 'data(label)',
          'font-size': 11,
          'font-weight': 500,
          color: '#525252',
          'text-valign': 'bottom',
          'text-margin-y': 5,
          'text-wrap': 'ellipsis',
          'text-max-width': '120px',
          'text-background-color': '#ffffff',
          'text-background-opacity': 0.9,
          'text-background-padding': '2px',
          'text-background-shape': 'roundrectangle',
          'min-zoomed-font-size': 7,
          'shadow-color': 'rgba(15, 23, 42, 0.12)',
          'shadow-blur': 6,
          'shadow-offset-y': 2,
          'overlay-opacity': 0,
          'transition-property': 'opacity, width, height, border-width',
          'transition-duration': 120,
        } as cytoscape.Css.Node,
      },
      {
        selector: 'node.center',
        style: {
          'border-width': 3,
          'border-color': '#111827',
          'font-size': 13,
          'font-weight': 700,
          color: '#111827',
          'text-margin-y': 8,
          'shadow-color': 'rgba(15, 23, 42, 0.22)',
          'shadow-blur': 16,
          width: 48,
          height: 48,
        } as cytoscape.Css.Node,
      },
      {
        selector: 'node.selected',
        style: {
          'border-width': 3,
          'border-color': '#4f46e5',
          'shadow-color': 'rgba(79, 70, 229, 0.35)',
          'shadow-blur': 18,
          'z-index': 30,
        } as cytoscape.Css.Node,
      },
      { selector: 'node.dim', style: { opacity: 0.12 } },
      { selector: 'node.focus', style: { 'z-index': 20 } },
      {
        selector: 'node.nolabels',
        style: { 'text-opacity': 0, 'text-background-opacity': 0 },
      },
      {
        selector: 'edge',
        style: {
          width: 1.3,
          'line-color': '#cbd5e1',
          'target-arrow-color': '#cbd5e1',
          'target-arrow-shape': 'triangle',
          'arrow-scale': 0.7,
          'curve-style': 'bezier',
          label: 'data(label)',
          'font-size': 9,
          color: '#64748b',
          'text-background-color': '#ffffff',
          'text-background-opacity': 1,
          'text-background-padding': '2px',
          'text-background-shape': 'roundrectangle',
          'text-opacity': 0,
          'overlay-opacity': 0,
          'transition-property': 'opacity, line-color, width',
          'transition-duration': 120,
        },
      },
      {
        selector: 'edge.edge-hover, edge.selected',
        style: {
          'line-color': '#64748b',
          'target-arrow-color': '#64748b',
          width: 2,
          'text-opacity': 1,
          'z-index': 20,
        },
      },
      { selector: 'edge.dim', style: { opacity: 0.05 } },
      {
        selector: 'edge.focus',
        style: {
          'line-color': '#334155',
          'target-arrow-color': '#334155',
          width: 1.6,
          opacity: 1,
        },
      },
    ],
    wheelSensitivity: 0.18,
    minZoom: 0.15,
    maxZoom: 3,
  })

  bindEvents()
  runLayout()
}

function bindEvents() {
  if (!cy) return
  cy.on('tap', 'node', (event: EventObject) => {
    const id = event.target.id()
    applyNodeSelection(id)
    openEntityPanel(id)
  })
  cy.on('tap', 'edge', (event: EventObject) => {
    const id = event.target.id()
    applyEdgeSelection(id)
    const edge = subgraph.value?.relations.find((r) => r.id === id)
    if (edge) openEntityPanel(edge.from_entity_id, edge)
  })
  cy.on('tap', (event: EventObject) => {
    if (event.target === cy) {
      selectedId.value = ''
      selectedEdgeId.value = ''
      cy?.nodes().removeClass('selected')
      cy?.edges().removeClass('selected')
      clearFocus()
    }
  })
  cy.on('mouseover', 'node', (event: EventObject) => {
    showNodeTooltip(event.target, event.originalEvent as MouseEvent)
    focusNeighborhood(event.target.id())
  })
  cy.on('mouseout', 'node', () => {
    hideTooltip()
    restoreFocus()
  })
  cy.on('mouseover', 'edge', (event: EventObject) => {
    event.target.addClass('edge-hover')
    showEdgeTooltip(event.target, event.originalEvent as MouseEvent)
  })
  cy.on('mouseout', 'edge', (event: EventObject) => {
    event.target.removeClass('edge-hover')
    hideTooltip()
  })
}

function runLayout() {
  if (!cy || cy.elements().empty()) return
  const layout = cy.layout({
    name: 'fcose',
    quality: 'default',
    animate: true,
    animationDuration: 400,
    animationEasing: 'ease-out',
    randomize: true,
    nodeSeparation: 80,
    idealEdgeLength: 90,
    nodeRepulsion: 8000,
    gravity: 0.2,
    numIter: 600,
    tile: true,
    uniformNodeDimensions: false,
    padding: 56,
  } as never)
  layout.one('layoutstop', () => {
    if (!cy) return
    cy.fit(undefined, 56)
    applyLabelVisibility()
    applyTypeVisibility()
  })
  layout.run()
}

/* ------------------------------------------------------------------ */
/* 焦点 / 选中高亮                                                      */
/* ------------------------------------------------------------------ */
function clearFocus() {
  if (!cy) return
  cy.elements().removeClass('dim focus')
}

function focusNeighborhood(id: string) {
  if (!cy) return
  clearFocus()
  const target = cy.getElementById(id)
  if (target.empty()) return
  const nb = target.closedNeighborhood()
  cy.elements().difference(nb).addClass('dim')
  nb.addClass('focus')
}

function focusEdgeEndpoints(id: string) {
  if (!cy) return
  clearFocus()
  const edge = cy.getElementById(id)
  if (edge.empty()) return
  const nb = edge.connectedNodes().closedNeighborhood()
  cy.elements().difference(nb).addClass('dim')
  nb.addClass('focus')
}

function restoreFocus() {
  if (selectedEdgeId.value) focusEdgeEndpoints(selectedEdgeId.value)
  else if (selectedId.value) focusNeighborhood(selectedId.value)
  else clearFocus()
}

function applyNodeSelection(id: string) {
  selectedId.value = id
  selectedEdgeId.value = ''
  if (!cy) return
  cy.nodes().removeClass('selected')
  cy.edges().removeClass('selected')
  const target = cy.getElementById(id)
  if (!target.empty()) target.addClass('selected')
  focusNeighborhood(id)
}

function applyEdgeSelection(id: string) {
  selectedId.value = ''
  selectedEdgeId.value = id
  if (!cy) return
  cy.nodes().removeClass('selected')
  cy.edges().removeClass('selected')
  const edge = cy.getElementById(id)
  if (!edge.empty()) edge.addClass('selected')
  focusEdgeEndpoints(id)
}

/* ------------------------------------------------------------------ */
/* 画布控制                                                             */
/* ------------------------------------------------------------------ */
function fitView() {
  if (!cy || cy.elements().empty()) return
  cy.animate({ fit: { eles: cy.elements(), padding: 56 } }, { duration: 240 })
}

function zoomBy(factor: number) {
  if (!cy) return
  const level = Math.min(3, Math.max(0.15, cy.zoom() * factor))
  cy.animate(
    { zoom: { level, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } } },
    { duration: 160 },
  )
}

function toggleLabels() {
  labelsVisible.value = !labelsVisible.value
  applyLabelVisibility()
}

function applyLabelVisibility() {
  if (!cy) return
  cy.nodes().toggleClass('nolabels', !labelsVisible.value)
}

function toggleType(type: string) {
  const next = new Set(hiddenTypes.value)
  if (next.has(type)) next.delete(type)
  else next.add(type)
  hiddenTypes.value = next
  applyTypeVisibility()
}

function applyTypeVisibility() {
  if (!cy) return
  cy.nodes().forEach((node) => {
    const t = String(node.data('type') ?? '未知')
    node.style('display', hiddenTypes.value.has(t) ? 'none' : 'element')
  })
  cy.edges().forEach((edge) => {
    const source = String(edge.source().data('type') ?? '未知')
    const target = String(edge.target().data('type') ?? '未知')
    edge.style('display', hiddenTypes.value.has(source) || hiddenTypes.value.has(target) ? 'none' : 'element')
  })
}

/* ------------------------------------------------------------------ */
/* 悬浮提示                                                             */
/* ------------------------------------------------------------------ */
function showNodeTooltip(ele: cytoscape.NodeSingular, event: MouseEvent) {
  const id = ele.id()
  const entity = subgraph.value?.entities.find((e) => e.id === id)
  const deg = Number(ele.data('deg'))
  const pos = tooltipPosition(event)
  tooltip.value = {
    visible: true,
    x: pos.x,
    y: pos.y,
    kind: 'node',
    title: entity?.name ?? id,
    type: entity?.type,
    color: String(ele.data('color')),
    meta: `关联 ${deg} 条关系`,
    desc: entity?.description ? truncate(entity.description, 140) : '',
  }
}

function showEdgeTooltip(ele: cytoscape.EdgeSingular, event: MouseEvent) {
  const id = ele.id()
  const rel = subgraph.value?.relations.find((r) => r.id === id)
  const pos = tooltipPosition(event)
  tooltip.value = {
    visible: true,
    x: pos.x,
    y: pos.y,
    kind: 'edge',
    title: rel?.type ?? '',
    meta: rel ? `${rel.from_name} → ${rel.to_name}` : '',
  }
}

function hideTooltip() {
  tooltip.value = { ...tooltip.value, visible: false }
}

function tooltipPosition(event: MouseEvent): { x: number; y: number } {
  const pad = 16
  let x = event.clientX + pad
  let y = event.clientY + pad
  if (x + 260 > window.innerWidth) x = event.clientX - 260 - pad
  if (y + 180 > window.innerHeight) y = event.clientY - 180 - pad
  return { x: Math.max(8, x), y: Math.max(8, y) }
}

/* ------------------------------------------------------------------ */
/* 纠偏面板                                                             */
/* ------------------------------------------------------------------ */
async function openEntityPanel(entityId: string, focusEdge?: GraphEdgeBrief) {
  try {
    detail.value = await getGraphEntityDetail(entityId, graphId.value)
    panel.value = 'entity'
    form.name = detail.value.name
    form.type = detail.value.type
    form.aliasesText = detail.value.aliases.join(', ')
    form.description = detail.value.description
    mergeTargetId.value = ''
    panelMessage.value = focusEdge
      ? `选中关系：${focusEdge.from_name} -[${focusEdge.type}]-> ${focusEdge.to_name}（在关联边列表中悬停删除）`
      : ''
    panelOk.value = true
  } catch (error) {
    showPanelMessage(error, '查询实体详情失败')
  }
}

function showPanelMessage(error: unknown, fallback: string) {
  panelOk.value = false
  panelMessage.value = error instanceof Error ? error.message : fallback
}

async function saveEntity() {
  if (!detail.value || !form.name) return
  saving.value = true
  try {
    await editGraphEntity(detail.value.id, graphId.value, {
      name: form.name,
      type: form.type,
      aliases: form.aliasesText.split(/[,，]/).map((a: string) => a.trim()).filter(Boolean),
      description: form.description,
    })
    showOk('已保存（索引向量已联动更新）')
    await reloadSubgraph()
  } catch (error) {
    showPanelMessage(error, '保存失败')
  } finally {
    saving.value = false
  }
}

async function removeEntity() {
  if (!detail.value || !window.confirm(`确认删除实体「${detail.value.name}」？其全部关联边将级联删除。`)) return
  saving.value = true
  try {
    const result = await deleteGraphEntity(detail.value.id, graphId.value)
    showOk(`已删除实体（级联 ${result.deleted_edges} 条关系）`)
    detail.value = null
    panel.value = 'empty'
    centerId.value = ''
    centerName.value = ''
    subgraph.value = null
    selectedId.value = ''
    selectedEdgeId.value = ''
    renderCanvas()
  } catch (error) {
    showPanelMessage(error, '删除失败')
  } finally {
    saving.value = false
  }
}

async function removeEdge(edge: GraphEdgeBrief) {
  if (!window.confirm(`确认删除关系「${edge.from_name} -[${edge.type}]-> ${edge.to_name}」？`)) return
  saving.value = true
  try {
    await deleteGraphRelation(edge.id, graphId.value)
    showOk('已删除关系（索引向量已联动更新）')
    await reloadSubgraph()
  } catch (error) {
    showPanelMessage(error, '删除关系失败')
  } finally {
    saving.value = false
  }
}

async function mergeInto() {
  if (!detail.value || !mergeTargetId.value) return
  if (!window.confirm(`确认把实体「${mergeTargetId.value}」并入「${detail.value.name}」？被并实体的别名与溯源将并入，其关联边将重挂，重挂后两端同点的边会被丢弃。`)) return
  saving.value = true
  try {
    await mergeGraphEntity(detail.value.id, mergeTargetId.value, graphId.value)
    showOk('已合并（别名并集 + 边重挂 + 索引向量联动）')
    mergeTargetId.value = ''
    await reloadSubgraph()
  } catch (error) {
    showPanelMessage(error, '合并失败')
  } finally {
    saving.value = false
  }
}

function showOk(message: string) {
  panelOk.value = true
  panelMessage.value = message
}
</script>

<style scoped>
.field-label {
  display: block;
  font-size: 11px;
  font-weight: 500;
  color: #6b7280;
  line-height: 1.4;
}

.ctrl-btn {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  color: #6b7280;
  transition: background 0.12s ease, color 0.12s ease;
}
.ctrl-btn:hover {
  background: #f3f4f6;
  color: #111827;
}
.ctrl-btn.is-active {
  background: #eef2ff;
  color: #4f46e5;
}

.dot-grid {
  background-color: #ffffff;
  background-image: radial-gradient(circle, #e5e7eb 1px, transparent 1px);
  background-size: 22px 22px;
}

/* 画布平移光标：cytoscape 无 cursor 样式属性，通过容器 canvas 提供 */
.dot-grid :deep(canvas) {
  cursor: grab;
}
.dot-grid :deep(canvas:active) {
  cursor: grabbing;
}
</style>
