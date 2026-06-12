<template>
  <div class="page-shell">
    <div class="page-head">
      <div class="t-page-title">评测集管理</div>
      <button class="btn btn-primary btn-sm" @click="openCreateDrawer">+ 新建评测集</button>
    </div>

    <div v-if="loading" class="loading-hint">加载中...</div>
    <div v-else-if="!sets.length" class="empty-hint">暂无评测集，点击右上角新建</div>
    <table v-else class="data-table">
      <thead>
        <tr>
          <th>名称</th>
          <th>题目数</th>
          <th>描述</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="s in sets" :key="s.id">
          <td class="name-cell">{{ s.name }}</td>
          <td>{{ s.item_count }}</td>
          <td class="desc-cell">{{ s.description || '—' }}</td>
          <td>{{ fmtTime(s.created_at) }}</td>
          <td>
            <div class="row-actions">
              <button class="btn btn-ghost btn-sm" @click="openItemsDrawer(s)">管理题目</button>
              <button class="btn btn-ghost btn-sm" @click="openRunDialog(s)">发起评测</button>
              <button class="btn btn-ghost btn-sm danger" @click="confirmDelete(s)">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- Create eval set drawer -->
    <Transition name="fade">
      <div v-if="createDrawerOpen" class="drawer-mask" @click="createDrawerOpen = false">
        <div class="drawer" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge"><ClipboardList :size="18" /></div>
            <div style="flex:1">
              <div class="t-section" style="margin:0">新建评测集</div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="createDrawerOpen = false"><X :size="16" /></button>
          </div>
          <div class="drawer-body">
            <div class="stack-4">
              <label class="stack-3">
                <span class="t-eyebrow">名称</span>
                <input v-model="createForm.name" class="input" placeholder="评测集名称" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">描述（可选）</span>
                <textarea v-model="createForm.description" class="input" rows="3" placeholder="评测集描述" />
              </label>
              <div v-if="createError" class="profile-feedback is-error">{{ createError }}</div>
            </div>
          </div>
          <div class="drawer-foot">
            <button class="btn btn-ghost" @click="createDrawerOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="creating" @click="doCreate">
              {{ creating ? '创建中...' : '创建' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Items management drawer -->
    <Transition name="fade">
      <div v-if="itemsDrawerOpen" class="drawer-mask" @click="itemsDrawerOpen = false">
        <div class="drawer drawer-wide" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge"><Database :size="18" /></div>
            <div style="flex:1">
              <div class="t-section" style="margin:0">题目管理 — {{ activeSet?.name }}</div>
              <div class="t-caption" style="margin-top:2px">共 {{ activeSet?.item_count }} 题</div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="itemsDrawerOpen = false"><X :size="16" /></button>
          </div>
          <div class="drawer-body">
            <!-- Bulk import -->
            <div class="import-box">
              <div class="t-eyebrow" style="margin-bottom:6px">批量导入（JSON 格式）</div>
              <textarea
                v-model="importJson"
                class="input code-area"
                rows="6"
                placeholder='[{"question":"问题1","ground_truth":"参考答案1"},...]'
              />
              <div v-if="importError" class="profile-feedback is-error">{{ importError }}</div>
              <div v-if="importSuccess" class="profile-feedback is-success">{{ importSuccess }}</div>
              <button class="btn btn-ghost btn-sm" style="margin-top:8px" :disabled="importing" @click="doImport">
                {{ importing ? '导入中...' : '导入' }}
              </button>
            </div>

            <!-- Items list -->
            <div class="t-eyebrow" style="margin-top:20px;margin-bottom:8px">题目列表</div>
            <div v-if="loadingItems" class="loading-hint">加载中...</div>
            <div v-else-if="!items.length" class="empty-hint">暂无题目</div>
            <table v-else class="data-table">
              <thead>
                <tr><th style="width:40%">问题</th><th>参考答案</th><th style="width:60px">操作</th></tr>
              </thead>
              <tbody>
                <tr v-for="item in items" :key="item.id">
                  <td>{{ item.question }}</td>
                  <td>{{ item.ground_truth }}</td>
                  <td>
                    <button class="btn btn-ghost btn-sm danger" @click="deleteItem(item.id)">删除</button>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-if="itemsTotal > itemsPageSize" class="pagination">
              <button class="btn btn-ghost btn-sm" :disabled="itemsPage <= 1" @click="itemsPage--; loadItems()">上一页</button>
              <span class="t-caption">{{ itemsPage }} / {{ Math.ceil(itemsTotal / itemsPageSize) }}</span>
              <button class="btn btn-ghost btn-sm" :disabled="itemsPage * itemsPageSize >= itemsTotal" @click="itemsPage++; loadItems()">下一页</button>
            </div>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Trigger run dialog -->
    <Transition name="fade">
      <div v-if="runDialogOpen" class="drawer-mask" @click="runDialogOpen = false">
        <div class="dialog" @click.stop>
          <div class="dialog-head">发起评测</div>
          <div class="dialog-body">
            <label class="stack-3">
              <span class="t-eyebrow">运行名称（可选）</span>
              <input v-model="runName" class="input" placeholder="如：GPT-4 基线测试" />
            </label>
            <div v-if="runError" class="profile-feedback is-error" style="margin-top:8px">{{ runError }}</div>
          </div>
          <div class="dialog-foot">
            <button class="btn btn-ghost" @click="runDialogOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="triggeringRun" @click="doTriggerRun">
              {{ triggeringRun ? '提交中...' : '发起' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { X, ClipboardList, Database } from 'lucide-vue-next'
import {
  listEvalSets,
  createEvalSet,
  deleteEvalSet,
  listEvalSetItems,
  bulkAddEvalSetItems,
  deleteEvalSetItem,
  createEvalRun,
} from '@/services/eval/evalApi'
import type { EvalSetRead, EvalSetItemRead } from '@/services/eval/evalApi'

const loading = ref(false)
const sets = ref<EvalSetRead[]>([])

const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)

const loadSets = async () => {
  loading.value = true
  try { sets.value = await listEvalSets() } finally { loading.value = false }
}

// ─── Create drawer ────────────────────────────────────────────────────────────
const createDrawerOpen = ref(false)
const createForm = ref({ name: '', description: '' })
const creating = ref(false)
const createError = ref('')

const openCreateDrawer = () => {
  createForm.value = { name: '', description: '' }
  createError.value = ''
  createDrawerOpen.value = true
}

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.name.trim()) { createError.value = '名称不能为空'; return }
  creating.value = true
  try {
    await createEvalSet({ name: createForm.value.name.trim(), description: createForm.value.description || null })
    createDrawerOpen.value = false
    await loadSets()
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || '创建失败'
  } finally {
    creating.value = false
  }
}

const confirmDelete = async (s: EvalSetRead) => {
  if (!confirm(`确认删除评测集「${s.name}」？`)) return
  await deleteEvalSet(s.id)
  await loadSets()
}

// ─── Items drawer ─────────────────────────────────────────────────────────────
const itemsDrawerOpen = ref(false)
const activeSet = ref<EvalSetRead | null>(null)
const items = ref<EvalSetItemRead[]>([])
const itemsTotal = ref(0)
const itemsPage = ref(1)
const itemsPageSize = 20
const loadingItems = ref(false)
const importJson = ref('')
const importError = ref('')
const importSuccess = ref('')
const importing = ref(false)

const openItemsDrawer = async (s: EvalSetRead) => {
  activeSet.value = s
  itemsPage.value = 1
  importJson.value = ''
  importError.value = ''
  importSuccess.value = ''
  itemsDrawerOpen.value = true
  await loadItems()
}

const loadItems = async () => {
  if (!activeSet.value) return
  loadingItems.value = true
  try {
    const resp = await listEvalSetItems(activeSet.value.id, { page: itemsPage.value, page_size: itemsPageSize })
    items.value = resp.items
    itemsTotal.value = resp.total
  } finally {
    loadingItems.value = false
  }
}

const doImport = async () => {
  importError.value = ''
  importSuccess.value = ''
  if (!activeSet.value) return
  let parsed: { question: string; ground_truth: string }[]
  try {
    parsed = JSON.parse(importJson.value)
    if (!Array.isArray(parsed)) throw new Error('must be array')
  } catch {
    importError.value = 'JSON 格式错误，期望 [{question, ground_truth}, ...]'
    return
  }
  importing.value = true
  try {
    const res = await bulkAddEvalSetItems(activeSet.value.id, { items: parsed })
    importSuccess.value = `成功导入 ${res.added} 条`
    importJson.value = ''
    await loadItems()
    await loadSets()
    if (activeSet.value) {
      const updated = sets.value.find(s => s.id === activeSet.value!.id)
      if (updated) activeSet.value = updated
    }
  } catch (e: any) {
    importError.value = e?.response?.data?.detail || '导入失败'
  } finally {
    importing.value = false
  }
}

const deleteItem = async (itemId: number) => {
  if (!activeSet.value) return
  await deleteEvalSetItem(activeSet.value.id, itemId)
  await loadItems()
  await loadSets()
}

// ─── Run dialog ───────────────────────────────────────────────────────────────
const runDialogOpen = ref(false)
const runName = ref('')
const runError = ref('')
const triggeringRun = ref(false)
const runTargetSet = ref<EvalSetRead | null>(null)

const openRunDialog = (s: EvalSetRead) => {
  runTargetSet.value = s
  runName.value = ''
  runError.value = ''
  runDialogOpen.value = true
}

const doTriggerRun = async () => {
  runError.value = ''
  if (!runTargetSet.value) return
  triggeringRun.value = true
  try {
    await createEvalRun({ eval_set_id: runTargetSet.value.id, name: runName.value || null })
    runDialogOpen.value = false
  } catch (e: any) {
    runError.value = e?.response?.data?.detail || '发起失败'
  } finally {
    triggeringRun.value = false
  }
}

onMounted(loadSets)
</script>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.15s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.page-shell { padding: 24px; max-width: 1000px; }
.page-head  { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--c-border, #e5e7eb); }
.data-table th { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--c-text-2, #6b7280); }
.name-cell { font-weight: 600; }
.desc-cell { max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--c-text-2, #6b7280); }
.row-actions { display: flex; gap: 4px; }
.btn.danger { color: #dc2626; }

.drawer-wide { width: min(760px, 95vw); }
.import-box { background: var(--c-surface-2, #f8f9fa); border-radius: 8px; padding: 14px; }
.code-area { font-family: monospace; font-size: 12px; resize: vertical; }

.dialog { background: #fff; border-radius: 12px; padding: 24px; width: min(420px, 95vw); box-shadow: 0 8px 32px rgba(0,0,0,0.16); }
.dialog-head { font-size: 16px; font-weight: 700; margin-bottom: 16px; }
.dialog-body { margin-bottom: 20px; }
.dialog-foot { display: flex; justify-content: flex-end; gap: 8px; }

.pagination { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 16px; }
.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }
</style>
