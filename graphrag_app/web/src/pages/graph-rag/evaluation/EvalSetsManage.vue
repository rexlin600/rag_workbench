<template>
  <div class="page-shell">
    <div class="page-head">
      <div class="t-page-title">评测数据集</div>
      <div style="display:flex;gap:8px">
        <button class="btn btn-ghost btn-sm" @click="uploadOpen = true">上传文件</button>
        <button class="btn btn-primary btn-sm" @click="openCreate">+ 新建数据集</button>
      </div>
    </div>

    <div v-if="loading" class="loading-hint">加载中...</div>
    <div v-else-if="!sets.length" class="empty-hint">暂无评测数据集，点击右上角新建</div>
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
              <button class="btn btn-ghost btn-sm" @click="openItems(s)">管理题目</button>
              <button class="btn btn-ghost btn-sm danger" @click="confirmDelete(s)">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- Create drawer -->
    <Transition name="fade">
      <div v-if="createOpen" class="drawer-mask" @click="createOpen = false">
        <div class="drawer" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge"><ClipboardList :size="18" /></div>
            <div style="flex:1"><div class="t-section" style="margin:0">新建数据集</div></div>
            <button class="btn btn-ghost btn-sm" @click="createOpen = false"><X :size="16" /></button>
          </div>
          <div class="drawer-body">
            <div class="stack-4">
              <label class="stack-3">
                <span class="t-eyebrow">名称</span>
                <input v-model="createForm.name" class="input" placeholder="数据集名称" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">描述（可选）</span>
                <textarea v-model="createForm.description" class="input" rows="3" placeholder="描述" />
              </label>
              <div v-if="createError" class="profile-feedback is-error">{{ createError }}</div>
            </div>
          </div>
          <div class="drawer-foot">
            <button class="btn btn-ghost" @click="createOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="creating" @click="doCreate">{{ creating ? '创建中...' : '创建' }}</button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Upload drawer -->
    <Transition name="fade">
      <div v-if="uploadOpen" class="drawer-mask" @click="uploadOpen = false">
        <div class="drawer" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge"><Upload :size="18" /></div>
            <div style="flex:1">
              <div class="t-section" style="margin:0">上传数据集</div>
              <div class="t-caption" style="margin-top:2px">支持 xlsx / csv，同名数据集自动覆盖</div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="uploadOpen = false"><X :size="16" /></button>
          </div>
          <div class="drawer-body">
            <div class="stack-4">
              <label class="stack-3">
                <span class="t-eyebrow">数据集名称</span>
                <input v-model="uploadForm.name" class="input" placeholder="留空则使用文件名" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">描述（可选）</span>
                <textarea v-model="uploadForm.description" class="input" rows="2" placeholder="描述" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">选择文件</span>
                <div class="upload-zone" @click="fileInputRef?.click()" @dragover.prevent @drop.prevent="onDrop">
                  <input ref="fileInputRef" type="file" accept=".xlsx,.xls,.csv" style="display:none" @change="onFileChange" />
                  <span v-if="uploadFile">{{ uploadFile.name }}</span>
                  <span v-else class="t-caption">点击选择或拖拽文件到此处</span>
                </div>
              </label>
              <div class="t-caption" style="color:var(--c-text-2,#6b7280)">
                文件列名：question（必填）、ground_truth（必填）、category、difficulty、expected_keywords、source、remark
              </div>
              <div v-if="uploadError" class="profile-feedback is-error">{{ uploadError }}</div>
              <div v-else-if="uploadSuccess" class="profile-feedback is-success">{{ uploadSuccess }}</div>
            </div>
          </div>
          <div class="drawer-foot">
            <button class="btn btn-ghost" @click="uploadOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="uploading || !uploadFile" @click="doUpload">
              {{ uploading ? '上传中...' : '上传' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Items drawer -->
    <Transition name="fade">
      <div v-if="itemsOpen" class="drawer-mask" @click="itemsOpen = false">
        <div class="drawer drawer-wide" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge"><Database :size="18" /></div>
            <div style="flex:1">
              <div class="t-section" style="margin:0">题目管理 — {{ activeSet?.name }}</div>
              <div class="t-caption" style="margin-top:2px">共 {{ activeSet?.item_count }} 题</div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="itemsOpen = false"><X :size="16" /></button>
          </div>
          <div class="drawer-body">
            <!-- Filter bar -->
            <div class="filter-bar">
              <select v-model="filterCategory" class="input input-sm" @change="applyFilter">
                <option value="">全部分类</option>
                <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
              </select>
              <select v-model="filterDifficulty" class="input input-sm" @change="applyFilter">
                <option value="">全部难度</option>
                <option value="简单">简单</option>
                <option value="中等">中等</option>
                <option value="困难">困难</option>
              </select>
              <span class="t-caption">{{ itemsTotal }} 题</span>
            </div>

            <!-- Bulk import -->
            <div class="import-box">
              <div class="t-eyebrow" style="margin-bottom:6px">批量导入（JSON）</div>
              <textarea
                v-model="importJson"
                class="input code-area"
                rows="5"
                placeholder='[{"question":"问题","ground_truth":"参考答案","category":"人物认知","difficulty":"简单","expected_keywords":"关键词1,关键词2"}]'
              />
              <div style="display:flex;align-items:center;gap:8px;margin-top:8px">
                <button class="btn btn-ghost btn-sm" :disabled="importing" @click="doImport">{{ importing ? '导入中...' : '导入' }}</button>
                <span v-if="importError" style="color:#dc2626;font-size:12px">{{ importError }}</span>
                <span v-else-if="importSuccess" style="color:#16a34a;font-size:12px">{{ importSuccess }}</span>
              </div>
            </div>

            <!-- Items table -->
            <div class="t-eyebrow" style="margin-top:20px;margin-bottom:8px">题目列表</div>
            <div v-if="loadingItems" class="loading-hint">加载中...</div>
            <div v-else-if="!items.length" class="empty-hint">暂无题目</div>
            <table v-else class="data-table">
              <thead>
                <tr>
                  <th>分类</th>
                  <th>难度</th>
                  <th style="width:35%">问题</th>
                  <th style="width:35%">参考答案</th>
                  <th>关键词</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in items" :key="item.id">
                  <td>
                    <span v-if="item.category" class="badge-category">{{ item.category }}</span>
                    <span v-else class="t-caption">—</span>
                  </td>
                  <td>
                    <span v-if="item.difficulty" :class="['badge-diff', `diff-${item.difficulty}`]">{{ item.difficulty }}</span>
                    <span v-else class="t-caption">—</span>
                  </td>
                  <td class="text-cell">{{ item.question }}</td>
                  <td class="text-cell">{{ item.ground_truth }}</td>
                  <td class="kw-cell">{{ item.expected_keywords || '—' }}</td>
                  <td>
                    <button class="btn btn-ghost btn-sm danger" @click="deleteItem(item.id)">删除</button>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-if="itemsTotal > PAGE_SIZE" class="pagination">
              <button class="btn btn-ghost btn-sm" :disabled="itemsPage <= 1" @click="itemsPage--; loadItems()">上一页</button>
              <span class="t-caption">{{ itemsPage }} / {{ Math.ceil(itemsTotal / PAGE_SIZE) }}</span>
              <button class="btn btn-ghost btn-sm" :disabled="itemsPage * PAGE_SIZE >= itemsTotal" @click="itemsPage++; loadItems()">下一页</button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, useTemplateRef } from 'vue'
import { X, ClipboardList, Database, Upload } from 'lucide-vue-next'
import {
  listEvalSets, createEvalSet, deleteEvalSet,
  listEvalSetItems, bulkAddEvalSetItems, deleteEvalSetItem,
  uploadEvalSet,
} from '@/services/eval/evalApi'
import type { EvalSetRead, EvalSetItemRead } from '@/services/eval/evalApi'

const PAGE_SIZE = 20

// ─── Upload ────────────────────────────────────────────────────────────────
const uploadOpen = ref(false)
const uploading = ref(false)
const uploadError = ref('')
const uploadSuccess = ref('')
const uploadFile = ref<File | null>(null)
const uploadForm = ref({ name: '', description: '' })
const fileInputRef = ref<HTMLInputElement | null>(null)

const onFileChange = (e: Event) => {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  uploadFile.value = f
  if (!uploadForm.value.name) uploadForm.value.name = f.name.replace(/\.[^.]+$/, '')
}

const onDrop = (e: DragEvent) => {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  uploadFile.value = f
  if (!uploadForm.value.name) uploadForm.value.name = f.name.replace(/\.[^.]+$/, '')
}

const doUpload = async () => {
  uploadError.value = ''
  uploadSuccess.value = ''
  if (!uploadFile.value) return
  const name = uploadForm.value.name.trim() || uploadFile.value.name.replace(/\.[^.]+$/, '')
  uploading.value = true
  try {
    const res = await uploadEvalSet(uploadFile.value, name, uploadForm.value.description || undefined)
    uploadSuccess.value = res.overwritten
      ? `已覆盖数据集「${res.name}」，共 ${res.added} 题`
      : `已创建数据集「${res.name}」，共 ${res.added} 题`
    uploadFile.value = null
    uploadForm.value = { name: '', description: '' }
    if (fileInputRef.value) fileInputRef.value.value = ''
    await loadSets()
  } catch (e: any) {
    uploadError.value = e?.response?.data?.detail || '上传失败'
  } finally {
    uploading.value = false
  }
}

const loading = ref(false)
const sets = ref<EvalSetRead[]>([])
const fmtTime = (s: string) => s.replace('T', ' ').slice(0, 16)

const loadSets = async () => {
  loading.value = true
  try { sets.value = await listEvalSets() } finally { loading.value = false }
}

// ─── Create ────────────────────────────────────────────────────────────────
const createOpen = ref(false)
const createForm = ref({ name: '', description: '' })
const creating = ref(false)
const createError = ref('')

const openCreate = () => { createForm.value = { name: '', description: '' }; createError.value = ''; createOpen.value = true }

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.name.trim()) { createError.value = '名称不能为空'; return }
  creating.value = true
  try {
    await createEvalSet({ name: createForm.value.name.trim(), description: createForm.value.description || null })
    createOpen.value = false
    await loadSets()
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || '创建失败'
  } finally { creating.value = false }
}

