<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="图谱浏览"
      subtitle="实体搜索 · 邻域子图 · 人工纠偏编辑（编辑/删除/合并联动索引向量）"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <select
            v-model="hops"
            class="px-2.5 py-1.5 border border-gray-300 rounded-md text-sm bg-white"
            title="邻域展开跳数"
          >
            <option :value="1">1 hop</option>
            <option :value="2">2 hop</option>
          </select>
          <button type="button" class="btn flex items-center gap-1.5" :disabled="loadingSubgraph" @click="reloadSubgraph">
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loadingSubgraph }" />
            <span>刷新子图</span>
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex flex-1 min-h-0 px-6 pb-6 gap-4">
      <!-- 左栏：搜索与结果 -->
      <div class="w-72 shrink-0 flex flex-col gap-3 min-h-0">
        <div class="bg-white rounded-lg border border-gray-200 p-3 space-y-2 shrink-0">
          <label class="block text-xs font-medium text-gray-500">图谱作用域（graph_id = 知识库）</label>
          <input
            v-model.trim="graphId"
            class="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500"
            placeholder="如 knowledge_news"
          />
          <div class="flex gap-2">
            <input
              v-model.trim="keyword"
              class="flex-1 px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500"
              placeholder="实体名/别名关键字"
              @keydown.enter="doSearch"
            />
            <button type="button" class="btn btn-primary px-3" :disabled="!keyword || loadingSearch" @click="doSearch">
              <Search class="w-4 h-4" />
            </button>
          </div>
        </div>

        <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-2 overflow-y-auto">
          <p v-if="searchError" class="text-xs text-red-500 px-2 py-1">{{ searchError }}</p>
          <p v-else-if="!results.length" class="text-xs text-gray-400 px-2 py-1">
            {{ searched ? '无匹配实体' : '输入关键字搜索实体' }}
          </p>
          <button
            v-for="item in results"
            :key="item.id"
            type="button"
            class="w-full text-left px-2.5 py-2 rounded-md hover:bg-indigo-50 transition-colors"
            :class="{ 'bg-indigo-50': item.id === centerId }"
            @click="selectCenter(item)"
          >
            <span class="text-sm font-medium text-gray-800">{{ item.name }}</span>
            <span class="ml-1.5 px-1.5 py-0.5 rounded text-[10px] bg-gray-100 text-gray-500">{{ item.type || '未知' }}</span>
            <p v-if="item.aliases.length" class="text-[11px] text-gray-400 truncate">别名：{{ item.aliases.join(' / ') }}</p>
          </button>
        </div>
      </div>

      <!-- 中央：子图画布 -->
      <div class="flex-1 min-w-0 bg-white rounded-lg border border-gray-200 p-3 flex flex-col">
        <div class="flex items-center gap-2 pb-2 border-b border-gray-100 shrink-0">
          <span class="text-sm font-medium text-gray-700">
            {{ centerName ? `「${centerName}」邻域子图` : '邻域子图' }}
          </span>
          <span class="text-xs text-gray-400">{{ subgraph ? `${subgraph.entities.length} 实体 · ${subgraph.relations.length} 关系` : '' }}</span>
          <span v-if="subgraphError" class="text-xs text-red-500">{{ subgraphError }}</span>
        </div>
        <div ref="canvasRef" class="flex-1 min-h-0 mt-2 rounded-md bg-gray-50 border border-gray-100"></div>
        <p class="text-[11px] text-gray-400 pt-1.5 shrink-0">
          点选节点查看/编辑实体 · 点选边删除关系 · 拖拽平移 · 滚轮缩放
        </p>
      </div>

      <!-- 右栏：纠偏面板 -->
      <div class="w-80 shrink-0 bg-white rounded-lg border border-gray-200 p-4 overflow-y-auto">
        <template v-if="panel === 'entity' && detail">
          <h3 class="text-sm font-semibold text-gray-800 flex items-center gap-1.5 mb-3">
            <Tag class="w-4 h-4 text-indigo-500" /> 实体纠偏
          </h3>
          <label class="block text-xs text-gray-500 mb-1">名称</label>
          <input v-model.trim="form.name" class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm mb-2" />
          <label class="block text-xs text-gray-500 mb-1">类型</label>
          <input v-model.trim="form.type" class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm mb-2" />
          <label class="block text-xs text-gray-500 mb-1">别名（逗号分隔）</label>
          <input v-model="form.aliasesText" class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm mb-2" />
          <label class="block text-xs text-gray-500 mb-1">描述</label>
          <textarea v-model="form.description" rows="3" class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm mb-2"></textarea>

          <div class="flex gap-2 mb-3">
            <button type="button" class="btn btn-primary flex-1" :disabled="saving" @click="saveEntity">保存修改</button>
            <button type="button" class="btn text-red-600 border-red-200 hover:bg-red-50" :disabled="saving" @click="removeEntity">
              <Trash2 class="w-4 h-4" />
            </button>
          </div>

          <div class="border-t border-gray-100 pt-3 mb-3">
            <label class="block text-xs text-gray-500 mb-1">合并到该实体（输入重复实体 ID）</label>
            <div class="flex gap-2">
              <input v-model.trim="mergeTargetId" class="flex-1 px-2.5 py-1.5 border border-gray-300 rounded-md text-sm" placeholder="被并实体 id" />
              <button type="button" class="btn" :disabled="!mergeTargetId || saving" @click="mergeInto">合并</button>
            </div>
          </div>

          <div class="border-t border-gray-100 pt-3">
            <p class="text-xs font-medium text-gray-500 mb-1.5">关联边（{{ detail.edges.length }}）</p>
            <div
              v-for="edge in detail.edges"
              :key="edge.id"
              class="flex items-center gap-1.5 py-1 text-xs group"
            >
              <span class="text-gray-700 truncate flex-1">
                {{ edge.from_name }} <span class="text-indigo-500">-[{{ edge.type }}]-&gt;</span> {{ edge.to_name }}
              </span>
              <button
                type="button"
                class="opacity-0 group-hover:opacity-100 text-red-500 hover:text-red-600"
                title="删除该关系"
                @click="removeEdge(edge)"
              >
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div v-if="detail.sources.length" class="border-t border-gray-100 pt-3 mt-3">
            <p class="text-xs font-medium text-gray-500 mb-1.5">溯源（{{ detail.sources.length }}）</p>
            <p v-for="(s, i) in detail.sources.slice(0, 5)" :key="i" class="text-[11px] text-gray-400 truncate">
              {{ s.doc_id }} / {{ s.chunk_id }}
            </p>
          </div>
        </template>

        <template v-else>
          <h3 class="text-sm font-semibold text-gray-800 mb-2">纠偏面板</h3>
          <p class="text-xs text-gray-400 leading-relaxed">
            搜索并点选左侧实体加载子图；点选画布节点进入实体纠偏（名称 / 类型 / 别名 / 描述编辑、删除、合并）。
            纠偏会联动同步图检索索引向量；图状态可能显示「已过期」，重建索引后恢复。
          </p>
        </template>
        <p v-if="panelMessage" class="mt-3 text-xs rounded-md px-2 py-1.5" :class="panelOk ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'">
          {{ panelMessage }}
        </p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape'
