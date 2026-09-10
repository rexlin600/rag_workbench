<template>
  <div class="flex flex-col h-full bg-gray-50/30">
    <PageHead title="评测任务" subtitle="启动 RAG 系统多维度指标评测，跟踪及分析历史任务进度">
      <template #meta>
        <button
          @click="openCreate"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors shadow-sm"
        >
          <Plus class="h-4 w-4" />
          发起评测
        </button>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <div v-if="loading" class="bg-white border border-gray-200 rounded-lg p-8 flex items-center justify-center text-gray-500 text-sm shadow-sm">
        <div class="flex items-center justify-center gap-2">
          <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
          <span>加载中...</span>
        </div>
      </div>
      <div v-else-if="!runs.length" class="bg-white border border-gray-200 rounded-lg p-8 text-center text-gray-500 text-sm shadow-sm">
        暂无运行记录，点击右上角「发起评测」开始
      </div>
      <div v-else class="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm mb-6">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据集</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">进度</th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">忠实度</span>
                  <span class="block text-xs text-gray-400 leading-tight">Faithfulness</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">答案相关性</span>
                  <span class="block text-xs text-gray-400 leading-tight">Answer Relevancy</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">上下文精确率</span>
                  <span class="block text-xs text-gray-400 leading-tight">Ctx Precision</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">上下文召回率</span>
                  <span class="block text-xs text-gray-400 leading-tight">Ctx Recall</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">答案正确性</span>
                  <span class="block text-xs text-gray-400 leading-tight">Ans Correctness</span>
                </th>
                <th class="px-4 text-left align-middle font-medium text-gray-700" style="height:52px">
                  <span class="block text-sm leading-tight">Token 用量</span>
                  <span class="block text-xs text-gray-400 leading-tight">单位：K</span>
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">完成时间</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm min-w-[180px]">备注</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm w-32">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-for="run in runs" :key="run.id" class="border-b border-gray-200 transition-colors hover:bg-gray-50/50">
                <td class="h-12 px-4 align-middle text-sm font-semibold text-gray-900 max-w-[180px] truncate" :title="run.name || `运行 #${run.id}`">
                  {{ run.name || `运行 #${run.id}` }}
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-[140px] truncate" :title="setName(run.eval_set_id)">
                  {{ setName(run.eval_set_id) }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getStatusBadgeClass(run.status)" class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border">
                    {{ statusLabel(run.status) }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  {{ run.scored_items }} / {{ run.total_items }}
                </td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_faithfulness" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_relevancy" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_precision" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_context_recall" /></td>
                <td class="h-12 px-4 align-middle text-sm"><MetricScoreCell :value="run.avg_answer_correctness" /></td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  {{ (run.eval_tokens_used / 1000).toFixed(1) }}K
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ run.finished_at ? fmtTime(run.finished_at) : '—' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm max-w-[260px]">
                  <template v-if="run.error_message">
                    <span
                      class="cursor-default"
                      :class="run.status === 'failed' ? 'text-red-500' : 'text-amber-600'"
                      :title="run.error_message"
                    >
                      {{ run.error_message.length > 40 ? run.error_message.slice(0, 40) + '…' : run.error_message }}
                    </span>
                  </template>
                  <span v-else class="text-gray-300">—</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-left">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openDetail(run)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors text-blue-600 hover:text-blue-900 hover:underline"
                    >
                      详情
                    </button>
                    <button
                      @click="doDelete(run)"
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

    <!-- Detail drawer -->
    <EvalRunDetailDrawer :open="detailOpen" :run="selectedRun" :llm-list="llmList" @close="detailOpen = false" />

    <!-- Create run modal -->
    <Teleport to="body">
      <div
        v-if="createOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="createOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-5xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <h3 class="text-lg font-semibold text-gray-900">发起评测</h3>
            <button
              @click="createOpen = false"
              class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none"
            >
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="px-6 py-5 overflow-y-auto space-y-4">

            <!-- Row 1: 运行名称 | 评测数据集 | 评估 LLM -->
            <div class="grid grid-cols-3 gap-4">
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">运行名称<span class="ml-1 text-gray-400 font-normal text-xs">（可选）</span></label>
                <input v-model="createForm.name"
                  class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white hover:border-gray-400"
                  placeholder="留空自动生成" />
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">评测数据集 <span class="text-red-500">*</span></label>
                <select v-model="createForm.eval_set_id"
                  class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                  <option :value="0" disabled>请选择数据集</option>
                  <option v-for="s in evalSets" :key="s.id" :value="s.id">{{ s.name }}（{{ s.item_count }} 题）</option>
                </select>
              </div>
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">
                  评估 LLM <span class="text-red-500">*</span>
                  <span class="ml-1 font-normal text-gray-400 text-xs">Judge LLM</span>
                </label>
                <select v-model="createForm.llm_config_id"
                  class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                  <option :value="0" disabled>请选择评估 LLM</option>
                  <option v-for="llm in llmList" :key="llm.id" :value="llm.id">
                    {{ llm.model_display_name || llm.model_name }}
                  </option>
                </select>
                <p v-if="!llmList.length" class="text-xs text-red-500">暂无可用 LLM，请先在「语言模型」页添加</p>
              </div>
            </div>

            <!-- Row 2: 知识库（3 列） -->
            <div class="flex flex-col gap-2.5 px-4 py-3.5 border border-gray-200 rounded-xl bg-gray-50/50">
              <p class="text-sm font-medium text-gray-700">知识库 <span class="text-red-500">*</span></p>
              <div class="grid grid-cols-3 gap-3">
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">向量数据库</label>
                  <select v-model="runVectorDbId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                    <option :value="0" disabled>请选择向量数据库</option>
                    <option v-for="db in vectorDbs" :key="db.id" :value="db.id">
                      {{ db.vector_db_display_name || db.vector_db_name }} ({{ db.provider }})
                    </option>
                  </select>
                </div>
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">知识库集合</label>
                  <select v-model="runCollectionName"
                    :disabled="loadingRunCollections || !runVectorDbId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400 disabled:opacity-50">
                    <option value="" disabled>{{ loadingRunCollections ? '加载中...' : '请选择集合' }}</option>
                    <option v-for="col in runCollections" :key="col.name" :value="col.name">
                      {{ col.name }}{{ col.description ? ` (${col.description})` : '' }}
                    </option>
                  </select>
                </div>
                <div class="flex flex-col gap-1">
                  <label class="text-xs text-gray-500">Embedding 模型<span class="text-gray-400 ml-1">（自动匹配）</span></label>
                  <select v-model="runEmbeddingId"
                    class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm bg-white hover:border-gray-400">
                    <option :value="0" disabled>请选择 Embedding</option>
                    <option v-for="emb in embList" :key="emb.id" :value="emb.id">
                      {{ emb.model_display_name || emb.model_name }}（{{ emb.provider }}）
                    </option>
                  </select>
                </div>
              </div>
            </div>

            <!-- Row 3: 抽样方式 + 抽样条数（自然宽度并排） -->
            <div class="flex items-start gap-6">
              <!-- 抽样方式 -->
              <div class="flex flex-col gap-1.5 shrink-0">
                <label class="text-sm font-medium text-gray-700">抽样方式</label>
                <div class="flex gap-2">
                  <button v-for="opt in [{value:'random',label:'随机抽样'},{value:'stratified',label:'分类抽样'}]"
                    :key="opt.value" type="button"
                    @click="createForm.sample_method = opt.value as 'random'|'stratified'"
                    :class="['px-4 py-2 text-sm font-medium rounded-lg border transition-colors whitespace-nowrap',
                      createForm.sample_method === opt.value
                        ? 'bg-gray-900 text-white border-gray-900'
                        : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400']">
                    {{ opt.label }}
                  </button>
                </div>
              </div>
              <!-- 分隔线 -->
              <div class="w-px bg-gray-200 mt-7 self-stretch"></div>
              <!-- 抽样条数 -->
              <div class="flex flex-col gap-1.5">
                <label class="text-sm font-medium text-gray-700">抽样条数</label>
                <div class="flex gap-2">
                  <button v-for="n in SAMPLE_SIZES" :key="n" type="button" @click="createForm.sample_size = n"
                    :class="['w-12 py-2 text-sm font-medium rounded-lg border transition-colors',
                      createForm.sample_size === n
                        ? 'bg-gray-900 text-white border-gray-900'
                        : 'bg-white text-gray-700 border-gray-300 hover:border-gray-400']">
                    {{ n }}
                  </button>
                </div>
                <p class="text-xs text-gray-400">实际不超过{{ createForm.sample_method === 'stratified' && createForm.sample_categories.length ? '所选分类总量' : '数据集总量' }}</p>
              </div>
            </div>

            <!-- Row 4: 分类选择（内联 chip，仅分类抽样时展示） -->
            <div v-if="createForm.sample_method === 'stratified'" class="flex flex-col gap-2">
              <div class="flex items-center justify-between">
                <label class="text-sm font-medium text-gray-700">选择分类 <span class="text-red-500">*</span></label>
                <div v-if="availableCategories.length" class="flex items-center gap-3 text-xs">
                  <span class="text-gray-400">已选 {{ createForm.sample_categories.length }} / {{ availableCategories.length }}</span>
                  <button type="button" @click="createForm.sample_categories = [...availableCategories]"
                    class="text-blue-600 hover:text-blue-700 font-medium">全选</button>
                  <button type="button" @click="createForm.sample_categories = []"
                    class="text-gray-500 hover:text-gray-700">清空</button>
                </div>
              </div>
              <div v-if="loadingCategories" class="text-xs text-gray-400 py-2">加载分类中...</div>
              <div v-else-if="!availableCategories.length" class="text-xs text-amber-600 px-3 py-2 bg-amber-50 border border-amber-100 rounded-lg">
                该数据集暂无分类信息，将对全量题目进行均衡抽样
              </div>
              <div v-else class="flex flex-wrap gap-2 p-3 bg-gray-50 border border-gray-200 rounded-lg max-h-36 overflow-y-auto">
                <label v-for="cat in availableCategories" :key="cat"
                  class="inline-flex items-center px-3 py-1.5 rounded-full border text-sm cursor-pointer transition-colors select-none"
                  :class="createForm.sample_categories.includes(cat)
                    ? 'bg-blue-600 border-blue-600 text-white'
                    : 'bg-white border-gray-200 text-gray-600 hover:border-blue-300 hover:text-blue-600'">
                  <input type="checkbox" :value="cat" v-model="createForm.sample_categories" class="hidden" />
                  {{ cat }}
                </label>
              </div>
              <p v-if="createForm.sample_categories.length" class="text-xs text-gray-400">
                按比例从各分类中均衡抽取
              </p>
            </div>

            <!-- 评测 Pipeline 说明 -->
            <div class="px-4 py-3 bg-blue-50 border border-blue-100 rounded-xl text-xs text-blue-700 space-y-1.5">
              <div class="flex items-center gap-1.5 font-semibold text-blue-800">
                <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
                评测 Pipeline 说明（轻量模式）
              </div>
              <div class="flex flex-wrap gap-x-4 gap-y-1">
                <div class="flex items-center gap-1">
                  <span class="w-1.5 h-1.5 rounded-full bg-green-500 shrink-0"></span>
                  <span class="text-green-700 font-medium">执行：</span>
                  <span>向量检索 · 精排 · LLM 生成答案</span>
                </div>
                <div class="flex items-center gap-1">
                  <span class="w-1.5 h-1.5 rounded-full bg-gray-400 shrink-0"></span>
                  <span class="text-gray-500 font-medium">跳过：</span>
                  <span class="text-gray-500">规划检索 · 查询扩展 · 生成自检</span>
                </div>
              </div>
              <p class="text-blue-600 leading-relaxed">跳过的节点在评测中意义有限，减少每题约 2–4 次 LLM 调用，提升吞吐并降低限流风险。</p>
            </div>

            <div v-if="createError" class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg">
              {{ createError }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="createOpen = false"
              class="px-5 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              取消
            </button>
            <button
              @click="doCreate"
              :disabled="creating"
              class="px-6 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ creating ? '提交中...' : '发起' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Config modal -->
    <Teleport to="body">
      <div
        v-if="configOpen"
        class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
        @click.self="configOpen = false"
      >
        <div
          class="bg-white rounded-2xl shadow-xl w-full max-w-xl mx-auto flex flex-col max-h-[90vh] overflow-hidden"
          @click.stop
        >
          <!-- 标题栏 -->
          <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
            <h3 class="text-lg font-semibold text-gray-900">评测配置</h3>
            <button
              @click="configOpen = false"
              class="rounded-sm opacity-70 hover:opacity-100 transition-opacity focus:outline-none"
            >
              <X class="h-5 w-5 text-gray-500" />
            </button>
          </div>

          <!-- 内容区 -->
          <div class="p-6 overflow-y-auto space-y-4">
            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">Judge LLM</label>
              <select
                v-model="configForm.llm_config_id"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option :value="0" disabled>请选择 LLM</option>
                <option v-for="llm in llmList" :key="llm.id" :value="llm.id">
                  {{ llm.model_display_name || llm.model_name }}
                </option>
              </select>
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">Embedding 模型</label>
              <select
                v-model="configForm.embedding_config_id"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option :value="null" disabled>请选择 Embedding 模型</option>
                <option v-for="emb in embList" :key="emb.id" :value="emb.id">
                  {{ emb.model_display_name || emb.model_name }}
                </option>
              </select>
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">向量数据库</label>
              <select
                v-model="selectedVectorDbId"
                @change="handleVectorDbChange"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
              >
                <option value="" disabled>请选择向量数据库</option>
                <option v-for="db in vectorDbs" :key="db.id" :value="db.id">
                  {{ db.vector_db_display_name || db.vector_db_name }} ({{ db.provider }})
                </option>
              </select>
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-gray-700">知识库集合</label>
              <select
                v-model="selectedCollectionName"
                :disabled="loadingCollections || !selectedVectorDbId"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:opacity-50"
              >
                <option value="" disabled>{{ loadingCollections ? '加载中...' : '请选择集合' }}</option>
                <option v-for="col in collections" :key="col.name" :value="col.name">
                  {{ col.name }} {{ col.description ? `(${col.description})` : '' }}
                </option>
              </select>
            </div>

            <div
              v-if="configError"
              class="p-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg"
            >
              {{ configError }}
            </div>
            <div
              v-else-if="configSuccess"
              class="p-3 text-sm text-green-600 bg-green-50 border border-green-100 rounded-lg"
            >
              {{ configSuccess }}
            </div>
          </div>

          <!-- 底部栏 -->
          <div class="flex justify-end gap-2 px-6 py-4 border-t border-gray-200 bg-gray-50/50 shrink-0">
            <button
              @click="configOpen = false"
              class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 transition-colors"
            >
              关闭
            </button>
            <button
              @click="saveConfig"
              :disabled="savingConfig"
              class="px-4 py-2 border border-transparent rounded-lg text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              {{ savingConfig ? '保存中...' : '保存' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import PageHead from '@/components/ui/PageHead.vue'
import { X, Plus } from 'lucide-vue-next'
import MetricScoreCell from '@/components/eval/MetricScoreCell.vue'
import EvalRunDetailDrawer from '@/components/eval/EvalRunDetailDrawer.vue'
import {
  listEvalRuns, createEvalRun, deleteEvalRun, getEvalRun,
  listEvalSets, getEvalConfig, upsertEvalConfig, getEvalSetFilterOptions,
} from '@/services/eval/evalApi'
import type { EvalRunRead, EvalSetRead } from '@/services/eval/evalApi'
import { fmtTime, statusLabel } from '@/utils/evalUtils'
import { createLogger } from '@/utils/logger'
import { getLLMConfigs } from '@/services/ai-config/llmConfigApi'
import { getEmbeddingModels } from '@/services/ai-config/embeddingModelApi'
import type { LLMConfig } from '@/services/ai-config/llmConfigApi'
import type { EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getVectorDatabases } from '@/services/ai-config/vectorDatabaseApi'
import type { VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { listCollections } from '@/services/resource/collectionApi'
import type { CollectionInfo } from '@/services/resource/collectionApi'

const logger = createLogger('EvalRunHistory')

const loading = ref(false)
const runs = ref<EvalRunRead[]>([])
const evalSets = ref<EvalSetRead[]>([])
const detailOpen = ref(false)
const selectedRun = ref<EvalRunRead | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

const setName = (setId: number) => {
  const s = evalSets.value.find(x => x.id === setId)
  return s ? s.name : `#${setId}`
}

// ─── Load & Poll ──────────────────────────────────────────────────────────
const loadRuns = async () => {
  loading.value = true
  try { runs.value = await listEvalRuns() } finally { loading.value = false }
  schedulePolling()
}

const schedulePolling = () => {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  if (runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    pollTimer = setInterval(pollRunning, 3000)
  }
}

const pollRunning = async () => {
  const active = runs.value.filter(r => r.status === 'running' || r.status === 'pending')
  if (!active.length) { clearInterval(pollTimer!); pollTimer = null; return }
  try {
    const results = await Promise.allSettled(active.map(r => getEvalRun(r.id)))
    results.forEach((result, i) => {
      if (result.status === 'rejected') {
        // 404 means the run was deleted while pending/running — remove it from the list
        runs.value = runs.value.filter(r => r.id !== active[i].id)
        if (selectedRun.value?.id === active[i].id) selectedRun.value = null
        return
      }
      const u = result.value
      const idx = runs.value.findIndex(r => r.id === u.id)
      if (idx !== -1) runs.value[idx] = u
      if (selectedRun.value?.id === u.id) selectedRun.value = u
    })
  } catch {
    // network error — skip this tick
  }
  if (!runs.value.some(r => r.status === 'running' || r.status === 'pending')) {
    clearInterval(pollTimer!); pollTimer = null
  }
}

// ─── Run actions ──────────────────────────────────────────────────────────
const openDetail = (run: EvalRunRead) => { selectedRun.value = run; detailOpen.value = true }

const doDelete = async (run: EvalRunRead) => {
  if (!confirm(`确认删除运行「${run.name || `#${run.id}`}」？`)) return
  await deleteEvalRun(run.id)
  runs.value = runs.value.filter(r => r.id !== run.id)
}

// ─── Create run modal ─────────────────────────────────────────────────────
const createOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = ref({
  name: '',
  eval_set_id: 0,
  llm_config_id: 0,
  sample_method: 'random' as 'random' | 'stratified',
  sample_size: 10,
  sample_categories: [] as string[],
})

// 发起评测弹窗内独立的知识库选择状态
const runVectorDbId = ref<number | ''>(0)
const runCollectionName = ref('')
const runCollections = ref<CollectionInfo[]>([])
const loadingRunCollections = ref(false)

const loadRunCollections = async (dbId: number | '') => {
  runCollectionName.value = ''
  runCollections.value = []
  if (!dbId) return
  const db = vectorDbs.value.find(d => d.id === dbId)
  if (!db) return
  loadingRunCollections.value = true
  try {
    const res = await listCollections(db.provider, db.vector_db_name, 1, 100)
    if (res.success && res.data) runCollections.value = res.data.items || []
  } catch { /* ignore */ } finally {
    loadingRunCollections.value = false
  }
}

// Embedding 模型选择（可选，按集合 dimension 自动匹配）
const runEmbeddingId = ref<number>(0)

// 选中集合后，按 dimension 自动匹配 Embedding 模型
const autoMatchEmbedding = (collectionName: string) => {
  const col = runCollections.value.find(c => c.name === collectionName)
  const dim = col?.dimension

  // 优先：全局 eval_config 中配置的 embedding（已验证与知识库兼容）
  if (configForm.value.embedding_config_id) {
    const globalEmb = embList.value.find(e => e.id === configForm.value.embedding_config_id)
    if (globalEmb && (!dim || globalEmb.dimensions?.includes(dim))) {
      runEmbeddingId.value = globalEmb.id
      return
    }
  }

  // 次选：按集合 dimension 匹配第一个兼容的 embedding 模型
  if (dim) {
    const matched = embList.value.find(e => e.dimensions?.includes(dim))
    if (matched) { runEmbeddingId.value = matched.id; return }
  }

  // 兜底：embList 第一个
  runEmbeddingId.value = embList.value[0]?.id || 0
}

const SAMPLE_SIZES = [1, 5, 10, 25, 50]

// 分类抽样 — 下拉多选
const availableCategories = ref<string[]>([])
const loadingCategories = ref(false)

const fetchCategories = async (setId: number) => {
  if (!setId) { availableCategories.value = []; return }
  loadingCategories.value = true
  try {
    const res = await getEvalSetFilterOptions(setId)
    availableCategories.value = res.categories || []
    // 默认选中第一个分类
    createForm.value.sample_categories = availableCategories.value.length
      ? [availableCategories.value[0]]
      : []
  } catch {
    availableCategories.value = []
  } finally {
    loadingCategories.value = false
  }
}

const toggleCategory = (cat: string) => {
  const idx = createForm.value.sample_categories.indexOf(cat)
  if (idx >= 0) createForm.value.sample_categories.splice(idx, 1)
  else createForm.value.sample_categories.push(cat)
}


const openCreate = () => {
  createForm.value = {
    name: '',
    eval_set_id: evalSets.value[0]?.id ?? 0,
    llm_config_id: configForm.value.llm_config_id || llmList.value[0]?.id || 0,
    sample_method: 'random',
    sample_size: 10,
    sample_categories: [],
  }
  runVectorDbId.value = 0
  runCollectionName.value = ''
  runCollections.value = []
  runEmbeddingId.value = configForm.value.embedding_config_id || embList.value[0]?.id || 0
  availableCategories.value = []
  createError.value = ''
  createOpen.value = true
}

watch(runVectorDbId, (id) => loadRunCollections(id))
watch(runCollectionName, (name) => { if (name) autoMatchEmbedding(name) })

watch(() => createForm.value.eval_set_id, (newId) => {
  createForm.value.sample_categories = []
  if (newId && createForm.value.sample_method === 'stratified') fetchCategories(newId)
})

watch(() => createForm.value.sample_method, (method) => {
  if (method === 'stratified' && createForm.value.eval_set_id) {
    if (!availableCategories.value.length) fetchCategories(createForm.value.eval_set_id)
  } else {
    createForm.value.sample_categories = []
  }
})

const doCreate = async () => {
  createError.value = ''
  if (!createForm.value.eval_set_id) { createError.value = '请选择评测数据集'; return }
  if (!runVectorDbId.value) { createError.value = '请选择向量数据库'; return }
  if (!runCollectionName.value) { createError.value = '请选择知识库集合'; return }
  if (!runEmbeddingId.value) { createError.value = '请选择 Embedding 模型'; return }
  if (!createForm.value.llm_config_id) { createError.value = '请选择评估 LLM'; return }
  if (createForm.value.sample_method === 'stratified' && !createForm.value.sample_categories.length) {
    createError.value = '分类抽样时请至少选择一个分类'; return
  }

  const db = vectorDbs.value.find(d => d.id === runVectorDbId.value)!
  const col = runCollections.value.find(c => c.name === runCollectionName.value)!
  const emb = embList.value.find(e => e.id === runEmbeddingId.value)!
  const dimension = col?.dimension || emb?.dimensions?.[0] || 1024

  creating.value = true
  try {
    const run = await createEvalRun({
      eval_set_id: createForm.value.eval_set_id,
      name: createForm.value.name || null,
      llm_config_id: createForm.value.llm_config_id,
      collection_config: {
        provider: db.provider,
        vector_db_name: db.vector_db_name,
        collection_name: col.name,
        embedding_provider: emb.provider,
        embedding_model: emb.model_name,
        dimension,
      },
      sample_method: createForm.value.sample_method,
      sample_size: createForm.value.sample_size,
      sample_categories: createForm.value.sample_method === 'stratified'
        ? createForm.value.sample_categories : null,
    })
    runs.value.unshift(run)
    createOpen.value = false
    schedulePolling()
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || '创建失败'
  } finally {
    creating.value = false
  }
}

// ─── Config modal ─────────────────────────────────────────────────────────
const configOpen = ref(false)
const savingConfig = ref(false)
const configError = ref('')
const configSuccess = ref('')
const llmList = ref<LLMConfig[]>([])
const embList = ref<EmbeddingModel[]>([])
const configForm = ref({ llm_config_id: 0, embedding_config_id: null as number | null, embedding_dimension: 1024 })

const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDbId = ref<number | ''>('')
const collections = ref<CollectionInfo[]>([])
const selectedCollectionName = ref('')
const loadingCollections = ref(false)

const handleVectorDbChange = async () => {
  selectedCollectionName.value = ''
  collections.value = []
  if (!selectedVectorDbId.value) return
  loadingCollections.value = true
  try {
    const db = vectorDbs.value.find(d => d.id === selectedVectorDbId.value)
    if (db) {
      const res = await listCollections(db.provider, db.vector_db_name, 1, 100)
      if (res.success && res.data) {
        collections.value = res.data.items || []
      }
    }
  } catch (e) {
    logger.error('加载集合列表失败', e)
  } finally {
    loadingCollections.value = false
  }
}

const saveConfig = async () => {
  configError.value = ''
  configSuccess.value = ''
  if (!configForm.value.llm_config_id) { configError.value = '请选择 Judge LLM'; return }
  if (!configForm.value.embedding_config_id) { configError.value = '请选择 Embedding 模型'; return }
  if (!selectedVectorDbId.value) { configError.value = '请选择向量数据库'; return }
  if (!selectedCollectionName.value) { configError.value = '请选择知识库集合'; return }

  const db = vectorDbs.value.find(d => d.id === selectedVectorDbId.value)
  const col = collections.value.find(c => c.name === selectedCollectionName.value)
  const emb = embList.value.find(e => e.id === configForm.value.embedding_config_id)

  if (!db || !col || !emb) {
    configError.value = '选择的配置无效'
    return
  }

  // Auto-set the embedding dimension from collection or model
  const dimension = col.dimension || emb.dimensions?.[0] || 1024
  configForm.value.embedding_dimension = dimension

  const collection_config = {
    provider: db.provider,
    vector_db_name: db.vector_db_name,
    collection_name: col.name,
    embedding_provider: emb.provider,
    embedding_model: emb.model_name,
    dimension: dimension
  }

  savingConfig.value = true
  try {
    await upsertEvalConfig({ ...configForm.value, collection_config })
    configSuccess.value = '保存成功'
  } catch (e: any) {
    configError.value = e?.response?.data?.detail || '保存失败'
  } finally {
    savingConfig.value = false
  }
}

const getStatusBadgeClass = (status: string) => {
  switch (status) {
    case 'pending': return 'bg-gray-100 text-gray-800 border-gray-200'
    case 'running': return 'bg-blue-50 text-blue-700 border-blue-100 animate-pulse'
    case 'done': return 'bg-green-50 text-green-700 border-green-100'
    case 'failed': return 'bg-red-50 text-red-700 border-red-100'
    default: return 'bg-gray-50 text-gray-700 border-gray-100'
  }
}

onMounted(async () => {
  const [sets, llmResp, embResp, dbResp, evalCfg] = await Promise.all([
    listEvalSets(),
    getLLMConfigs(1, 200),
    getEmbeddingModels(1, 200),
    getVectorDatabases(1, 100),
    getEvalConfig(),
  ])
  evalSets.value = sets
  llmList.value = llmResp.data.items
  embList.value = embResp.data.items
  vectorDbs.value = dbResp.data.items.filter((db: any) => db.enable)

  if (evalCfg) {
    configForm.value = {
      llm_config_id: evalCfg.llm_config_id,
      embedding_config_id: evalCfg.embedding_config_id,
      embedding_dimension: evalCfg.embedding_dimension,
    }
    // Match vector database and collection
    if (evalCfg.collection_config) {
      const cfg = evalCfg.collection_config
      const matchedDb = vectorDbs.value.find(
        db => db.provider === cfg.provider && db.vector_db_name === cfg.vector_db_name
      )
      if (matchedDb) {
        selectedVectorDbId.value = matchedDb.id
        // Load collections for this DB and select the collection_name
        loadingCollections.value = true
        try {
          const res = await listCollections(matchedDb.provider, matchedDb.vector_db_name, 1, 100)
          if (res.success && res.data) {
            collections.value = res.data.items || []
            const matchedCol = collections.value.find(c => c.name === cfg.collection_name)
            if (matchedCol) {
              selectedCollectionName.value = matchedCol.name
            }
          }
        } catch (e) {
          logger.error('加载集合列表失败', e)
        } finally {
          loadingCollections.value = false
        }
      }
    }
  }
  loadRuns()
})

onBeforeUnmount(() => { if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
/* 移除多余的旧原生 css 样式，使 tailwind 能顺利进行样式渲染 */
</style>