const confirmDelete = async (s: EvalSetRead) => {
  if (!confirm(`确认删除数据集「${s.name}」？此操作不可恢复。`)) return
  await deleteEvalSet(s.id)
  await loadSets()
}

// ─── Items ─────────────────────────────────────────────────────────────────
const itemsOpen = ref(false)
const activeSet = ref<EvalSetRead | null>(null)
const items = ref<EvalSetItemRead[]>([])
const itemsTotal = ref(0)
const itemsPage = ref(1)
const loadingItems = ref(false)
const filterCategory = ref('')
const filterDifficulty = ref('')
const categories = ref<string[]>([])
const importJson = ref('')
const importError = ref('')
const importSuccess = ref('')
const importing = ref(false)

const openItems = async (s: EvalSetRead) => {
  activeSet.value = s; itemsPage.value = 1
  importJson.value = ''; importError.value = ''; importSuccess.value = ''
  filterCategory.value = ''; filterDifficulty.value = ''
  itemsOpen.value = true
  await loadItems()
}

const applyFilter = () => { itemsPage.value = 1; loadItems() }

const loadItems = async () => {
  if (!activeSet.value) return
  loadingItems.value = true
  try {
    const params: Record<string, any> = { page: itemsPage.value, page_size: PAGE_SIZE }
    if (filterCategory.value) params.category = filterCategory.value
    if (filterDifficulty.value) params.difficulty = filterDifficulty.value
    const resp = await listEvalSetItems(activeSet.value.id, params)
    items.value = resp.items
    itemsTotal.value = resp.total
    // collect unique categories for filter dropdown
    const cats = new Set(resp.items.map(i => i.category).filter(Boolean) as string[])
    cats.forEach(c => { if (!categories.value.includes(c)) categories.value.push(c) })
  } finally { loadingItems.value = false }
}