import { RefreshCw, Search, Tag, Trash2 } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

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

async function reloadSubgraph() {
  if (!centerId.value) return
  loadingSubgraph.value = true
  subgraphError.value = ''
  try {
    subgraph.value = await getGraphSubgraph({
      graph_id: graphId.value,
      entity_id: centerId.value,
      hops: hops.value,
    })
    renderCanvas()
    await openEntityPanel(centerId.value)
  } catch (error) {
    subgraphError.value = error instanceof Error ? error.message : '查询子图失败'
  } finally {
    loadingSubgraph.value = false
  }
}

const TYPE_COLORS: Record<string, string> = {
  人物: '#6366f1',
  组织: '#0ea5e9',
  事件: '#f59e0b',
  地点: '#10b981',
  政策: '#ec4899',
}

function renderCanvas() {
  if (!canvasRef.value) return
  const elements: ElementDefinition[] = []
  if (subgraph.value) {
    for (const entity of subgraph.value.entities) {
      elements.push({
        data: {
          id: entity.id,
          label: entity.name,
          kind: entity.type || '未知',
        },
      })
    }
    for (const relation of subgraph.value.relations) {
      elements.push({
        data: {
          id: relation.id,
          source: relation.from_entity_id,
          target: relation.to_entity_id,
          label: relation.type,
          kind: 'edge',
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
          label: 'data(label)',
          'background-color': (ele) => TYPE_COLORS[ele.data('kind')] ?? '#94a3b8',
          color: '#1f2937',
          'font-size': 11,
          'text-valign': 'bottom',
          'text-margin-y': 4,
          width: 26,
          height: 26,
        },
      },
      {
        selector: 'edge',
        style: {
          label: 'data(label)',
          'font-size': 9,
          color: '#6b7280',
          'text-background-color': '#f9fafb',
          'text-background-opacity': 1,
          width: 1.5,
          'line-color': '#cbd5e1',
          'target-arrow-color': '#cbd5e1',
          'target-arrow-shape': 'triangle',
          'curve-style': 'bezier',
        },
      },
    ],
    layout: { name: 'cose', animate: false, padding: 24 } as never,
    wheelSensitivity: 0.2,
  })
  cy.on('tap', 'node', async (event) => {
    await openEntityPanel(event.target.id())
  })
  cy.on('tap', 'edge', async (event) => {
    const edge = subgraph.value?.relations.find((r) => r.id === event.target.id())
    if (edge) await openEntityPanel(edge.from_entity_id, edge)
  })
}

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

