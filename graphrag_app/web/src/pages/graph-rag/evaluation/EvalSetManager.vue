<template>
  <div class="eval-sets-page">
    <!-- 评估集列表 -->
    <div v-if="!activeSetId" class="page-stack">
      <div class="page-header">
        <div>
          <h1 class="page-title">评估数据集</h1>
          <p class="page-sub">管理用于评估 RAG 质量的问题集，支持 Excel 导入导出</p>
        </div>
        <div class="header-actions">
          <button class="btn-secondary btn-refresh" @click="loadSets">刷新</button>
          <button class="btn-primary" @click="openImportDialog">导入题目</button>
          <button class="btn-primary" @click="openCreateDialog">+ 新建数据集</button>
        </div>
      </div>

      <div class="card">
        <div v-if="loading" class="empty">加载中...</div>
        <div v-else-if="sets.length === 0" class="empty">暂无评估数据集，点击右上角新建</div>
        <table v-else class="data-table">
          <thead>
            <tr>
              <th>数据集名称</th>
              <th>描述</th>
              <th>题目数</th>
              <th>最后更新</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in sets" :key="s.id">
              <td class="name-cell">{{ s.name }}</td>
              <td class="desc-cell">{{ s.description || '-' }}</td>
              <td>{{ s.question_count }} 题</td>
              <td class="mono">{{ fmtDate(s.updated_at) }}</td>
              <td class="action-cell">
                <button class="btn-text" @click="openSet(s.id)">查看</button>
                <button class="btn-text" @click="openEditDialog(s)">编辑</button>
                <button class="btn-text" @click="doExport(s)">导出</button>
                <button class="btn-delete" @click="confirmDelete(s)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 题目管理（进入某个评估集后） -->
    <div v-else class="page-stack">
      <div class="page-header">
        <div class="breadcrumb-nav">
          <button class="btn-back" @click="closeSet">&larr; 返回数据集列表</button>
          <h1 class="page-title">{{ activeSet?.name }} <span class="q-count">{{ totalQ }} 题</span></h1>
          <p v-if="activeSet?.description" class="page-sub">{{ activeSet.description }}</p>
        </div>
      </div>

      <div class="filter-bar">
        <select v-model="filterCategory" class="form-input filter-select" @change="loadQuestions">
          <option value="">全部分类</option>
          <option v-for="c in categories" :key="c.value" :value="c.value">{{ c.label }}</option>
        </select>
        <span class="count-hint">显示 {{ questions.length }} / {{ totalQ }} 题</span>
      </div>

      <div class="card">
        <div v-if="qLoading" class="empty">加载中...</div>
        <table v-else class="data-table q-table">
          <colgroup>
            <col style="width:40px" />
            <col style="width:100px" />
            <col />
            <col style="width:15%" />
            <col style="width:22%" />
            <col style="width:64px" />
            <col style="width:80px" />
            <col style="width:10%" />
            <col style="width:90px" />
          </colgroup>
          <thead>
            <tr>
              <th>#</th>
              <th>分类</th>
              <th>问题</th>
              <th>关键词</th>
              <th>参考答案</th>
              <th>难度</th>
              <th>来源</th>
              <th>备注</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="questions.length === 0">
              <td class="empty-cell" colspan="9">暂无题目，可通过数据集列表中的「导入」添加</td>
            </tr>
            <tr v-for="(q, idx) in questions" :key="q.id">
              <td class="mono cell-index">{{ (qPage - 1) * qPageSize + idx + 1 }}</td>
              <td class="cell-fixed"><span class="tag">{{ CATEGORY_LABELS[q.category] || q.category || '-' }}</span></td>
              <td class="cell-ellipsis" :title="q.question">{{ q.question }}</td>
              <td class="cell-ellipsis cell-sm" :title="q.expected_keywords">{{ q.expected_keywords || '-' }}</td>
              <td class="cell-ellipsis" :title="q.reference_answer">{{ q.reference_answer || '-' }}</td>
              <td class="cell-fixed">{{ DIFFICULTY_LABELS[q.difficulty ?? ''] || q.difficulty || '-' }}</td>
              <td class="cell-fixed">{{ SOURCE_LABELS[q.source ?? ''] || q.source || '-' }}</td>
              <td class="cell-ellipsis cell-sm" :title="q.notes">{{ q.notes || '-' }}</td>
              <td class="action-cell">
                <button class="btn-text" @click="openEditQuestionDialog(q)">编辑</button>
                <button class="btn-delete" @click="confirmDeleteQuestion(q)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="totalQ > qPageSize" class="pagination">
          <button :disabled="qPage <= 1" @click="qPage--; loadQuestions()">上一页</button>
          <span>第 {{ qPage }} 页 / 共 {{ Math.ceil(totalQ / qPageSize) }} 页</span>
          <button :disabled="qPage >= Math.ceil(totalQ / qPageSize)" @click="qPage++; loadQuestions()">下一页</button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      :title="deleteTarget?.name ?? ''"
      :message="deleteTarget?.type === 'set'
        ? `确认删除数据集「${deleteTarget?.name}」及其全部 ${deleteTarget?.count ?? 0} 道题目？`
        : `确认删除题目「${deleteTarget?.name}」？`"
      :loading="deleteLoading"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null"
    />

    <!-- 新建/编辑数据集弹窗 -->
    <div v-if="setDialog.open" class="dialog-overlay">
      <div class="dialog">
        <h3 class="dialog-title">{{ setDialog.editId ? '编辑数据集' : '新建数据集' }}</h3>
        <p class="dialog-subtitle">{{ setDialog.editId ? '修改数据集的基本信息。' : '创建一个新的评估数据集，创建后可通过导入功能添加题目。' }}</p>
        <div class="dialog-form">
          <section class="dialog-section">
            <label class="form-label">名称 <span class="required">*</span></label>
            <input v-model="setDialog.name" class="form-input" placeholder="例：production_qa_v1" />
            <p class="field-help">数据集的唯一名称，建议使用英文+下划线命名。</p>
          </section>
          <section class="dialog-section">
            <label class="form-label">描述</label>
            <input v-model="setDialog.description" class="form-input" placeholder="可选，简要描述数据集用途" />
          </section>
          <div v-if="setDialog.error" class="form-error-banner">{{ setDialog.error }}</div>
        </div>
        <div class="dialog-actions">
          <button class="btn-secondary" @click="setDialog.open = false">取消</button>
          <button class="btn-primary" :disabled="setDialog.saving" @click="saveSet">
            {{ setDialog.saving ? '保存中...' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 导入题目弹窗（针对特定数据集） -->
    <div v-if="importDialog.open" class="dialog-overlay">
      <div class="dialog dialog-wide">
        <h3 class="dialog-title">导入题目</h3>
        <p class="dialog-subtitle">将 Excel 文件中的题目导入到指定评估数据集中。</p>
        <div class="dialog-form">
          <section class="dialog-section">
            <h4 class="section-title">目标数据集</h4>
            <label class="form-label">选择数据集 <span class="required">*</span></label>
            <div class="search-select">
              <input
                v-model="importSetSearch"
                class="form-input"
                type="text"
                autocomplete="off"
                placeholder="搜索并选择数据集..."
                @focus="handleImportSetFocus"
                @input="showImportSetOptions = true"
                @blur="handleImportSetBlur"
              />
              <div v-if="showImportSetOptions" class="search-select-menu">
                <button
                  v-for="s in filteredImportSets"
                  :key="s.id"
                  type="button"
                  class="search-select-option"
                  @mousedown.prevent="selectImportSet(s)"
                >
                  <span class="search-select-primary">{{ s.name }}（{{ s.question_count }} 题）</span>
                </button>
                <div v-if="filteredImportSets.length === 0" class="search-select-empty">
                  未找到匹配的数据集
                </div>
              </div>
            </div>
          </section>
          <section class="dialog-section">
            <h4 class="section-title">上传文件</h4>
            <label class="form-label">选择 Excel 文件 <span class="required">*</span></label>
            <div
              :class="['file-upload-area', { 'is-selected': !!importDialog.file }]"
              @click="triggerFileSelect"
            >
              <div class="file-upload-inner">
                <div class="file-icon-shell">
                  <svg class="file-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                    <path d="M12 16V4m0 0l-4 4m4-4l4 4"/>
                    <path d="M2 17l.621 2.485A2 2 0 0 0 4.561 21h14.878a2 2 0 0 0 1.94-1.515L22 17"/>
                  </svg>
                </div>
                <div class="file-copy">
                  <span class="file-title">
                    {{ importDialog.file ? importDialog.file.name : '选择 Excel 文件' }}
                  </span>
                  <span class="file-text">
                    {{
                      importDialog.file
                        ? `${formatFileSize(importDialog.file.size)} · 点击重新选择文件`
                        : '支持 .xlsx / .xls，建议使用模板后再导入'
                    }}
                  </span>
                </div>
              </div>
            </div>
            <input ref="fileInputRef" type="file" style="display:none" accept=".xlsx,.xls" @change="onFileSelected" />
            <div class="template-row">
              <span class="field-help">首次导入请先</span>
              <button type="button" class="btn-link" @click="handleTemplateDownload">下载导入模板</button>
            </div>
          </section>
          <section class="dialog-section">
            <h4 class="section-title">格式说明</h4>
            <p class="field-help">必填列：<strong>问题</strong>（question）、<strong>期望关键词</strong>（expected_keywords）、<strong>参考答案</strong>（reference_answer）</p>
            <p class="field-help">可选列：<strong>分类</strong>（category）、<strong>难度</strong>（difficulty）、<strong>来源</strong>（source）、备注（notes）</p>
            <p class="field-help">分类为自由文本，可自行定义；难度、来源请从下拉列表中选择</p>
          </section>
          <div v-if="importDialog.result" :class="['import-msg', importDialog.result.ok ? 'ok' : 'err']">
            {{ importDialog.result.text }}
          </div>
          <div v-if="importDialog.error" class="form-error-banner">{{ importDialog.error }}</div>
        </div>
        <div class="dialog-actions">
          <button class="btn-secondary" @click="importDialog.open = false">取消</button>
          <button class="btn-primary" :disabled="importDialog.saving || !importDialog.file" @click="doImport">
            {{ importDialog.saving ? '导入中...' : '开始导入' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 编辑题目弹窗 -->
    <div v-if="qDialog.open" class="dialog-overlay">
      <div class="dialog dialog-wide">
        <h3 class="dialog-title">编辑题目</h3>
        <p class="dialog-subtitle">修改导入题目的详细信息。</p>
        <div class="dialog-form">
          <section class="dialog-section">
            <div class="form-grid">
              <div>
                <label class="form-label">分类</label>
                <input v-model="qDialog.category" class="form-input" type="text" placeholder="自定义分类，如：人物认知、丹药炼制" />
              </div>
              <div>
                <label class="form-label">难度</label>
                <select v-model="qDialog.difficulty" class="form-input">
                  <option value="">不设置</option>
                  <option value="easy">简单</option>
                  <option value="medium">中等</option>
                  <option value="hard">困难</option>
                </select>
              </div>
            </div>
          </section>
          <section class="dialog-section">
            <label class="form-label">问题 <span class="required">*</span></label>
            <textarea v-model="qDialog.question" class="form-input" rows="3" placeholder="输入问题文本" />
          </section>
          <section class="dialog-section">
            <label class="form-label">期望关键词（逗号分隔）</label>
            <input v-model="qDialog.expected_keywords" class="form-input" placeholder="关键词1,关键词2" />
          </section>
          <section class="dialog-section">
            <label class="form-label">参考答案</label>
            <textarea v-model="qDialog.reference_answer" class="form-input" rows="3" placeholder="输入参考答案" />
          </section>
          <section class="dialog-section">
            <label class="form-label">来源</label>
            <input v-model="qDialog.source" class="form-input" placeholder="manual / HotpotQA / 自定义" />
          </section>
          <section class="dialog-section">
            <label class="form-label">备注</label>
            <textarea v-model="qDialog.notes" class="form-input" rows="3" placeholder="补充说明、适用范围或标注信息" />
          </section>
          <div v-if="qDialog.error" class="form-error-banner">{{ qDialog.error }}</div>
        </div>
        <div class="dialog-actions">
          <button class="btn-secondary" @click="qDialog.open = false">取消</button>
          <button class="btn-primary" :disabled="qDialog.saving" @click="saveQuestion">
            {{ qDialog.saving ? '保存中...' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  listEvalSets, createEvalSet, updateEvalSet, deleteEvalSet,
  listQuestions, updateQuestion, deleteQuestion,
  importExcel, exportExcel, downloadTemplate,
  type EvalSetInfo,
  type EvalQuestionInfo,
} from '@/services/evaluation/evalSetApi'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'

const route = useRoute()
const router = useRouter()

// ── 评估集列表状态 ─────────────────────────────────────────────────────────────
const sets = ref<EvalSetInfo[]>([])
const loading = ref(false)

async function loadSets() {
  loading.value = true
  try {
    const res = await listEvalSets()
    sets.value = res.items
    await syncActiveSetFromRoute()
  } catch {
    sets.value = []
    activeSetId.value = null
  } finally {
    loading.value = false
  }
}

// ── 题目列表状态 ──────────────────────────────────────────────────────────────
const activeSetId = ref<number | null>(null)
const activeSet = computed(() => sets.value.find(s => s.id === activeSetId.value) || null)
const questions = ref<EvalQuestionInfo[]>([])
const totalQ = ref(0)
const qPage = ref(1)
const qPageSize = 100
const qLoading = ref(false)
const filterCategory = ref('')
const categories = [
  { value: 'concept', label: '概念理解' },
  { value: 'technical', label: '技术细节' },
  { value: 'application', label: '实际应用' },
]

async function loadQuestions() {
  if (!activeSetId.value) return
  qLoading.value = true
  try {
    const res = await listQuestions(activeSetId.value, qPage.value, qPageSize, filterCategory.value || undefined)
    questions.value = res.items
    totalQ.value = res.total
  } catch {
    questions.value = []
    totalQ.value = 0
  } finally {
    qLoading.value = false
  }
}

function getRouteSetId() {
  const raw = route.query.set
  const value = Array.isArray(raw) ? raw[0] : raw
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

async function syncActiveSetFromRoute() {
  const nextSetId = getRouteSetId()
  if (!nextSetId) {
    activeSetId.value = null
    questions.value = []
    totalQ.value = 0
    qPage.value = 1
    filterCategory.value = ''
    return
  }

  const targetSet = sets.value.find(set => set.id === nextSetId)
  if (!targetSet) {
    activeSetId.value = null
    return
  }

  const changed = activeSetId.value !== nextSetId
  activeSetId.value = nextSetId

  if (changed) {
    qPage.value = 1
    filterCategory.value = ''
  }

  await loadQuestions()
}

function openSet(id: number) {
  router.push({
    name: 'EvalSetManager',
    query: { set: String(id) },
  })
}

function closeSet() {
  router.push({
    name: 'EvalSetManager',
    query: {},
  })
}

// ── 导入（针对特定数据集）──────────────────────────────────────────────────────
const importDialog = ref({
  open: false,
  setId: 0,
  setName: '',
  file: null as File | null,
  result: null as { ok: boolean; text: string } | null,
  error: '',
  saving: false,
})
const fileInputRef = ref<HTMLInputElement | null>(null)

function openImportDialog() {
  const firstSet = sets.value[0] || null
  importDialog.value = {
    open: true,
    setId: firstSet?.id || 0,
    setName: firstSet?.name || '',
    file: null,
    result: null,
    error: '',
    saving: false
  }
  importSetSearch.value = firstSet ? `${firstSet.name}（${firstSet.question_count} 题）` : ''
  showImportSetOptions.value = false
}

const importSetSearch = ref('')
const showImportSetOptions = ref(false)

const filteredImportSets = computed(() => {
  const keyword = importSetSearch.value.trim().toLowerCase()
  if (!keyword) return sets.value
  return sets.value.filter(s => (
    s.name.toLowerCase().includes(keyword) ||
    `${s.question_count}`.includes(keyword)
  ))
})

function handleImportSetFocus() {
  if (importDialog.value.setId) {
    const selected = sets.value.find(s => s.id === importDialog.value.setId)
    if (selected && importSetSearch.value === `${selected.name}（${selected.question_count} 题）`) {
      importSetSearch.value = ''
    }
  }
  showImportSetOptions.value = true
}

function handleImportSetBlur() {
  window.setTimeout(() => {
    showImportSetOptions.value = false
    if (importDialog.value.setId) {
      const selected = sets.value.find(s => s.id === importDialog.value.setId)
      importSetSearch.value = selected ? `${selected.name}（${selected.question_count} 题）` : ''
    } else {
      importSetSearch.value = ''
    }
  }, 120)
}

function selectImportSet(s: EvalSetInfo) {
  importDialog.value.setId = s.id
  importDialog.value.setName = s.name
  importSetSearch.value = `${s.name}（${s.question_count} 题）`
  showImportSetOptions.value = false
}

function triggerFileSelect() {
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
    fileInputRef.value.click()
  }
}

function onFileSelected(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  importDialog.value.file = file || null
  importDialog.value.error = ''
}

async function doImport() {
  const d = importDialog.value
  const targetSet = sets.value.find(set => set.id === d.setId) || null
  d.setName = targetSet?.name || ''
  if (!d.setId) {
    d.error = '请选择目标数据集'
    return
  }
  if (!d.file) {
    d.error = '请选择文件'
    return
  }
  const ext = d.file.name.split('.').pop()?.toLowerCase() || ''
  if (!['xlsx', 'xls'].includes(ext)) {
    d.error = '文件格式不匹配，请选择 .xlsx 或 .xls 文件'
    return
  }
  d.saving = true
  d.error = ''
  d.result = null
  try {
    const res = await importExcel(d.setId, d.file)
    d.result = {
      ok: true,
      text: `导入成功：${res.imported} 题${res.errors.length ? `（${res.errors.length} 行跳过）` : ''}`
    }
    await loadSets()
    if (activeSetId.value === d.setId) await loadQuestions()
  } catch (err: any) {
    d.result = { ok: false, text: `导入失败：${err?.response?.data?.detail || err?.message || '未知错误'}` }
  } finally {
    d.saving = false
  }
}

// ── 导出（针对特定数据集，直接下载）──────────────────────────────────────────────
async function doExport(s: EvalSetInfo) {
  try {
    await exportExcel(s.id, `${s.name}.xlsx`)
  } catch (err: any) {
    alert(err?.response?.data?.detail || '导出失败')
  }
}

async function handleTemplateDownload() {
  try {
    await downloadTemplate('eval_template.xlsx')
  } catch (err: any) {
    alert(err?.response?.data?.detail || '模板下载失败')
  }
}

// ── 数据集弹窗 ──────────────────────────────────────────────────────────────
const setDialog = ref({
  open: false,
  editId: null as number | null,
  name: '',
  description: '',
  error: '',
  saving: false,
})

function openCreateDialog() {
  setDialog.value = { open: true, editId: null, name: '', description: '', error: '', saving: false }
}

function openEditDialog(s: EvalSetInfo) {
  setDialog.value = { open: true, editId: s.id, name: s.name, description: s.description || '', error: '', saving: false }
}

async function saveSet() {
  if (!setDialog.value.name.trim()) {
    setDialog.value.error = '名称不能为空'
    return
  }
  setDialog.value.saving = true
  setDialog.value.error = ''
  try {
    if (setDialog.value.editId) {
      await updateEvalSet(setDialog.value.editId, { name: setDialog.value.name, description: setDialog.value.description || null })
    } else {
      await createEvalSet({ name: setDialog.value.name, description: setDialog.value.description || null })
    }
    setDialog.value.open = false
    await loadSets()
  } catch (err: any) {
    setDialog.value.error = err?.response?.data?.detail || '保存失败'
  } finally {
    setDialog.value.saving = false
  }
}

// ── 删除确认 ────────────────────────────────────────────────────────────────
const showDeleteDialog = ref(false)
const deleteTarget = ref<{ type: 'set' | 'question', id: number, name: string, count?: number } | null>(null)
const deleteLoading = ref(false)

function confirmDelete(s: EvalSetInfo) {
  deleteTarget.value = { type: 'set', id: s.id, name: s.name, count: s.question_count }
  showDeleteDialog.value = true
}

function confirmDeleteQuestion(q: EvalQuestionInfo) {
  deleteTarget.value = { type: 'question', id: q.id, name: q.question }
  showDeleteDialog.value = true
}

async function handleDeleteConfirm() {
  if (!deleteTarget.value) return
  deleteLoading.value = true
  try {
    if (deleteTarget.value.type === 'set') {
      await deleteEvalSet(deleteTarget.value.id)
      await loadSets()
    } else {
      if (!activeSetId.value) return
      await deleteQuestion(activeSetId.value, deleteTarget.value.id)
      await loadQuestions()
      await loadSets()
    }
    showDeleteDialog.value = false
    deleteTarget.value = null
  } catch {
    alert('删除失败')
  } finally {
    deleteLoading.value = false
  }
}

// ── 编辑题目弹窗 ─────────────────────────────────────────────────────────────
const qDialog = ref({
  open: false,
  editId: null as number | null,
  category: '',
  question: '',
  expected_keywords: '',
  reference_answer: '',
  difficulty: '',
  source: '',
  notes: '',
  error: '',
  saving: false,
})

function openEditQuestionDialog(q: EvalQuestionInfo) {
  qDialog.value = {
    open: true,
    editId: q.id,
    category: q.category || '',
    question: q.question,
    expected_keywords: q.expected_keywords || '',
    reference_answer: q.reference_answer || '',
    difficulty: q.difficulty || '',
    source: q.source || '',
    notes: q.notes || '',
    error: '',
    saving: false,
  }
}

async function saveQuestion() {
  if (!qDialog.value.question.trim()) {
    qDialog.value.error = '问题不能为空'
    return
  }
  if (!activeSetId.value || !qDialog.value.editId) return
  qDialog.value.saving = true
  qDialog.value.error = ''
  try {
    await updateQuestion(activeSetId.value, qDialog.value.editId, {
      category: qDialog.value.category,
      question: qDialog.value.question,
      expected_keywords: qDialog.value.expected_keywords,
      reference_answer: qDialog.value.reference_answer,
      difficulty: qDialog.value.difficulty || null,
      source: qDialog.value.source || null,
      notes: qDialog.value.notes || null,
    })
    qDialog.value.open = false
    await loadQuestions()
    await loadSets()
  } catch (err: any) {
    qDialog.value.error = err?.response?.data?.detail || '保存失败'
  } finally {
    qDialog.value.saving = false
  }
}

// ── 工具函数 ──────────────────────────────────────────────────────────────────
function fmtDate(d?: string | null) {
  if (!d) return '-'
  return d.slice(0, 16).replace('T', ' ')
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(2)} MB`
}

const CATEGORY_LABELS: Record<string, string> = {
  concept: '概念理解', factual: '事实查询', technical: '技术细节',
  application: '实际应用', procedural: '流程操作',
}
const DIFFICULTY_LABELS: Record<string, string> = { easy: '简单', medium: '中等', hard: '困难' }
const SOURCE_LABELS: Record<string, string> = { manual: '手动录入', auto_generated: '自动生成', imported: '外部导入' }

watch(
  () => route.query.set,
  () => {
    void syncActiveSetFromRoute()
  }
)

onMounted(() => {
  void loadSets()
})
</script>

<style scoped>
.eval-sets-page {
  --surface: #ffffff;
  --surface-muted: #f7f7f5;
  --surface-soft: #fbfbfa;
  --border: #dfdfd8;
  --border-strong: #171717;
  --text: #111111;
  --text-muted: #5e5e56;
  --shadow: 0 18px 48px rgba(0, 0, 0, 0.06);
  margin: 0 auto;
  padding: 28px 24px 40px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-stack { display: flex; flex-direction: column; gap: 20px; }

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 22px 24px;
  border: 1px solid var(--border-strong);
  border-radius: 24px;
  background:
    radial-gradient(circle at top right, rgba(0, 0, 0, 0.05), transparent 28%),
    linear-gradient(180deg, #ffffff 0%, #f7f7f5 100%);
  box-shadow: var(--shadow);
}

.page-title { margin: 0 0 4px; font-size: 28px; font-weight: 700; letter-spacing: -0.03em; color: var(--text); }
.page-sub { margin: 0; font-size: 14px; line-height: 1.6; color: var(--text-muted); }
.q-count { font-size: 14px; font-weight: 500; color: var(--text-muted); margin-left: 8px; }

.breadcrumb-nav { flex: 1; }
.btn-back {
  min-height: 40px;
  padding: 10px 14px;
  border: 1px solid #dbeafe;
  border-radius: 12px;
  background: #f8fbff;
  color: #1d4ed8;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
  transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease;
}
.btn-back:hover {
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
}

.header-actions { display: flex; gap: 10px; align-items: center; }

.card { background: var(--surface); border: 1px solid var(--border); border-radius: 22px; padding: 18px 20px; box-shadow: var(--shadow); }
.empty { padding: 40px 20px; text-align: center; color: var(--text-muted); font-size: 13px; line-height: 1.7; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.q-table { table-layout: fixed; }
.data-table th { text-align: left; padding: 12px 10px; border-bottom: 1px solid var(--border); color: var(--text-muted); font-weight: 600; white-space: nowrap; background: var(--surface-soft); }
.data-table td { padding: 10px 10px; border-bottom: 1px solid #ededeb; vertical-align: middle; color: var(--text); }
.empty-cell { padding: 56px 16px !important; text-align: center; color: var(--text-muted); font-size: 13px; line-height: 1.7; }
.name-cell { font-weight: 700; }
.desc-cell { color: var(--text-muted); }
.action-cell { white-space: nowrap; display: flex; gap: 8px; }
.mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; color: #7a7a72; }
.cell-index { width: 36px; text-align: center; white-space: nowrap; }
.cell-fixed { white-space: nowrap; }
.cell-ellipsis { max-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cell-sm { font-size: 12px; color: #4f4f48; }

.tag { display: inline-block; padding: 3px 9px; background: var(--surface-muted); color: var(--text-muted); border: 1px solid var(--border); border-radius: 999px; font-size: 11px; font-weight: 600; }

.filter-bar { display: flex; align-items: center; gap: 12px; }
.filter-select { min-width: auto; width: auto; max-width: 140px; }
.count-hint { font-size: 12px; color: var(--text-muted); }

/* 按钮 */
.btn-primary,
.btn-secondary,
.btn-text,
.btn-delete {
  border-radius: 12px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, color 0.18s ease;
}

.btn-primary {
  min-height: 40px;
  padding: 10px 16px;
  border: 1px solid #111111;
  background: #111111;
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.btn-primary:hover:not(:disabled) { background: #262626; }
.btn-primary:disabled { opacity: 0.55; cursor: not-allowed; }

.btn-secondary,
.btn-text {
  padding: 10px 14px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
}
.btn-secondary {
  min-height: 40px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.btn-secondary:hover { border-color: var(--border-strong); }
.btn-refresh {
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
}
.btn-refresh:hover {
  border-color: #93c5fd;
  background: #dbeafe;
  color: #1d4ed8;
}
.btn-text { padding: 4px 8px; border: none; background: none; color: var(--text); }
.btn-text:hover { color: var(--border-strong); }

.btn-delete {
  padding: 4px 8px;
  border: none;
  background: none;
  color: #b43a3a;
  font-size: 13px;
}
.btn-delete:hover { color: #dc2626; }

/* 导入结果 */
.import-msg { padding: 10px 14px; border-radius: 14px; font-size: 13px; }
.import-msg.ok { background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; }
.import-msg.err { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }

.pagination { display: flex; align-items: center; gap: 12px; padding: 12px 0 0; justify-content: flex-end; font-size: 13px; }
.pagination button { padding: 8px 12px; border: 1px solid var(--border); border-radius: 12px; background: #fff; cursor: pointer; color: var(--text); font-size: 13px; }
.pagination button:disabled { opacity: 0.4; cursor: not-allowed; }

/* 文件上传 */
.file-upload-area {
  border: 2px dashed #d8ddd4;
  border-radius: 18px;
  padding: 18px 16px;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
  background:
    linear-gradient(180deg, #fcfcfa 0%, #f7f7f3 100%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8);
}
.file-upload-area:hover {
  border-color: #9db9ff;
  background: linear-gradient(180deg, #f8fbff 0%, #eef5ff 100%);
  box-shadow: 0 10px 26px rgba(37, 99, 235, 0.08);
  transform: translateY(-1px);
}
.file-upload-area.is-selected {
  border-color: #7aa2ff;
  background:
    radial-gradient(circle at top right, rgba(96, 165, 250, 0.16), transparent 35%),
    linear-gradient(180deg, #f8fbff 0%, #eef5ff 100%);
  box-shadow: 0 14px 34px rgba(37, 99, 235, 0.12);
}
.file-upload-inner {
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 56px;
}
.file-icon-shell {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #ffffff;
  border: 1px solid rgba(148, 163, 184, 0.24);
  box-shadow: 0 8px 16px rgba(15, 23, 42, 0.06);
  flex: 0 0 auto;
}
.file-upload-area.is-selected .file-icon-shell {
  border-color: rgba(59, 130, 246, 0.24);
  background: linear-gradient(180deg, #ffffff 0%, #f6f9ff 100%);
}
.file-icon { width: 22px; height: 22px; color: #64748b; }
.file-upload-area.is-selected .file-icon { color: #2563eb; }
.file-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.file-title {
  display: block;
  font-size: 14px;
  line-height: 1.4;
  color: var(--text);
  font-weight: 700;
  word-break: break-word;
}
.file-text {
  font-size: 12px;
  color: var(--text-muted);
  font-weight: 500;
  line-height: 1.45;
}

.template-row { display: flex; align-items: center; gap: 6px; margin-top: 8px; }
.btn-link { font-size: 12px; font-weight: 600; color: #2563eb; text-decoration: underline; cursor: pointer; border: none; background: none; }
.btn-link:hover { color: #1d4ed8; }

/* ── 弹窗（对齐 EvalHistory 风格）────────────────────────────────────────── */
.dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(15, 15, 15, 0.42);
  backdrop-filter: blur(6px);
}

.dialog {
  width: min(640px, 100%);
  max-height: calc(100vh - 48px);
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 28px;
  background: #ffffff;
  box-shadow: 0 32px 80px rgba(0, 0, 0, 0.18);
  padding: 30px 32px;
}

.dialog-wide { width: min(780px, 100%); }

.dialog-title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--text);
}

.dialog-subtitle {
  margin: 10px 0 0;
  color: var(--text-muted);
  font-size: 13px;
  line-height: 1.6;
}

.dialog-form { margin-top: 22px; display: flex; flex-direction: column; gap: 14px; }

.dialog-section {
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: 18px;
  background: var(--surface-soft);
}

.section-title {
  margin: 0 0 12px;
  font-size: 13px;
  font-weight: 700;
  color: var(--text);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.form-label {
  display: block;
  margin-bottom: 7px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text);
}

.form-input {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 12px;
  font-size: 13px;
  color: var(--text);
  background: #ffffff;
  box-sizing: border-box;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.form-input:focus {
  outline: none;
  border-color: var(--border-strong);
  box-shadow: 0 0 0 3px rgba(17, 17, 17, 0.08);
}
.form-input::placeholder { color: #a1a1a1; }

.field-help {
  margin: 6px 0 0;
  font-size: 11px;
  line-height: 1.45;
  color: var(--text-muted);
}

.required { color: #dc2626; }

.form-error-banner {
  padding: 12px 14px;
  border: 1px solid #e7c9c9;
  border-radius: 14px;
  background: #fff5f5;
  color: #b43a3a;
  font-size: 13px;
}

.dialog-actions {
  margin-top: 24px;
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

@media (max-width: 760px) {
  .eval-sets-page { padding: 22px 16px 32px; }
  .page-stack { gap: 16px; }
  .page-header, .card, .dialog { border-radius: 18px; }
  .form-grid { grid-template-columns: 1fr; }
  .dialog { padding: 22px 18px; }
  .dialog-actions { flex-direction: column-reverse; }
  .dialog-actions .btn-primary,
  .dialog-actions .btn-secondary { width: 100%; }
}

/* search-select（参考 EvalHistory 风格） */
.search-select {
  position: relative;
}
.search-select-menu {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 5;
  max-height: 240px;
  overflow: auto;
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 14px 28px rgba(0, 0, 0, 0.08);
}
.search-select-option {
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--text);
  text-align: left;
  cursor: pointer;
  font-size: inherit;
}
.search-select-option:hover {
  background: var(--surface-soft);
}
.search-select-primary {
  word-break: break-word;
}
.search-select-empty {
  padding: 10px 12px;
  font-size: 11px;
  color: var(--text-muted);
}
</style>