const doImport = async () => {
  importError.value = ''; importSuccess.value = ''
  if (!activeSet.value) return
  let parsed: any[]
  try {
    parsed = JSON.parse(importJson.value)
    if (!Array.isArray(parsed)) throw new Error('must be array')
  } catch {
    importError.value = 'JSON 格式错误，期望 [{question,ground_truth,...}]'
    return
  }
  importing.value = true
  try {
    const res = await bulkAddEvalSetItems(activeSet.value.id, { items: parsed })
    importSuccess.value = `成功导入 ${res.added} 条`
    importJson.value = ''
    await loadItems(); await loadSets()
    if (activeSet.value) activeSet.value = sets.value.find(s => s.id === activeSet.value!.id) ?? activeSet.value
  } catch (e: any) {
    importError.value = e?.response?.data?.detail || '导入失败'
  } finally { importing.value = false }
}

const deleteItem = async (itemId: number) => {
  if (!activeSet.value) return
  await deleteEvalSetItem(activeSet.value.id, itemId)
  await loadItems(); await loadSets()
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
.text-cell { max-width: 240px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; }
.kw-cell   { max-width: 120px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 11px; color: var(--c-text-2, #6b7280); }
.row-actions { display: flex; gap: 4px; }
.btn.danger { color: #dc2626; }

.filter-bar { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.input-sm { padding: 4px 8px; font-size: 12px; height: 32px; }

.badge-category { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 500; background: #f3f4f6; color: #374151; }
.badge-diff { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 600; }
.diff-简单 { background: #dcfce7; color: #15803d; }
.diff-中等 { background: #fef9c3; color: #a16207; }
.diff-困难 { background: #fee2e2; color: #dc2626; }

.drawer-wide { width: min(900px, 95vw); }
.import-box  { background: var(--c-surface-2, #f8f9fa); border-radius: 8px; padding: 14px; }
.code-area   { font-family: monospace; font-size: 12px; resize: vertical; }
.pagination  { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 16px; }
.loading-hint, .empty-hint { text-align: center; padding: 32px; color: #9ca3af; font-size: 13px; }

.upload-zone {
  border: 2px dashed var(--c-border, #e5e7eb);
  border-radius: 8px;
  padding: 20px;
  text-align: center;
  cursor: pointer;
  font-size: 13px;
  transition: border-color 0.15s, background 0.15s;
}
.upload-zone:hover { border-color: #6366f1; background: #f5f3ff; }
</style>
