<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="图谱词表"
      subtitle="图谱抽取实体 / 关系词条 · 全局预设 + 本库覆盖 · graph_schema_type"
    >
      <template #meta>
        <div class="flex items-center gap-2">
          <button type="button" class="btn flex items-center gap-1.5" :disabled="loading" @click="reload">
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" />
            <span>{{ loading ? '刷新中...' : '刷新' }}</span>
          </button>
          <button type="button" class="btn btn-primary flex items-center gap-1.5" @click="openCreate">
            <Plus class="w-4 h-4" />
            <span>新增词条</span>
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex flex-col flex-1 min-h-0 px-6 pb-6">
      <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden flex flex-col">
        <!-- 工具栏 -->
        <div class="flex items-center gap-3 pb-3 mb-2 border-b border-gray-100 flex-wrap shrink-0">
          <select
            v-model="scope"
            class="px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option value="">全局预设（所有知识库）</option>
            <option v-for="s in scopeOptions" :key="s" :value="s">{{ s }}</option>
          </select>
          <select
            v-model="kindFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option value="">全部类型</option>
            <option value="entity">实体</option>
            <option value="relation">关系</option>
          </select>
          <select
            v-model="packFilter"
            class="px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option value="">全部领域包</option>
            <option v-for="p in packOptions" :key="p.value" :value="p.value">{{ p.label }}</option>
          </select>
          <input
            v-model="keyword"
            class="px-3 py-1.5 w-52 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="搜索词条 / 描述 / 示例"
          />
          <span class="ml-auto text-xs text-gray-400 whitespace-nowrap">{{ statsLine }}</span>
        </div>

        <p class="text-[11px] text-gray-400 leading-4 mb-2 shrink-0">
          全局预设对所有知识库生效；切换到具体知识库后，开关写入「本库覆盖行」，只影响该库（全局停用词条可为单库开启，反之亦然）。
          预设必选（required）词条不可删除、不可全局停用。改动在下次构建生效。
        </p>

        <!-- 词表 -->
        <div class="flex-1 min-h-0 overflow-auto">
          <div v-if="loading && views.length === 0" class="text-sm text-gray-400 py-10 text-center">加载中...</div>
          <div v-else-if="views.length === 0" class="text-sm text-gray-400 py-10 text-center">
            当前作用域暂无词条 — 执行 sql/seed_graph_schema_type.sql 初始化预设，或点击右上角「新增词条」
          </div>
          <table v-else class="w-full border-collapse text-sm">
            <thead class="sticky top-0 z-[1]">
              <tr>
                <th class="w-9">#</th>
                <th class="text-left">词条</th>
                <th class="w-16">类型</th>
                <th class="w-24">领域包</th>
                <th class="text-left">引导提示 / 示例</th>
                <th class="w-20">来源</th>
                <th class="w-32">注入</th>
                <th class="w-28">更新时间</th>
                <th class="w-32">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(v, idx) in views" :key="v.key" class="hover:bg-gray-50 align-top">
                <td class="text-[11px] text-gray-300 font-mono pt-2.5">{{ idx + 1 }}</td>
                <td>
                  <div class="flex items-center gap-1.5 flex-wrap">
                    <span class="font-medium text-gray-800">{{ v.row.label }}</span>
                    <span
                      v-if="!v.owned"
                      class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-gray-100 text-gray-500 border border-gray-200"
                    >全局预设</span>
                    <span v-if="v.required" class="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-rose-50 text-rose-600 border border-rose-100">必选</span>
                  </div>
                  <p v-if="v.row.description" class="text-[11px] text-gray-400 leading-4 mt-0.5 max-w-md">{{ v.row.description }}</p>
                </td>
                <td>
                  <span
                    class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-semibold border"
                    :class="v.row.kind === 'entity' ? 'bg-indigo-50 text-indigo-700 border-indigo-100' : 'bg-sky-50 text-sky-700 border-sky-100'"
                  >
                    {{ v.row.kind === 'entity' ? '实体' : '关系' }}
                  </span>
                </td>
                <td><span class="text-xs text-gray-500">{{ packLabel(v.row.pack) }}</span></td>
                <td>
                  <span class="text-xs text-gray-500 break-all" :title="hintFull(v)">
                    {{ hintBrief(v) }}
                  </span>
                </td>
                <td>
                  <span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-medium border" :class="ORIGIN_BADGE[v.row.origin]?.cls ?? 'bg-gray-100 text-gray-600 border-gray-200'">
                    {{ ORIGIN_BADGE[v.row.origin]?.label ?? v.row.origin }}
                  </span>
                </td>
                <td>
                  <div class="flex items-center gap-1.5">
                    <Switch
                      :model-value="v.effEnabled"
                      :disabled="v.required && scope === ''"
                      @update:model-value="toggleInject(v)"
                    />
                    <span
                      v-if="v.overridden"
                      class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-50 text-amber-700 border border-amber-100"
                    >本库覆盖</span>
                  </div>
                </td>
                <td class="text-xs text-gray-400 whitespace-nowrap">{{ formatTime(v.row.updated_at) }}</td>
                <td>
                  <div class="flex items-center gap-2.5">
                    <button
                      v-if="v.owned"
                      type="button"
                      class="text-xs text-indigo-600 hover:text-indigo-800 hover:underline"
                      @click="openEdit(v)"
                    >编辑</button>
                    <button
                      v-if="v.row.origin === 'observed' && !v.effEnabled"
                      type="button"
                      class="text-xs text-emerald-600 hover:text-emerald-800 hover:underline"
                      @click="promote(v)"
                    >提升</button>
                    <button
                      v-if="v.owned && !v.required"
                      type="button"
                      class="text-xs text-red-500 hover:text-red-700 hover:underline"
                      @click="askDelete(v)"
                    >删除</button>
                    <span v-if="!v.owned && !isPromotable(v)" class="text-[11px] text-gray-300">—</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 编辑 / 新增弹窗 -->
    <Dialog v-model:visible="editVisible" :title="editIsNew ? '新增词条' : '编辑词条'" width="max-w-2xl">
      <div class="grid grid-cols-2 gap-x-4 gap-y-3">
        <div>
          <label class="block text-xs font-semibold text-gray-500 mb-1">作用域（知识库）</label>
          <input
            v-model="editForm.scope"
            list="vocab-scope-options"
            :disabled="!editIsNew"
            class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm disabled:bg-gray-50 disabled:text-gray-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="留空 = 全局预设"
          />
          <datalist id="vocab-scope-options">
            <option v-for="s in scopeOptions" :key="s" :value="s" />
          </datalist>
          <p class="text-[10px] text-gray-400 mt-0.5">{{ editIsNew ? '需与知识库名完全一致；留空写入全局预设' : '词条归属作用域，不可改' }}</p>
        </div>
        <div>
          <label class="block text-xs font-semibold text-gray-500 mb-1">类型</label>
          <div class="flex items-center gap-4 h-[34px]">
            <label class="flex items-center gap-1.5 text-sm">
              <input v-model="editForm.kind" type="radio" value="entity" class="accent-indigo-600" :disabled="!editIsNew" />
              实体
            </label>
            <label class="flex items-center gap-1.5 text-sm">
              <input v-model="editForm.kind" type="radio" value="relation" class="accent-indigo-600" :disabled="!editIsNew" />
              关系
            </label>
          </div>
        </div>
        <div>
          <label class="block text-xs font-semibold text-gray-500 mb-1">词条名</label>
          <input
            v-model="editForm.label"
            :disabled="!editIsNew"
            class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm disabled:bg-gray-50 disabled:text-gray-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="如：政策法规"
          />
        </div>
        <div>
          <label class="block text-xs font-semibold text-gray-500 mb-1">领域包</label>
          <select
            v-model="editForm.pack"
            class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
          >
            <option v-for="p in PACK_OPTIONS" :key="p.value" :value="p.value">{{ p.label }}</option>
          </select>
        </div>
        <div class="col-span-2">
          <label class="block text-xs font-semibold text-gray-500 mb-1">描述（注入提示词，帮助 LLM 归类）</label>
          <textarea
            v-model="editForm.description"
            rows="2"
            class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="如：政策、法规、通知、意见"
          ></textarea>
        </div>
        <div class="col-span-2">
          <label class="block text-xs font-semibold text-gray-500 mb-1">示例（每行一个，注入提示词）</label>
          <textarea
            v-model="editForm.examplesText"
            rows="2"
            class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            placeholder="《关于促进民营经济发展壮大的意见》"
          ></textarea>
        </div>
        <template v-if="editForm.kind === 'relation'">
          <div>
            <label class="block text-xs font-semibold text-gray-500 mb-1">头实体提示（逗号分隔）</label>
            <input
              v-model="editForm.sourceText"
              class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
              placeholder="人物, 组织"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-gray-500 mb-1">尾实体提示（逗号分隔）</label>
            <input
              v-model="editForm.targetText"
              class="w-full px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
              placeholder="物品"
            />
          </div>
        </template>
        <div class="col-span-2 flex items-center justify-between border-t border-gray-100 pt-3">
          <label class="flex items-center gap-2 text-sm">
            <Switch v-model="editForm.enabled" :disabled="editingRequired" />
            <span>启用（注入抽取词表）</span>
            <span v-if="editingRequired" class="text-[11px] text-rose-500">预设必选词条不可停用</span>
          </label>
          <div v-if="editIsNew">
            <label class="block text-xs font-semibold text-gray-500 mb-1">排序值（越小越靠前）</label>
            <input
              v-model.number="editForm.sortOrder"
              type="number"
              class="w-24 px-2.5 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex items-center justify-end gap-3 w-full">
          <button
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            @click="editVisible = false"
          >取消</button>
          <button class="btn btn-primary" :disabled="saving" @click="saveEdit">{{ saving ? '保存中...' : '保存' }}</button>
        </div>
      </template>
    </Dialog>

    <DeleteConfirmDialog
      v-model:visible="deleteVisible"
      title="删除词条"
      :message="`将逻辑删除词条「${deleteTarget?.row.label ?? ''}」（${deleteTarget?.row.kind === 'relation' ? '关系' : '实体'} · ${packLabel(deleteTarget?.row.pack ?? 'base')}）。已建图谱不受影响；如需恢复，重新新增同名词条即可。`"
      @confirm="doDelete"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import PageHead from '@/components/ui/PageHead.vue'
