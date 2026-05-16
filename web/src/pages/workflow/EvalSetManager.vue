<template>
  <div class="eval-sets-page">
    <!-- 评估集列表 -->
    <div v-if="!activeSetId">
      <div class="page-header">
        <div>
          <h1 class="page-title">评估数据集</h1>
          <p class="page-sub">管理用于评估 RAG 质量的问题集，支持 CSV / Excel 导入</p>
        </div>
        <button class="btn btn-primary" @click="openCreateDialog">+ 新建数据集</button>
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
                <button class="btn btn-sm" @click="openSet(s.id)">查看题目</button>
                <button class="btn btn-sm" @click="openEditDialog(s)">编辑</button>
                <button class="btn btn-sm btn-danger" @click="confirmDelete(s)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 题目管理（进入某个评估集后） -->
    <div v-else>
      <div class="page-header">
        <div class="breadcrumb-nav">
          <button class="btn-back" @click="closeSet">← 返回数据集列表</button>
          <h1 class="page-title">{{ activeSet?.name }} <span class="q-count">{{ totalQ }} 题</span></h1>
          <p v-if="activeSet?.description" class="page-sub">{{ activeSet.description }}</p>
        </div>
        <div class="toolbar-actions">
          <button class="btn btn-sm" @click="triggerImport('csv')">导入 CSV</button>
          <button class="btn btn-sm" @click="triggerImport('excel')">导入 Excel</button>
          <a :href="exportUrl" class="btn btn-sm" download>导出 CSV</a>
          <button class="btn btn-primary btn-sm" @click="openCreateQuestionDialog">+ 新增题目</button>
        </div>
      </div>

      <!-- 隐藏文件输入 -->
      <input ref="fileInputRef" type="file" style="display:none" @change="onFileSelected" />

      <!-- 导入结果提示 -->
      <div v-if="importMsg" :class="['import-msg', importMsg.ok ? 'ok' : 'err']">
        {{ importMsg.text }}
        <button @click="importMsg = null">×</button>
      </div>

      <!-- 分类筛选 -->
      <div class="filter-bar">
        <select v-model="filterCategory" class="select-sm" @change="loadQuestions">
          <option value="">全部分类</option>
          <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
        </select>
        <span class="count-hint">显示 {{ questions.length }} / {{ totalQ }} 题</span>
      </div>

      <div class="card">
        <div v-if="qLoading" class="empty">加载中...</div>
        <div v-else-if="questions.length === 0" class="empty">
          暂无题目，请导入 CSV / Excel 或手动新增
        </div>
        <table v-else class="data-table q-table">
          <thead>
            <tr>
              <th>#</th>
              <th>分类</th>
              <th>问题</th>
              <th>关键词</th>
              <th>难度</th>
              <th>来源</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(q, idx) in questions" :key="q.id">
              <td class="mono">{{ (qPage - 1) * qPageSize + idx + 1 }}</td>
              <td><span class="tag">{{ q.category || '-' }}</span></td>
              <td class="q-cell" :title="q.question">{{ truncate(q.question, 60) }}</td>
              <td class="kw-cell">{{ truncate(q.expected_keywords, 40) }}</td>
              <td>{{ q.difficulty || '-' }}</td>
              <td class="mono">{{ q.source || '-' }}</td>
              <td class="action-cell">
                <button class="btn btn-sm" @click="openEditQuestionDialog(q)">编辑</button>
                <button class="btn btn-sm btn-danger" @click="confirmDeleteQuestion(q)">删除</button>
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

    <!-- 新建/编辑数据集对话框 -->
    <Teleport to="body">
      <div v-if="setDialog.open" class="dialog-mask" @click.self="setDialog.open = false">
        <div class="dialog">
          <div class="dialog-head">
            <span class="dialog-title">{{ setDialog.editId ? '编辑数据集' : '新建数据集' }}</span>
            <button class="btn-close" @click="setDialog.open = false">×</button>
          </div>
          <div class="dialog-body stack-4">
            <label class="stack-3">
              <span class="field-label">名称 <span class="required">*</span></span>
              <input v-model="setDialog.name" class="input" placeholder="例：production_qa_v1" />
            </label>
            <label class="stack-3">
              <span class="field-label">描述</span>
              <input v-model="setDialog.description" class="input" placeholder="可选" />
            </label>
            <div v-if="setDialog.error" class="field-error">{{ setDialog.error }}</div>
          </div>
          <div class="dialog-foot">
            <button class="btn btn-ghost" @click="setDialog.open = false">取消</button>
            <button class="btn btn-primary" :disabled="setDialog.saving" @click="saveSet">
              {{ setDialog.saving ? '保存中...' : '保存' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- 新建/编辑题目对话框 -->
    <Teleport to="body">
      <div v-if="qDialog.open" class="dialog-mask" @click.self="qDialog.open = false">
        <div class="dialog dialog-wide">
          <div class="dialog-head">
            <span class="dialog-title">{{ qDialog.editId ? '编辑题目' : '新增题目' }}</span>
            <button class="btn-close" @click="qDialog.open = false">×</button>
          </div>
          <div class="dialog-body stack-4">
            <div class="form-row">
              <label class="stack-3 flex-1">
                <span class="field-label">分类</span>
                <input v-model="qDialog.category" class="input" placeholder="concept / technical / application" />
              </label>
              <label class="stack-3 w-120">
                <span class="field-label">难度</span>
                <select v-model="qDialog.difficulty" class="input">
                  <option value="">不设置</option>
                  <option value="easy">easy</option>
                  <option value="medium">medium</option>
                  <option value="hard">hard</option>
                </select>
              </label>
            </div>
            <label class="stack-3">
              <span class="field-label">问题 <span class="required">*</span></span>
              <textarea v-model="qDialog.question" class="input textarea" rows="3" placeholder="输入问题文本" />
            </label>
            <label class="stack-3">
              <span class="field-label">期望关键词（逗号分隔）</span>
              <input v-model="qDialog.expected_keywords" class="input" placeholder="关键词1,关键词2" />
            </label>
            <label class="stack-3">
              <span class="field-label">参考答案</span>
              <textarea v-model="qDialog.reference_answer" class="input textarea" rows="3" placeholder="输入参考答案" />
            </label>
            <label class="stack-3">
              <span class="field-label">来源</span>
              <input v-model="qDialog.source" class="input" placeholder="manual / HotpotQA / 自定义" />
            </label>
            <div v-if="qDialog.error" class="field-error">{{ qDialog.error }}</div>
          </div>
          <div class="dialog-foot">
            <button class="btn btn-ghost" @click="qDialog.open = false">取消</button>
            <button class="btn btn-primary" :disabled="qDialog.saving" @click="saveQuestion">
              {{ qDialog.saving ? '保存中...' : '保存' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import {
  listEvalSets, createEvalSet, updateEvalSet, deleteEvalSet,
  listQuestions, createQuestion, updateQuestion, deleteQuestion,
  importCsv, importExcel, exportCsvUrl,
  type EvalSetInfo, type EvalQuestionInfo,
} from '@/services/evalSetApi'

// ── 评估集列表状态 ─────────────────────────────────────────────────────────────
const sets = ref<EvalSetInfo[]>([])
const loading = ref(false)

async function loadSets() {
  loading.value = true
  try {
    const res = await listEvalSets()
    sets.value = res.items
  } catch {
    sets.value = []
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
const categories = ['concept', 'technical', 'application']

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

function openSet(id: number) {
  activeSetId.value = id
  qPage.value = 1
  filterCategory.value = ''
  loadQuestions()
}

function closeSet() {
  activeSetId.value = null
  loadSets()
}

const exportUrl = computed(() => activeSetId.value ? exportCsvUrl(activeSetId.value) : '#')

// ── 文件导入 ──────────────────────────────────────────────────────────────────
const fileInputRef = ref<HTMLInputElement | null>(null)
const importType = ref<'csv' | 'excel'>('csv')
const importMsg = ref<{ ok: boolean; text: string } | null>(null)

function triggerImport(type: 'csv' | 'excel') {
  importType.value = type
  if (fileInputRef.value) {
    fileInputRef.value.accept = type === 'csv' ? '.csv' : '.xlsx,.xls'
    fileInputRef.value.value = ''
    fileInputRef.value.click()
  }
}

async function onFileSelected(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file || !activeSetId.value) return
  importMsg.value = null
  try {
    const fn = importType.value === 'csv' ? importCsv : importExcel
    const res = await fn(activeSetId.value, file)
    importMsg.value = {
      ok: true,
      text: `导入成功：${res.imported} 题${res.errors.length ? `（${res.errors.length} 行跳过）` : ''}`
    }
    await loadQuestions()
    await loadSets()
  } catch (err: any) {
    importMsg.value = { ok: false, text: `导入失败：${err?.response?.data?.detail || err?.message || '未知错误'}` }
  }
}

// ── 数据集对话框 ──────────────────────────────────────────────────────────────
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

async function confirmDelete(s: EvalSetInfo) {
  if (!confirm(`确认删除数据集「${s.name}」及其全部 ${s.question_count} 道题目？`)) return
  try {
    await deleteEvalSet(s.id)
    await loadSets()
  } catch {
    alert('删除失败')
  }
}

// ── 题目对话框 ────────────────────────────────────────────────────────────────
const qDialog = ref({
  open: false,
  editId: null as number | null,
  category: '',
  question: '',
  expected_keywords: '',
  reference_answer: '',
  difficulty: '',
  source: '',
  error: '',
  saving: false,
})

function openCreateQuestionDialog() {
  qDialog.value = { open: true, editId: null, category: '', question: '', expected_keywords: '', reference_answer: '', difficulty: '', source: '', error: '', saving: false }
}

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
    error: '',
    saving: false,
  }
}

async function saveQuestion() {
  if (!qDialog.value.question.trim()) {
    qDialog.value.error = '问题不能为空'
    return
  }
  if (!activeSetId.value) return
  qDialog.value.saving = true
  qDialog.value.error = ''
  try {
    const payload = {
      category: qDialog.value.category,
      question: qDialog.value.question,
      expected_keywords: qDialog.value.expected_keywords,
      reference_answer: qDialog.value.reference_answer,
      difficulty: qDialog.value.difficulty || null,
      source: qDialog.value.source || null,
    }
    if (qDialog.value.editId) {
      await updateQuestion(activeSetId.value, qDialog.value.editId, payload)
    } else {
      await createQuestion(activeSetId.value, payload)
    }
    qDialog.value.open = false
    await loadQuestions()
    await loadSets()
  } catch (err: any) {
    qDialog.value.error = err?.response?.data?.detail || '保存失败'
  } finally {
    qDialog.value.saving = false
  }
}

async function confirmDeleteQuestion(q: EvalQuestionInfo) {
  if (!confirm('确认删除该题目？')) return
  if (!activeSetId.value) return
  try {
    await deleteQuestion(activeSetId.value, q.id)
    await loadQuestions()
    await loadSets()
  } catch {
    alert('删除失败')
  }
}

// ── 工具函数 ──────────────────────────────────────────────────────────────────
function fmtDate(d?: string | null) {
  if (!d) return '-'
  return d.slice(0, 16).replace('T', ' ')
}

function truncate(s: string, n: number) {
  return s && s.length > n ? s.slice(0, n) + '…' : (s || '')
}

onMounted(loadSets)
</script>

<style scoped>
.eval-sets-page { max-width: 1100px; margin: 0 auto; padding: 24px; display: flex; flex-direction: column; gap: 20px; }

.page-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.page-title { font-size: 22px; font-weight: 600; margin: 0 0 4px; }
.page-sub { font-size: 13px; color: #888; margin: 0; }
.q-count { font-size: 14px; font-weight: 400; color: #888; margin-left: 8px; }

.breadcrumb-nav { flex: 1; }
.btn-back { border: none; background: none; color: #4a90e2; cursor: pointer; font-size: 13px; padding: 0 0 8px; display: block; }
.btn-back:hover { text-decoration: underline; }

.toolbar-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }

.card { background: #fff; border: 1px solid #eee; border-radius: 10px; padding: 16px 20px; }
.empty { padding: 40px; text-align: center; color: #aaa; font-size: 13px; }

.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th { text-align: left; padding: 8px 10px; border-bottom: 2px solid #eee; color: #666; font-weight: 500; white-space: nowrap; }
.data-table td { padding: 8px 10px; border-bottom: 1px solid #f5f5f5; vertical-align: top; }
.name-cell { font-weight: 500; }
.desc-cell { color: #777; }
.action-cell { white-space: nowrap; display: flex; gap: 6px; }
.mono { font-family: monospace; font-size: 12px; color: #888; }
.q-cell { max-width: 320px; }
.kw-cell { max-width: 200px; color: #555; font-size: 12px; }

.tag { display: inline-block; padding: 1px 8px; background: #f0f4ff; color: #4a6fa5; border-radius: 10px; font-size: 11px; }

.filter-bar { display: flex; align-items: center; gap: 12px; }
.select-sm { padding: 5px 8px; border: 1px solid #ddd; border-radius: 6px; font-size: 13px; }
.count-hint { font-size: 12px; color: #aaa; }

.import-msg { padding: 10px 14px; border-radius: 6px; font-size: 13px; display: flex; align-items: center; justify-content: space-between; }
.import-msg.ok { background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; }
.import-msg.err { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }
.import-msg button { border: none; background: none; cursor: pointer; font-size: 16px; color: inherit; }

.pagination { display: flex; align-items: center; gap: 12px; padding: 12px 0 0; justify-content: flex-end; font-size: 13px; }
.pagination button { padding: 4px 12px; border: 1px solid #ddd; border-radius: 6px; background: #fff; cursor: pointer; }
.pagination button:disabled { opacity: 0.4; cursor: not-allowed; }

/* 按钮 */
.btn { padding: 6px 14px; border: 1px solid #ddd; border-radius: 6px; background: #fff; cursor: pointer; font-size: 13px; text-decoration: none; display: inline-flex; align-items: center; }
.btn:hover { background: #f5f5f5; }
.btn-sm { padding: 4px 10px; font-size: 12px; }
.btn-primary { background: #4a90e2; color: #fff; border-color: #4a90e2; }
.btn-primary:hover { background: #2171c7; border-color: #2171c7; }
.btn-ghost { background: transparent; border-color: #ddd; }
.btn-danger { color: #dc2626; border-color: #fca5a5; background: #fff5f5; }
.btn-danger:hover { background: #fee2e2; }

/* 对话框 */
.dialog-mask { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; align-items: center; justify-content: center; z-index: 1000; }
.dialog { background: #fff; border-radius: 12px; width: 440px; max-width: 96vw; box-shadow: 0 8px 32px rgba(0,0,0,.15); }
.dialog-wide { width: 600px; }
.dialog-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 20px 0; }
.dialog-title { font-size: 16px; font-weight: 600; }
.btn-close { border: none; background: none; font-size: 20px; cursor: pointer; color: #999; }
.dialog-body { padding: 16px 20px; }
.dialog-foot { display: flex; justify-content: flex-end; gap: 10px; padding: 12px 20px 16px; border-top: 1px solid #f0f0f0; }

.stack-3 { display: flex; flex-direction: column; gap: 6px; }
.stack-4 { display: flex; flex-direction: column; gap: 14px; }
.field-label { font-size: 12px; font-weight: 500; color: #555; }
.required { color: #dc2626; }
.field-error { font-size: 12px; color: #dc2626; }
.input { padding: 7px 10px; border: 1px solid #ddd; border-radius: 6px; font-size: 13px; width: 100%; box-sizing: border-box; }
.input:focus { outline: none; border-color: #4a90e2; }
.textarea { resize: vertical; min-height: 72px; }
.form-row { display: flex; gap: 12px; }
.flex-1 { flex: 1; }
.w-120 { width: 120px; }
</style>
