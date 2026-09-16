<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测数据" subtitle="管理及导入 RAG 系统的离线黄金测试集，用作后续模型效果自动化评估">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="loadSets"
            :disabled="loading"
            class="btn"
          >
            <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
            {{ loading ? '刷新中...' : '刷新' }}
          </button>
          <button
            @click="uploadOpen = true"
            class="btn"
          >
            <UploadIcon class="h-4 w-4" />
            上传文件
          </button>

          <button
            @click="openCreate"
            class="btn btn-primary"
          >
            <Plus class="h-4 w-4" />
            新建数据集
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div v-if="loading" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
        <div class="flex items-center justify-center gap-2">
          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
          <span>加载中...</span>
        </div>
      </div>
      <div v-else-if="!sets.length" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
        暂无评测数据，点击右上角「新建数据集」开始
      </div>
      <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm mb-6">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">题目数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">题目分类数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">简单题数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">中等题数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">困难题数</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">创建时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-44">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-for="s in sets" :key="s.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                <td class="h-12 px-4 align-middle text-sm font-semibold text-gray-900">{{ s.name }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.item_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.category_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.easy_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.medium_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.hard_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-[200px] truncate" :title="s.description || ''">
                  {{ s.description || '—' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ fmtTime(s.created_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-left">
                  <div class="flex items-center gap-2.5">
                    <router-link
                      :to="{ name: 'EvalSetItemsManage', params: { setId: s.id } }"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline"
                    >
                      管理题目
                    </router-link>
                    <button
                      @click="confirmDelete(s)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-red-600 hover:text-red-900 hover:underline"
                    >
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Create Dialog -->
    <Teleport to="body">
      <div
        v-if="createOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="createOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <h3 class="text-lg font-semibold text-gray-900">新建数据集</h3>
            <button @click="createOpen = false" class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none">
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="p-6 overflow-y-auto space-y-4">
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">名称</label>
              <input
                v-model="createForm.name"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="数据集名称"
              />
            </div>
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">描述（可选）</label>
              <textarea
                v-model="createForm.description"
                rows="3"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="数据集描述"
              />
            </div>
            <div v-if="createError" class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg">
              {{ createError }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="createOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              取消
            </button>
            <button
              @click="doCreate"
              :disabled="creating"
              class="px-4 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ creating ? '创建中...' : '创建' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Upload Dialog -->
    <Teleport to="body">
      <div
        v-if="uploadOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="uploadOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <div>
              <h3 class="text-lg font-semibold text-gray-900">上传数据集</h3>
              <p class="text-xs text-gray-500 mt-1">支持 xlsx / csv，同名数据集自动覆盖</p>
            </div>
            <button @click="uploadOpen = false" class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none">
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="p-6 overflow-y-auto space-y-4">
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">数据集名称</label>
              <input
                v-model="uploadForm.name"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="留空则使用文件名"
              />
            </div>
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">描述（可选）</label>
              <textarea
                v-model="uploadForm.description"
                rows="2"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="描述"
              />
            </div>
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">选择文件</label>
              <div
                @click="fileInputRef?.click()"
                @dragover.prevent
                @drop.prevent="onDrop"
                class="flex flex-col items-center justify-center border-2 border-dashed border-gray-300 rounded-lg p-6 cursor-pointer hover:border-blue-500 hover:bg-blue-50/20 transition-colors bg-gray-50/30"
              >
                <input ref="fileInputRef" type="file" accept=".xlsx,.xls,.csv" class="hidden" @change="onFileChange" />
                <UploadIcon class="h-8 w-8 text-gray-400 mb-2" />
                <span v-if="uploadFile" class="text-sm font-semibold text-gray-700 truncate max-w-[90%]">{{ uploadFile.name }}</span>
                <span v-else class="text-sm text-gray-500">点击选择或拖拽文件到此处</span>
              </div>
            </div>
            <div class="text-xs text-gray-500 bg-gray-100 p-2.5 rounded-lg leading-relaxed space-y-1">
              <div>
                <strong>支持中文表头：</strong>问题（必填）、参考答案（必填）、分类、难度、题型、期望关键词、来源、备注
              </div>
              <div>
                <strong>英文表头：</strong>question（必填）、ground_truth（必填）、category、difficulty、query_kind、expected_keywords、source、remark
              </div>
              <div class="text-gray-400">题型取值：single / multi / global（缺省按 single）</div>
              <div class="mt-1">
                <button
                  type="button"
                  @click="doDownloadTemplate"
                  class="text-blue-600 hover:text-blue-800 hover:underline font-medium"
                >
                  下载填写模版 (xlsx)
                </button>
              </div>
            </div>
            <div v-if="uploadError" class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg">
              {{ uploadError }}
            </div>
            <div v-else-if="uploadSuccess" class="p-3 text-sm text-green-600 bg-green-50 border border-green-100 rounded-lg">
              {{ uploadSuccess }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="uploadOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              取消
            </button>
            <button
              @click="doUpload"
              :disabled="uploading || !uploadFile"
              class="px-4 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors shadow-sm"
            >
              {{ uploading ? '上传中...' : '上传' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import { X, Upload as UploadIcon, Plus, RefreshCw } from 'lucide-vue-next'
import {
  listEvalSets, createEvalSet, deleteEvalSet,
  uploadEvalSet, downloadEvalSetTemplate,
} from '@/services/eval/evalApi'
import type { EvalSetRead } from '@/services/eval/evalApi'
import { fmtTime } from '@/utils/evalUtils'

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

// ─── Template Download ─────────────────────────────────────────────────────
const doDownloadTemplate = async () => {
  try {
    await downloadEvalSetTemplate()
  } catch {
    uploadError.value = '模版下载失败，请稍后重试'
  }
}



onMounted(loadSets)
</script>

<style scoped>
/* 移除了老式的多余局部 css 类，采用 TailwindCSS 控制页面布局与质感 */
</style>