import Dialog from '@/components/ui/Dialog.vue'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import Switch from '@/components/ui/Switch.vue'
import { useToast } from '@/composables/useToast'
import {
  deleteGraphSchemaType,
  getGraphSchema,
  promoteGraphSchemaType,
  upsertGraphSchemaType,
  type GraphSchemaTypeItem,
  type GraphSchemaTypeUpsertPayload,
} from '@/services/pipeline/graphExtractApi'

const toast = useToast()

// ── 词表数据（一次拉全量，前端过滤）──────────────────────────
const loading = ref(false)
const items = ref<GraphSchemaTypeItem[]>([])

async function reload() {
  loading.value = true
  try {
    items.value = await getGraphSchema(undefined, true)
    // 当前作用域的行已被删空时回退到全局预设，避免停留在空作用域（下拉框空白、全部只读）
    if (scope.value && !items.value.some((i) => (i.collection_name || '') === scope.value)) {
      scope.value = ''
    }
  } catch (e) {
    toast.error(errMsg(e, '查询图谱词表失败'))
  } finally {
    loading.value = false
  }
}

// ── 过滤与视图 ───────────────────────────────────────────────
const scope = ref('')
const kindFilter = ref('')
const packFilter = ref('')
const keyword = ref('')

const PACK_OPTIONS = [
  { value: 'base', label: '基础必选' },
  { value: 'news', label: '新闻' },
  { value: 'policy', label: '政策' },
  { value: 'legal', label: '法规' },
  { value: 'novel', label: '小说' },
  { value: 'corporate', label: '企业' },
  { value: 'tech', label: '科技' },
  { value: 'intro', label: '介绍' },
] as const

