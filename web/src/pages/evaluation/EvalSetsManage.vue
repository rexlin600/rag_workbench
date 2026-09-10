<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测数据" subtitle="管理及导入 RAG 系统的离线黄金测试集，用作后续模型效果自动化评估">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            @click="uploadOpen = true"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors shadow-sm"
          >
            <UploadIcon class="h-4 w-4" />
            上传文件
          </button>

          <button
            @click="openCreate"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors shadow-sm"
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
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">描述</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">创建时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-44">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-for="s in sets" :key="s.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                <td class="h-12 px-4 align-middle text-sm font-semibold text-gray-900">{{ s.name }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">{{ s.item_count }}</td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500 max-w-[200px] truncate" :title="s.description || ''">
                  {{ s.description || '—' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ fmtTime(s.created_at) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-left">
                  <div class="flex items-center gap-2.5">
                    <button
                      @click="openItems(s)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline"
                    >
                      管理题目
                    </button>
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
                <strong>支持中文表头：</strong>问题（必填）、参考答案（必填）、分类、难度、期望关键词、来源、备注、关联文档
              </div>
              <div>
                <strong>英文表头：</strong>question（必填）、ground_truth（必填）、category、difficulty、expected_keywords、source、remark、document_ids
              </div>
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

    <!-- Items Management Dialog -->
    <Teleport to="body">
      <div
        v-if="itemsOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="itemsOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-[95vw] xl:max-w-[1440px] mx-auto flex flex-col h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <div>
              <h3 class="text-lg font-semibold text-gray-900">题目管理 — {{ activeSet?.name }}</h3>
              <p class="text-xs text-gray-500 mt-1">共 {{ activeSet?.item_count }} 题</p>
            </div>
            <div class="flex items-center gap-3">
              <button
                @click="showImportArea = !showImportArea"
                class="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors shadow-sm"
              >
                <UploadIcon class="h-3.5 w-3.5 text-gray-500" />
                {{ showImportArea ? '收起导入' : '批量导入' }}
              </button>
              <button @click="itemsOpen = false" class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none">
                <X class="h-5 w-5 text-gray-500" />
              </button>
            </div>
          </div>

          <!-- 主体内容 -->
          <div class="flex-1 p-6 overflow-y-auto space-y-5">
            <!-- 筛选栏 -->
            <div class="flex items-center gap-3">
              <select
                v-model="filterCategory"
                @change="applyFilter"
                class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
              >
                <option value="">全部分类</option>
                <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
              </select>
              <select
                v-model="filterDifficulty"
                @change="applyFilter"
                class="px-3 py-1.5 border border-gray-300 rounded-lg text-sm bg-white hover:border-gray-400 focus:ring-2 focus:ring-blue-500 focus:border-blue-400"
              >
                <option value="">全部难度</option>
                <option v-for="d in difficulties" :key="d" :value="d">{{ d }}</option>
              </select>
              <span class="text-sm font-semibold text-gray-600">筛选结果：{{ itemsTotal }} 题</span>
            </div>

            <!-- 批量导入（文件） -->
            <div v-if="showImportArea" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
              <div class="flex items-center justify-between mb-2">
                <h4 class="text-xs font-semibold text-gray-700 uppercase tracking-wider">批量导入（文件）</h4>
                <button
                  type="button"
                  @click="doDownloadTemplate"
                  class="text-xs text-blue-600 hover:text-blue-800 hover:underline font-medium"
                >
                  下载模版 (xlsx)
                </button>
              </div>
              <div
                @click="itemFileInputRef?.click()"
                @dragover.prevent
                @drop.prevent="onItemFileDrop"
                class="flex flex-col items-center justify-center border-2 border-dashed border-gray-300 rounded-lg p-6 cursor-pointer hover:border-blue-500 hover:bg-blue-50/20 transition-colors bg-white min-h-[100px]"
              >
                <input ref="itemFileInputRef" type="file" accept=".xlsx,.xls,.csv" class="hidden" @change="onItemFileChange" />
                <UploadIcon class="h-8 w-8 text-gray-400 mb-2" />
                <span v-if="importFile" class="text-sm font-semibold text-gray-700 truncate max-w-[90%]">{{ importFile.name }}</span>
                <span v-else class="text-sm text-gray-500">点击选择或拖拽文件到此处</span>
              </div>
              <div class="flex items-center gap-3 mt-3">
                <button
                  @click="doImportFile"
                  :disabled="importingFile || !importFile"
                  class="inline-flex items-center justify-center rounded-lg border border-gray-300 bg-white px-4 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50 shadow-sm"
                >
                  {{ importingFile ? '导入中...' : '开始导入' }}
                </button>
                <span v-if="importFileError" class="text-xs text-red-600 font-medium">{{ importFileError }}</span>
                <span v-else-if="importFileSuccess" class="text-xs text-green-600 font-medium">{{ importFileSuccess }}</span>
              </div>
            </div>

            <!-- 题目列表 -->
            <div>
              <div class="text-xs font-semibold text-gray-700 uppercase tracking-wider mb-3">题目列表</div>
              <div v-if="loadingItems" class="p-8 flex items-center justify-center text-gray-500 text-sm">
                <div class="flex items-center justify-center gap-2">
                  <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                  <span>加载中...</span>
                </div>
              </div>
              <div v-else-if="!items.length" class="p-8 border border-gray-200 border-dashed rounded-lg text-center text-gray-500 text-sm">
                暂无题目
              </div>
              <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden">
                <table class="w-full border-collapse">
                  <thead>
                    <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-28 whitespace-nowrap">分类</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-24 whitespace-nowrap">难度</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-[30%]">问题</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-[30%]">参考答案</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs">关键词</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-48">关联文档</th>
                      <th class="h-10 px-4 text-left align-middle font-medium text-gray-700 text-xs w-32">操作</th>
                    </tr>
                  </thead>
                  <tbody class="[&_tr:last-child]:border-0">
                    <tr v-for="item in items" :key="item.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                      <td class="h-10 px-4 align-middle text-xs whitespace-nowrap">
                        <span v-if="item.category" class="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 text-gray-800 font-medium">
                          {{ item.category }}
                        </span>
                        <span v-else class="text-gray-400">—</span>
                      </td>
                      <td class="h-10 px-4 align-middle text-xs whitespace-nowrap">
                        <span v-if="item.difficulty" :class="getDiffBadgeClass(item.difficulty)" class="inline-flex items-center px-2 py-0.5 rounded font-semibold border">
                          {{ item.difficulty }}
                        </span>
                        <span v-else class="text-gray-400">—</span>
                      </td>
                      <td class="h-10 px-4 align-middle text-xs text-gray-900 max-w-[240px] truncate" :title="item.question">
                        {{ item.question }}
                      </td>
                      <td class="h-10 px-4 align-middle text-xs text-gray-600 max-w-[240px] truncate" :title="item.ground_truth">
                        {{ item.ground_truth }}
                      </td>
                      <td class="h-10 px-4 align-middle text-xs text-gray-500 max-w-[120px] truncate" :title="item.expected_keywords || ''">
                        {{ item.expected_keywords || '—' }}
                      </td>
                      <td class="h-10 px-4 align-middle text-xs text-gray-500 max-w-[192px]" :title="item.document_ids || ''">
                        <input
                          v-if="editingItemId === item.id"
                          :id="'docs-input-' + item.id"
                          v-model="editingDocsValue"
                          type="text"
                          class="w-full px-2 py-1 border border-gray-300 rounded focus:ring-1 focus:ring-blue-500 focus:border-blue-500 text-xs"
                          placeholder="英文逗号分割"
                          @keyup.enter="saveDocs(item)"
                          @blur="saveDocs(item)"
                        />
                        <span v-else class="truncate block max-w-[192px]">
                          {{ item.document_ids || '—' }}
                        </span>
                      </td>
                      <td class="h-10 px-4 align-middle text-xs text-left whitespace-nowrap">
                        <div class="flex items-center gap-2">
                          <button
                            v-if="editingItemId !== item.id"
                            @click="startEditDocs(item)"
                            class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline"
                          >
                            关联文档
                          </button>
                          <button
                            v-else
                            @click="saveDocs(item)"
                            class="inline-flex items-center justify-center rounded-md text-xs font-semibold transition-colors text-green-600 hover:text-green-900 hover:underline"
                          >
                            保存
                          </button>
                          <button
                            @click="deleteItem(item.id)"
                            class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors text-red-600 hover:text-red-900 hover:underline"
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

            <!-- 分页 -->
            <div
              v-if="itemsTotal > PAGE_SIZE"
              class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
            >
              <div class="text-sm text-gray-700">
                显示第 {{ (itemsPage - 1) * PAGE_SIZE + 1 }} 到
                {{ Math.min(itemsPage * PAGE_SIZE, itemsTotal) }}
                条，共 {{ itemsTotal }} 条
              </div>
              <div class="flex items-center gap-2">
                <button
                  @click="itemsPage--; loadItems()"
                  :disabled="itemsPage <= 1"
                  class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
                >
                  上一页
                </button>
                <span class="text-sm text-gray-700 px-2">
                  第 {{ itemsPage }} / {{ Math.ceil(itemsTotal / PAGE_SIZE) }} 页
                </span>
                <button
                  @click="itemsPage++; loadItems()"
                  :disabled="itemsPage * PAGE_SIZE >= itemsTotal"
                  class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
                >
                  下一页
                </button>
              </div>
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="itemsOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              关闭
            </button>
          </div>
        </div>
      </div>
    </Teleport>


  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import { X, Upload as UploadIcon, Plus } from 'lucide-vue-next'
import {
  listEvalSets, createEvalSet, deleteEvalSet,
  listEvalSetItems, deleteEvalSetItem,
  uploadEvalSet, downloadEvalSetTemplate, uploadEvalSetItems,
  updateEvalSetItemDocs, getEvalSetFilterOptions,
} from '@/services/eval/evalApi'
import type { EvalSetRead, EvalSetItemRead } from '@/services/eval/evalApi'
import { fmtTime } from '@/utils/evalUtils'
import { createLogger } from '@/utils/logger'

const logger = createLogger('EvalSetsManage')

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
const difficulties = ref<string[]>([])

const importFile = ref<File | null>(null)
const importingFile = ref(false)
const importFileError = ref('')
const importFileSuccess = ref('')
const itemFileInputRef = ref<HTMLInputElement | null>(null)

const showImportArea = ref(false)
const editingItemId = ref<number | null>(null)
const editingDocsValue = ref('')

const openItems = async (s: EvalSetRead) => {
  activeSet.value = s; itemsPage.value = 1
  filterCategory.value = ''; filterDifficulty.value = ''; categories.value = []; difficulties.value = []
  importFile.value = null; importFileError.value = ''; importFileSuccess.value = ''
  showImportArea.value = false
  editingItemId.value = null
  editingDocsValue.value = ''
  itemsOpen.value = true
  await Promise.all([loadItems(), loadFilterOptions()])
}

const applyFilter = () => { itemsPage.value = 1; loadItems() }

const loadFilterOptions = async () => {
  if (!activeSet.value) return
  try {
    const opts = await getEvalSetFilterOptions(activeSet.value.id)
    categories.value = opts.categories
    difficulties.value = opts.difficulties
  } catch (e) {
    logger.error('加载过滤选项失败', e)
  }
}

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
  } finally { loadingItems.value = false }
}



const onItemFileChange = (e: Event) => {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  importFile.value = f
  importFileError.value = ''
  importFileSuccess.value = ''
}

const onItemFileDrop = (e: DragEvent) => {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  importFile.value = f
  importFileError.value = ''
  importFileSuccess.value = ''
}

const doImportFile = async () => {
  importFileError.value = ''
  importFileSuccess.value = ''
  if (!activeSet.value || !importFile.value) return
  importingFile.value = true
  try {
    const res = await uploadEvalSetItems(activeSet.value.id, importFile.value)
    importFileSuccess.value = `成功导入 ${res.added} 条题目`
    importFile.value = null
    if (itemFileInputRef.value) itemFileInputRef.value.value = ''
    await loadItems()
    await loadFilterOptions()
    await loadSets()
    activeSet.value = sets.value.find(s => s.id === activeSet.value!.id) ?? activeSet.value
  } catch (e: any) {
    importFileError.value = e?.response?.data?.detail || '导入失败'
  } finally {
    importingFile.value = false
  }
}

const deleteItem = async (itemId: number) => {
  if (!activeSet.value) return
  await deleteEvalSetItem(activeSet.value.id, itemId)
  await loadItems(); await loadFilterOptions(); await loadSets()
}

const getDiffBadgeClass = (diff: string) => {
  switch (diff) {
    case '简单': return 'bg-green-50 text-green-700 border-green-100'
    case '中等': return 'bg-amber-50 text-amber-700 border-amber-100'
    case '困难': return 'bg-red-50 text-red-700 border-red-100'
    default: return 'bg-gray-50 text-gray-700 border-gray-100'
  }
}

const startEditDocs = (item: EvalSetItemRead) => {
  editingItemId.value = item.id
  editingDocsValue.value = item.document_ids || ''
  nextTick(() => {
    const el = document.getElementById(`docs-input-${item.id}`)
    el?.focus()
  })
}

const saveDocs = async (item: EvalSetItemRead) => {
  if (editingItemId.value !== item.id) return
  const originalValue = item.document_ids || ''
  const newValue = editingDocsValue.value.trim()
  if (newValue === originalValue) {
    editingItemId.value = null
    return
  }
  try {
    await updateEvalSetItemDocs(activeSet.value!.id, item.id, { document_ids: newValue || null })
    item.document_ids = newValue || null
  } catch (e: any) {
    alert(e?.response?.data?.detail || '保存关联文档失败')
  } finally {
    editingItemId.value = null
  }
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