function packLabel(pack: string): string {
  return PACK_OPTIONS.find((p) => p.value === pack)?.label ?? pack
}

const ORIGIN_BADGE: Record<string, { label: string; cls: string }> = {
  preset: { label: '预设', cls: 'bg-gray-100 text-gray-600 border-gray-200' },
  user: { label: '用户', cls: 'bg-indigo-50 text-indigo-700 border-indigo-100' },
  observed: { label: '观测', cls: 'bg-amber-50 text-amber-700 border-amber-100' },
  promoted: { label: '已提升', cls: 'bg-emerald-50 text-emerald-700 border-emerald-100' },
}

const scopeOptions = computed(() =>
  [...new Set(items.value.map((i) => i.collection_name || '').filter(Boolean))].sort(),
)

const packOptions = computed(() => {
  const present = new Set(items.value.map((i) => i.pack))
  return PACK_OPTIONS.filter((p) => present.has(p.value))
})

/** 视图行：库作用域下把全局行与本库覆盖行合并，展示生效状态。 */
interface VocabRowView {
  key: string
  global?: GraphSchemaTypeItem
  override?: GraphSchemaTypeItem
  row: GraphSchemaTypeItem
  owned: boolean
  effEnabled: boolean
  required: boolean
  overridden: boolean
}

const views = computed<VocabRowView[]>(() => {
  const globals = items.value.filter((i) => (i.collection_name || '') === '')
  const views_: VocabRowView[] = []
  if (scope.value === '') {
    for (const g of globals) {
      views_.push({
        key: `g:${g.kind}:${g.label}`,
        global: g,
        row: g,
        owned: true,
        effEnabled: g.required || g.enabled,
        required: g.required,
        overridden: false,
      })
    }
  } else {
    const lib = items.value.filter((i) => (i.collection_name || '') === scope.value)
    const byKey = new Map(globals.map((g) => [`${g.kind}:${g.label}`, g] as const))
    const covered = new Set<string>()
    for (const o of lib) {
      const key = `${o.kind}:${o.label}`
      covered.add(key)
      const g = byKey.get(key)
      views_.push({
        key: `o:${o.id}`,
        global: g,
        override: o,
        row: o,
        owned: true,
        effEnabled: o.enabled,
        required: false,
        overridden: g != null,
      })
    }
    for (const g of globals) {
      const key = `${g.kind}:${g.label}`
      if (covered.has(key)) continue
      views_.push({
        key: `g:${g.kind}:${g.label}`,
        global: g,
        row: g,
        owned: false,
        effEnabled: g.required || g.enabled,
        required: g.required,
        overridden: false,
      })
    }
  }

  const kw = keyword.value.trim().toLowerCase()
  return views_
    .filter((v) => (kindFilter.value ? v.row.kind === kindFilter.value : true))
    .filter((v) => (packFilter.value ? v.row.pack === packFilter.value : true))
    .filter((v) =>
      kw
        ? [v.row.label, v.row.description, ...(v.row.examples ?? [])]
            .join(' ')
            .toLowerCase()
            .includes(kw)
        : true,
    )
    .sort((a, b) => {
      const k = (v: VocabRowView) => `${v.row.kind}:${v.row.pack}:${v.row.sort_order}:${v.row.label}`
      return k(a) < k(b) ? -1 : k(a) > k(b) ? 1 : 0
    })
})

const statsLine = computed(() => {
  const vs = views.value
  const on = vs.filter((v) => v.effEnabled).length
  const req = vs.filter((v) => v.required).length
  const base = `${vs.length} 词条 · 注入 ${on} · 必选 ${req}`
  if (scope.value) {
    const ov = vs.filter((v) => v.overridden).length
    return `${base} · 本库覆盖 ${ov}`
  }
  return `${base} · 覆盖库 ${scopeOptions.value.length} 个`
})

function hintBrief(v: VocabRowView): string {
  if (v.row.kind === 'relation') {
    const s = (v.row.source_hint ?? []).join('/')
    const t = (v.row.target_hint ?? []).join('/')
    return s || t ? `${s || '·'} → ${t || '·'}` : '—'
  }
  return (v.row.examples ?? []).slice(0, 3).join('、') || '—'
}

function hintFull(v: VocabRowView): string {
  if (v.row.kind === 'relation') {
    return `头实体：${(v.row.source_hint ?? []).join('、') || '—'}\n尾实体：${(v.row.target_hint ?? []).join('、') || '—'}`
  }
  return (v.row.examples ?? []).join('、') || '—'
}

// ── 注入开关（全局行直接改；库作用域写覆盖行）────────────────
async function toggleInject(v: VocabRowView) {
  const target = !v.effEnabled
  let payload: GraphSchemaTypeUpsertPayload
  if (scope.value === '') {
    const g = v.global!
    payload = {
      collection_name: '',
      kind: g.kind as 'entity' | 'relation',
      label: g.label,
      description: g.description,
      examples: g.examples,
      source_hint: g.source_hint,
      target_hint: g.target_hint,
      origin: g.origin,
      enabled: target,
      pack: g.pack,
      required: g.required,
      sort_order: g.sort_order,
    }
  } else {
    const src = v.override ?? v.global!
    payload = {
      collection_name: scope.value,
      kind: src.kind as 'entity' | 'relation',
      label: src.label,
      description: v.override ? v.override.description : src.description,
      examples: v.override ? v.override.examples : src.examples,
      source_hint: v.override ? v.override.source_hint : src.source_hint,
      target_hint: v.override ? v.override.target_hint : src.target_hint,
      origin: v.override?.origin ?? 'user',
      enabled: target,
      pack: src.pack,
      required: false,
      sort_order: src.sort_order,
    }
  }
  try {
    await upsertGraphSchemaType(payload)
    toast.success(target ? `已启用「${v.row.label}」` : `已停用「${v.row.label}」`)
  } catch (e) {
    toast.error(errMsg(e, '更新词条失败'))
  }
  reload()
}

async function promote(v: VocabRowView) {
  try {
    await promoteGraphSchemaType(v.row.id)
    toast.success(`「${v.row.label}」已提升为启用`)
  } catch (e) {
    toast.error(errMsg(e, '提升词条失败'))
  }
  reload()
}

// ── 新增 / 编辑 ──────────────────────────────────────────────
const editVisible = ref(false)
const editIsNew = ref(false)
const saving = ref(false)
const editingRequired = ref(false)
const editOrigin = ref('user')

const editForm = reactive({
  scope: '',
  kind: 'entity' as 'entity' | 'relation',
  label: '',
  description: '',
  examplesText: '',
  sourceText: '',
  targetText: '',
  pack: 'base',
  enabled: true,
  sortOrder: 0,
})

function openCreate() {
  editIsNew.value = true
  editingRequired.value = false
  editOrigin.value = 'user'
  Object.assign(editForm, {
    scope: scope.value,
    kind: 'entity',
    label: '',
    description: '',
    examplesText: '',
    sourceText: '',
    targetText: '',
    pack: packFilter.value || 'base',
    enabled: true,
    sortOrder: 0,
  })
  editVisible.value = true
}

function openEdit(v: VocabRowView) {
  editIsNew.value = false
  editingRequired.value = v.required
  editOrigin.value = v.row.origin || 'user'
  Object.assign(editForm, {
    scope: v.row.collection_name || '',
    kind: v.row.kind === 'relation' ? 'relation' : 'entity',
    label: v.row.label,
    description: v.row.description ?? '',
    examplesText: (v.row.examples ?? []).join('\n'),
    sourceText: (v.row.source_hint ?? []).join(', '),
    targetText: (v.row.target_hint ?? []).join(', '),
    pack: v.row.pack || 'base',
    enabled: v.effEnabled,
    sortOrder: v.row.sort_order ?? 0,
  })
  editVisible.value = true
}

function splitList(text: string, sep: RegExp): string[] {
  return [...new Set(text.split(sep).map((s) => s.trim()).filter(Boolean))]
}

async function saveEdit() {
  const label = editForm.label.trim()
  if (!label) {
    toast.warning('词条名不能为空')
    return
  }
  saving.value = true
  try {
    await upsertGraphSchemaType({
      collection_name: editForm.scope.trim(),
      kind: editForm.kind,
      label,
      description: editForm.description.trim() || null,
      examples: splitList(editForm.examplesText, /[\n,，]/),
      source_hint: editForm.kind === 'relation' ? splitList(editForm.sourceText, /[,，、]/) : [],
      target_hint: editForm.kind === 'relation' ? splitList(editForm.targetText, /[,，、]/) : [],
      origin: editOrigin.value,
      enabled: editForm.enabled,
      pack: editForm.pack || 'base',
      required: !editIsNew.value && editingRequired.value,
      sort_order: editForm.sortOrder || 0,
    })
    toast.success(editIsNew.value ? `词条「${label}」已新增` : `词条「${label}」已保存`)
    editVisible.value = false
  } catch (e) {
    toast.error(errMsg(e, '保存词条失败'))
  } finally {
    saving.value = false
  }
  reload()
}

// ── 删除 ─────────────────────────────────────────────────────
const deleteVisible = ref(false)
const deleteTarget = ref<VocabRowView | null>(null)

function isPromotable(v: VocabRowView): boolean {
  return v.row.origin === 'observed' && !v.effEnabled
}

function askDelete(v: VocabRowView) {
  deleteTarget.value = v
  deleteVisible.value = true
}

async function doDelete() {
  const v = deleteTarget.value
  deleteVisible.value = false
  if (!v) return
  try {
    await deleteGraphSchemaType(v.row.id)
    toast.success(`词条「${v.row.label}」已删除`)
  } catch (e) {
    toast.error(errMsg(e, '删除词条失败'))
  }
  reload()
}

// ── 工具 ─────────────────────────────────────────────────────
function formatTime(value?: string | null): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function errMsg(e: unknown, fallback: string): string {
  const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  if (detail) return detail
  return e instanceof Error ? e.message : fallback
}

onMounted(reload)
</script>

<style scoped>
table th {
  font-size: 0.75rem;
  font-weight: 600;
  color: #6b7280;
  text-align: left;
  padding: 8px 10px;
  background: #f9fafb;
  border-bottom: 1px solid #f3f4f6;
  white-space: nowrap;
}
table td {
  padding: 9px 10px;
  border-bottom: 1px solid #f3f4f6;
}
</style>
