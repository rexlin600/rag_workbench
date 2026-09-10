<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="切分文档"
      subtitle="选择切块策略，将加载后的文档分割为可嵌入的片段"
    >
      <template #meta>
        <button
          class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-700 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors"
          @click="router.push({ name: 'ChunkedDocuments' })"
        >
          切块记录
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </button>
      </template>
    </PageHead>
    <div class="px-6 py-4">
      <MiniStepper :steps="PIPELINE_STEPS" current="chunk" />
    </div>

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        切分文档
      </h2>

      <!-- 文件选择区域 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">已加载文档</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择文档</label>
          <select
            v-model="selectedDocument"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleDocumentChange"
            :disabled="loadingDocuments"
          >
            <option :value="null">请选择文档</option>
            <option
              v-for="doc in documents"
              :key="doc.doc_id"
              :value="doc"
            >
              {{ doc.doc_name }}
            </option>
          </select>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedDocument" class="bg-gray-50 rounded-md border border-gray-200 p-2 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-gray-600">加载器</span>
            <span class="text-gray-900">{{ selectedDocument.loading_name }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-gray-600">文件大小</span>
            <span class="text-gray-900">{{ selectedDocument.doc_size ? formatFileSize(selectedDocument.doc_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 切块策略选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">切块策略</h3>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">选择策略</label>
          <select
            v-model="selectedChunkStrategy"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleChunkStrategyChange"
            :disabled="!selectedDocument || chunkStrategies.length === 0"
          >
            <option :value="null">{{ selectedDocument ? '请选择策略' : '请先选择文档' }}</option>
            <option
              v-for="strategy in chunkStrategies"
              :key="strategy.strategy_code"
              :value="strategy"
            >
              {{ strategy.display_name }}
            </option>
          </select>
        </div>

        <!-- 切块策略描述 -->
        <p
          v-if="selectedChunkStrategy && selectedChunkStrategy.description"
          class="text-xs text-gray-500 leading-relaxed"
        >
          {{ selectedChunkStrategy.description }}
        </p>

        <!-- 切块策略参数配置按钮 -->
        <div
          v-if="
            selectedChunkStrategy &&
            selectedChunkStrategy.parameters &&
            Array.isArray(selectedChunkStrategy.parameters) &&
            selectedChunkStrategy.parameters.length > 0
          "
          class="space-y-1"
        >
          <button
            class="w-full flex items-center justify-center gap-2 px-3 py-2 text-sm text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            @click="showParamsDialog = true"
          >
            <svg
              class="w-4 h-4 text-gray-500"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
              />
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
              />
            </svg>
            配置策略参数
          </button>

          <!-- 参数概览 (可选，显示已修改的参数数量) -->
          <p v-if="modifiedParamsCount > 0" class="text-xs text-center text-indigo-600">
            已配置 {{ modifiedParamsCount }} 个自定义参数
          </p>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div class="pt-2 border-t border-gray-200 space-y-3">
        <button
          class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          :disabled="!selectedDocument || !selectedChunkStrategy || isStreaming"
          @click="handleChunkDocument"
        >
          开始切块
        </button>

        <!-- 进度条 -->
        <div v-if="isStreaming || streamProgress > 0" class="space-y-2">
          <div class="flex items-center justify-between text-sm">
            <span class="font-medium text-gray-700">{{ streamMessage }}</span>
            <span class="text-indigo-600 font-semibold">{{ streamProgress }}%</span>
          </div>
          <div class="w-full bg-gray-200 rounded-full h-2.5 overflow-hidden">
            <div
              class="bg-indigo-600 h-2.5 rounded-full transition-all duration-300 ease-out"
              :style="{ width: streamProgress + '%' }"
            ></div>
          </div>
        </div>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <!-- 空状态 -->
      <div v-if="!chunkResult && !isStreaming" class="text-center text-gray-500 py-12">
        <p>请选择已加载文档并选择切块策略后开始切块</p>
      </div>

      <!-- 流式切块中/完成后的状态展示 -->
      <div v-if="isStreaming || chunkResult" class="space-y-6">
        <!-- 顶部状态标题 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">
              {{ isStreaming ? '切块中…' : '切块完成' }}
            </h3>
            <p class="text-sm text-gray-500 mt-1">{{ streamMessage }}</p>
          </div>
          <div v-if="chunkResult" class="text-sm text-gray-600">
            <span>文件: {{ chunkResult.metadata.doc_name }}</span>
            <span class="ml-4">耗时: {{ chunkResult.metadata.chunk?.chunk_duration || 0 }}秒</span>
          </div>
        </div>

        <!-- 切块信息卡片（完成后显示） -->
        <details v-if="chunkResult" class="bg-white border border-gray-200 rounded-lg">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none">
            切块元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="text-sm font-semibold text-gray-600">ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">原始文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ chunkResult.metadata.doc_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件名</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件类型</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_category || '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件大小</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.doc_size ? formatFileSize(chunkResult.metadata.doc_size) : '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块策略</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk?.chunk_name || '-' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块数量</label>
                <p class="text-sm text-gray-900 mt-1">
                  {{ chunkResult.metadata.chunk?.total || 0 }}
                  <span v-if="chunkResult.metadata.chunk?.parent_total" class="text-xs text-gray-500">
                    （父块 {{ chunkResult.metadata.chunk.parent_total }} / 子块 {{ chunkResult.metadata.chunk.child_total }}）
                  </span>
                </p>
                <p v-if="chunkResult.metadata.chunk?.is_truncated" class="text-xs text-amber-600 mt-0.5">
                  预览仅展示前 {{ chunkResult.metadata.chunk.preview_total }} 条，完整切块已落盘可在「切块记录」中查看
                </p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块耗时</label>
                <p class="text-sm text-gray-900 mt-1">{{ chunkResult.metadata.chunk?.chunk_duration || 0 }}秒</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">切块时间</label>
                <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(chunkResult.metadata.timestamp) }}</p>
              </div>
            </div>
          </div>
        </details>

        <!-- 切块列表预览（完成后显示） -->
        <div v-if="chunkResult && chunkResult.chunks && chunkResult.chunks.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">切块内容预览</h4>
          <div class="grid grid-cols-2 gap-3">
            <div
              v-for="(chunk, index) in paginatedChunks"
              :key="chunk.chunk_id || index"
              class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：文档编号和徽章 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    切块 #{{ getChunkNumber(Number(index)) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    字符 {{ chunk.word_count || 0 }}
                  </span>
                  <span
                    v-if="chunk.chunk_level === 'parent'"
                    class="text-xs px-2 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-100 font-medium"
                  >父块</span>
                  <span
                    v-else-if="chunk.chunk_level === 'child'"
                    class="text-xs px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-100 font-medium"
                    :title="chunk.parent_id ? `父块: ${chunk.parent_id}` : undefined"
                  >子块</span>
                </div>
              </div>

              <!-- 内容区域 -->
              <div>
                <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ chunk.content }}</pre>
              </div>
            </div>
          </div>

          <!-- 分页控制 -->
          <div
            v-if="chunkResult.chunks.length > pageSize"
            class="flex items-center justify-center gap-2 pt-4"
          >
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === 1"
              @click="currentPage--"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
              </svg>
            </button>
            <span class="text-sm text-gray-700">
              第 {{ currentPage }} / {{ totalPages }} 页
            </span>
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === totalPages"
              @click="currentPage++"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
              </svg>
            </button>
            <select
              v-model="pageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="currentPage = 1"
            >
              <option v-for="n in CHUNK_PAGE_SIZE_OPTIONS" :key="n" :value="n">{{ n }}条/页</option>
            </select>
          </div>
        </div>
      </div>

    </div>
    <!-- 策略参数配置弹窗 -->
    <Dialog
      v-model:visible="showParamsDialog"
      :title="selectedChunkStrategy?.display_name + ' 参数配置'"
      width="max-w-6xl"
    >
      <div v-if="selectedChunkStrategy" class="space-y-4">
         <!-- 策略说明（紧凑版） -->
         <div class="bg-blue-50/60 border border-blue-200 rounded-lg px-4 py-3 flex gap-3">
           <svg class="w-5 h-5 text-blue-600 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
             <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
           </svg>
           <p class="text-sm text-blue-700 leading-relaxed">{{ selectedChunkStrategy.description || '暂无详细描述' }}</p>
         </div>

         <!-- 参数配置区域 - 智能布局：有基础参数时左右分栏，否则占满全宽 -->
         <div class="grid grid-cols-1" :class="{ 'md:grid-cols-2 gap-4': mainParameters.length > 0 }">
            <!-- 基础参数 -->
            <div v-if="mainParameters.length > 0" class="space-y-2">
              <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
                <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
                </svg>
                基础参数
              </h5>
              <div class="bg-gray-50 rounded-lg border border-gray-200 p-4">
                <ParameterForm
                  :parameters="mainParameters"
                  :model-value="chunkStrategyParamsDict"
                  :cols="sideParameters.length > 0 ? 1 : 2"
                  @update:model-value="handleChunkStrategyParamsUpdate"
                />
              </div>
            </div>

            <!-- 高级参数 -->
            <div v-if="sideParameters.length > 0" class="space-y-2">
              <h5 class="text-sm font-semibold text-gray-700 flex items-center gap-2">
                <svg class="w-4 h-4 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h7" />
                </svg>
                {{ sidePanelMeta.title }}
              </h5>
              <p v-if="sidePanelMeta.desc" class="text-xs text-purple-500 -mt-1">{{ sidePanelMeta.desc }}</p>

              <!-- 分隔符预设（仅 recursive/separator 模式显示） -->
              <div v-if="separatorPresets.length > 0" class="bg-purple-50/30 border border-purple-100 rounded-lg px-3 py-2.5 space-y-1.5">
                <p class="text-xs text-purple-600 font-medium">常用分隔符预设</p>
                <div class="flex flex-wrap gap-1.5">
                  <button
                    v-for="preset in separatorPresets"
                    :key="preset.value"
                    type="button"
                    class="inline-flex items-center gap-1 px-2.5 py-1 text-xs rounded-md border transition-colors"
                    :class="chunkStrategyParamsDict['parent_separators'] === preset.value
                      ? 'bg-purple-600 text-white border-purple-600'
                      : 'bg-white text-purple-700 border-purple-200 hover:bg-purple-50'"
                    @click="applyPreset(preset.value)"
                  >
                    <span class="font-medium">{{ preset.label }}</span>
                    <span
                      class="font-mono opacity-70 max-w-[140px] truncate"
                      :class="chunkStrategyParamsDict['parent_separators'] === preset.value ? 'text-purple-100' : 'text-purple-400'"
                    >{{ preset.value }}</span>
                  </button>
                </div>
              </div>

              <div class="bg-purple-50/50 rounded-lg border border-purple-200 p-4">
                <ParameterForm
                  :parameters="sideParameters"
                  :model-value="chunkStrategyParamsDict"
                  :cols="mainParameters.length > 0 ? 1 : 2"
                  @update:model-value="handleChunkStrategyParamsUpdate"
                />
              </div>
            </div>
         </div>
      </div>

      <template #footer>
        <div class="flex items-center justify-between w-full gap-3">
          <!-- 左侧：验证正则按钮（仅 parent_separators 已填时显示） -->
          <button
            v-if="canValidateSeparator"
            class="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            :disabled="validatingSeparator"
            @click="handleValidateSeparator"
          >
            <svg v-if="!validatingSeparator" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <svg v-else class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
            </svg>
            {{ validatingSeparator ? '验证中…' : '验证正则' }}
          </button>
          <span v-else />
          <!-- 右侧：取消 / 确认 -->
          <div class="flex items-center gap-3">
            <button
              class="px-5 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              @click="showParamsDialog = false"
            >
              取消
            </button>
            <button
              class="px-5 py-2 text-sm font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition-colors"
              @click="showParamsDialog = false"
            >
              确认配置
            </button>
          </div>
        </div>
      </template>
    </Dialog>

    <!-- 正则验证结果弹窗 -->
    <Dialog
      v-model:visible="showValidateDialog"
      title="正则验证结果"
      width="max-w-2xl"
    >
      <div v-if="separatorValidateError" class="flex items-start gap-3 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
        <svg class="w-5 h-5 text-red-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
        <p class="text-sm text-red-700">{{ separatorValidateError }}</p>
      </div>

      <div v-else-if="separatorValidateResult" class="space-y-4">
        <!-- 统计摘要 -->
        <div class="grid grid-cols-3 gap-3">
          <div class="bg-indigo-50 border border-indigo-100 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-indigo-700">{{ separatorValidateResult.match_count }}</p>
            <p class="text-xs text-indigo-500 mt-0.5">正则匹配次数</p>
          </div>
          <div class="bg-emerald-50 border border-emerald-100 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-emerald-700">{{ separatorValidateResult.segment_count }}</p>
            <p class="text-xs text-emerald-500 mt-0.5">父块候选数</p>
          </div>
          <div class="bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 text-center">
            <p class="text-2xl font-bold text-gray-700">{{ separatorValidateResult.total_chars.toLocaleString() }}</p>
            <p class="text-xs text-gray-400 mt-0.5">文档总字符数</p>
          </div>
        </div>

        <!-- 未匹配警告 -->
        <div
          v-if="separatorValidateResult.match_count === 0"
          class="flex items-start gap-3 bg-amber-50 border border-amber-200 rounded-lg px-4 py-3"
        >
          <svg class="w-5 h-5 text-amber-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
          </svg>
          <p class="text-sm text-amber-700">正则未匹配到任何位置，整篇文档将作为单个父块。建议检查正则表达式或切换切块模式。</p>
        </div>

        <!-- 前 N 段预览 -->
        <div v-if="separatorValidateResult.preview.length > 0">
          <h4 class="text-sm font-semibold text-gray-700 mb-2">
            前 {{ separatorValidateResult.preview.length }} 个父块预览
            <span class="text-xs font-normal text-gray-400 ml-1">（每段截取前 200 字符）</span>
          </h4>
          <div class="space-y-2">
            <div
              v-for="seg in separatorValidateResult.preview"
              :key="seg.index"
              class="border border-gray-200 rounded-lg p-3 hover:border-indigo-200 transition-colors"
            >
              <div class="flex items-center gap-2 mb-1.5">
                <span class="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0">{{ seg.index }}</span>
                <span class="text-xs font-medium text-gray-500">{{ seg.char_count.toLocaleString() }} 字符</span>
              </div>
              <pre class="text-xs text-gray-700 whitespace-pre-wrap break-words leading-relaxed bg-gray-50 rounded p-2">{{ seg.content_preview }}</pre>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="flex justify-end">
          <button
            class="px-5 py-2 text-sm font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 transition-colors"
            @click="showValidateDialog = false"
          >
            关闭
          </button>
        </div>
      </template>
    </Dialog>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  getChunkStrategies,
  type ChunkingStrategy,
} from "@/services/configuration/chunkStrategyApi";
import {
  getLoadedDocuments,
  type LoadedDocumentListItem,
} from "@/services/resource/loadedDocumentApi";
import { chunkDocumentStream, validateSeparator, type ChunkDocumentResponse, type ValidateSeparatorResponse } from "@/services/pipeline/chunkDocumentApi";
import ParameterForm from "@/components/ui/ParameterForm.vue";
import Dialog from "@/components/ui/Dialog.vue";
import MiniStepper from "@/components/ui/MiniStepper.vue";
import PageHead from "@/components/ui/PageHead.vue";
import { useToast } from "@/composables/useToast";
import { createLogger } from "@/utils/logger";
import type { ParameterDefinition } from "@/types/parameter";
import { formatFileSize } from "@/utils/formatters";
import {
  convertParamsToBackendFormat,
  extractDefaultValues,
} from "@/utils/parameterConverter";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { getDocumentLoaderByCode, type DocumentLoader } from "@/services/configuration/documentLoaderApi";
import { getLocalEmbeddingModels, type EmbeddingModel } from "@/services/ai-config/embeddingModelApi";

const logger = createLogger("DocumentChunk");

const toast = useToast();
const router = useRouter();

const PIPELINE_STEPS = [
  { id: 'load', title: '加载文档', path: '/pipeline/document-load' },
  { id: 'chunk', title: '切分文档', path: '/pipeline/document-chunk' },
  { id: 'embed', title: '向量嵌入', path: '/pipeline/document-embed' },
  { id: 'store', title: '写入向量', path: '/pipeline/vector-store' },
]

// 嵌入模型相关
const embeddingModels = ref<EmbeddingModel[]>([]);
const loadingEmbeddingModels = ref(false);

// 已加载文档相关
const documents = ref<LoadedDocumentListItem[]>([]);
const selectedDocument = ref<LoadedDocumentListItem | null>(null);
const loadingDocuments = ref(false);

// 加载器信息（从选中的文档获取）
const loaderInfo = ref<DocumentLoader | null>(null);

// 切块策略相关
const chunkStrategies = ref<ChunkingStrategy[]>([]);
const selectedChunkStrategy = ref<ChunkingStrategy | null>(null);
const loadingChunkStrategies = ref(false);

// 参数编辑相关
const chunkStrategyParamsDict = ref<Record<string, any>>({});
const showParamsDialog = ref<boolean>(false);

// ==================== 分隔符预设 ====================

interface SeparatorPreset { label: string; value: string }

const SEPARATOR_PRESETS: Record<string, SeparatorPreset[]> = {
  recursive: [
    { label: '小说章节',   value: '第[一二三四五六七八九十百千零0-9]+章' },
    { label: '小说回目',   value: '第[一二三四五六七八九十百千零0-9]+回' },
    { label: '英文 Chapter', value: 'Chapter\\s+\\d+' },
    { label: '数字编号',   value: '^\\d+\\.\\s' },
  ],
  separator: [
    { label: '法条',   value: '第[一二三四五六七八九十百千零0-9]+条' },
    { label: '法章',   value: '第[一二三四五六七八九十百千零0-9]+章' },
    { label: '法节',   value: '第[一二三四五六七八九十百千零0-9]+节' },
    { label: 'Article', value: 'Article\\s+\\d+' },
    { label: 'Section', value: 'Section\\s+\\d+' },
  ],
  markdown_header: [],
};

const separatorPresets = computed<SeparatorPreset[]>(() => {
  const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
  const hasSepParam = (selectedChunkStrategy.value?.parameters as unknown as any[] | undefined)
    ?.some((p: any) => p.name === 'parent_separators');
  if (!hasSepParam) return [];
  return SEPARATOR_PRESETS[mode] ?? [];
});

const applyPreset = (value: string) => {
  chunkStrategyParamsDict.value = { ...chunkStrategyParamsDict.value, parent_separators: value };
};

// 侧边栏参数关键词（需要独立展示的复杂参数，如分段标识、层级识别等）
const SIDE_PARAM_KEYWORDS = [
  'separators',          // 分段标识符
  'delimiter',           // 分隔符
  'headers_to_split_on', // 层级识别配置 (Markdown标题)
  'selectors',           // CSS/HTML 选择器
  'sections',            // 章节配置
  'levels',              // 层级深度
  'rules'                // 通用规则
];

// parent_child 策略中始终归属右侧面板的字段（从左侧排除）
const PARENT_CHILD_SIDE_NAMES = new Set(['parent_separators', 'is_separator_regex', 'headers_to_split_on']);

function _withHeadersChildren(p: ParameterDefinition): ParameterDefinition {
  if (p.name === 'headers_to_split_on' && p.type === 'array' && !p.children) {
    return {
      ...p,
      children: [
        { name: 'name',   type: 'string' as const, label: '层级名称',     widget: 'input' as const, default: '', required: true,  placeholder: '例如：Header 1, Header 2, Header 3' },
        { name: 'symbol', type: 'string' as const, label: 'Markdown 符号', widget: 'input' as const, default: '', required: true,  placeholder: '例如：#, ##, ###' },
      ] satisfies ParameterDefinition[],
    } satisfies ParameterDefinition;
  }
  return p;
}

// 计算主区域参数（左侧）
const mainParameters = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return [];
  const params = selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[];

  const processedParams = params.map(p => {
    if (selectedChunkStrategy.value?.strategy_code === 'semantic' && p.name === 'embedding_model') {
      return {
        ...p,
        widget: 'select' as const,
        options: embeddingModels.value.map(model => ({
          label: `${model.provider_display_name} - ${model.model_display_name}`,
          value: model.model_name,
          desc: model.description || `${model.provider} 本地模型，支持维度: ${model.dimensions.join(', ')}`,
        })),
        default: p.default || (embeddingModels.value.length > 0 ? embeddingModels.value[0].model_name : undefined),
        description: `选择本地嵌入模型用于语义切块。共 ${embeddingModels.value.length} 个本地模型可用。`,
      };
    }
    return p;
  });

  if (selectedChunkStrategy.value?.strategy_code === 'parent_child') {
    // parent_child：将分隔符/标题相关字段全部移至右侧，左侧只保留通用参数
    return processedParams.filter(p => !PARENT_CHILD_SIDE_NAMES.has(p.name));
  }

  return processedParams.filter(p =>
    !SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k))
  );
});

// 计算侧边区域参数（右侧：分段符、层级配置等）
const sideParameters = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return [];
  const params = selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[];

  if (selectedChunkStrategy.value?.strategy_code === 'parent_child') {
    const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
    if (mode === 'markdown_header') {
      // 仅展示标题层级配置
      return params.filter(p => p.name === 'headers_to_split_on').map(_withHeadersChildren);
    }
    // recursive / separator：仅展示分隔符相关字段
    return params.filter(p => p.name === 'parent_separators' || p.name === 'is_separator_regex');
  }

  return params
    .filter(p => SIDE_PARAM_KEYWORDS.some(k => p.name.toLowerCase().includes(k)))
    .map(_withHeadersChildren);
});

// 右侧面板标题与说明（parent_child 模式感知）
const sidePanelMeta = computed(() => {
  if (selectedChunkStrategy.value?.strategy_code !== 'parent_child') {
    return { title: '高级配置', desc: '' };
  }
  const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
  if (mode === 'markdown_header') {
    return { title: '标题层级配置', desc: '按 Markdown 标题边界切分父块，每个标题段落独立成块' };
  }
  if (mode === 'separator') {
    return { title: '分隔符配置', desc: '每处匹配开启一个父块，适合法条、政策条款等结构化文档' };
  }
  return { title: '分隔符配置', desc: '作为 RCTS 首选分隔符尝试，未命中时自动按大小兜底切分' };
});

// 计算已修改的参数数量 (简单比较，只计算第一层)
const modifiedParamsCount = computed(() => {
  if (!selectedChunkStrategy.value?.parameters) return 0;
  
  let count = 0;
  const defaultValues = extractDefaultValues(selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]);
  
  for (const key in chunkStrategyParamsDict.value) {
    if (JSON.stringify(chunkStrategyParamsDict.value[key]) !== JSON.stringify(defaultValues[key])) {
      count++;
    }
  }
  return count;
});


// 正则验证状态
const validatingSeparator = ref(false);
const showValidateDialog = ref(false);
const separatorValidateResult = ref<ValidateSeparatorResponse['data'] | null>(null);
const separatorValidateError = ref<string | null>(null);

// 是否应显示验证按钮（separator/recursive 模式且已填分隔符）
const canValidateSeparator = computed(() => {
  if (!selectedDocument.value) return false;
  const mode = (chunkStrategyParamsDict.value['parent_mode'] as string) || 'recursive';
  if (mode === 'markdown_header') return false;
  const params = selectedChunkStrategy.value?.parameters as unknown as any[] | undefined;
  if (!params) return false;
  if (!params.some((p: any) => p.name === 'parent_separators')) return false;
  const sep = chunkStrategyParamsDict.value['parent_separators'];
  return typeof sep === 'string' ? sep.trim().length > 0 : Array.isArray(sep) && sep.length > 0;
});

const handleValidateSeparator = async () => {
  if (!selectedDocument.value) return;
  const sep = chunkStrategyParamsDict.value['parent_separators'];
  const separatorStr = Array.isArray(sep) ? sep[0] : sep;
  if (!separatorStr) return;

  const isRegex = chunkStrategyParamsDict.value['is_separator_regex'] !== false;

  validatingSeparator.value = true;
  separatorValidateResult.value = null;
  separatorValidateError.value = null;

  try {
    const resp = await validateSeparator(
      selectedDocument.value.doc_id,
      separatorStr,
      isRegex,
      5
    );
    if (resp.success && resp.data) {
      separatorValidateResult.value = resp.data;
    } else {
      separatorValidateError.value = resp.error || '验证失败';
    }
  } catch (e: any) {
    separatorValidateError.value = e?.response?.data?.detail || e?.message || '验证请求失败';
  } finally {
    validatingSeparator.value = false;
    showValidateDialog.value = true;
  }
};

// 切块结果
const chunkResult = ref<ChunkDocumentResponse['data'] | null>(null);
const loading = ref(false);

// 流式切块状态
const isStreaming = ref(false);
const streamProgress = ref(0);
const streamMessage = ref('');
let chunkAbortController: AbortController | null = null;

onBeforeUnmount(() => {
  chunkAbortController?.abort();
});

// 分页相关
const CHUNK_PAGE_SIZE_OPTIONS = [10, 20, 50]
const currentPage = ref(1);
const pageSize = ref(20);

// 计算分页后的chunks
const paginatedChunks = computed(() => {
  if (!chunkResult.value?.chunks) return [];
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return chunkResult.value.chunks.slice(start, end);
});

// 计算总页数
const totalPages = computed(() => {
  if (!chunkResult.value?.chunks) return 1;
  return Math.ceil(chunkResult.value.chunks.length / pageSize.value);
});

// 获取chunk编号（考虑分页）
const getChunkNumber = (index: number) => {
  return (currentPage.value - 1) * pageSize.value + index + 1;
};

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString("zh-CN");
};

// 加载已加载文档列表
const loadDocuments = async () => {
  loadingDocuments.value = true;
  try {
    const response = await getLoadedDocuments(1, 100); // 获取前100条
    if (response.success && response.data) {
      documents.value = response.data.items;
    } else {
      toast.error("加载文档列表失败");
    }
  } catch (_error: unknown) {
    let message = "加载文档列表失败";
    if (_error && typeof _error === "object" && "response" in _error) {
      const err = _error as { response?: { data?: { detail?: string } } };
      message = err.response?.data?.detail || message;
    }
    toast.error(message);
  } finally {
    loadingDocuments.value = false;
  }
};

// 处理文档变更
const handleDocumentChange = async () => {
  if (!selectedDocument.value) {
    chunkStrategies.value = [];
    selectedChunkStrategy.value = null;
    chunkStrategyParamsDict.value = {};
    showParamsDialog.value = false;
    loaderInfo.value = null;
    return;
  }

  // 根据加载器编码获取加载器信息
  try {
    const response = await getDocumentLoaderByCode(selectedDocument.value.loading_code);
    if (response.success && response.data) {
      loaderInfo.value = response.data;
    }
  } catch (error: unknown) {
    // 获取加载器信息失败不影响切块策略加载
    logger.warn("获取加载器信息失败:", error);
  }

  // 直接查询所有启用的切块策略（动态从数据库获取）
  loadingChunkStrategies.value = true;
  try {
    const strategyResponse = await getChunkStrategies(1, 100); // 获取前100个启用的策略
    if (strategyResponse.success && strategyResponse.data) {
      // 过滤出启用的策略
      chunkStrategies.value = strategyResponse.data.items.filter(s => s.is_enable);
      // 默认选中第一个
      if (chunkStrategies.value.length > 0) {
        selectedChunkStrategy.value = chunkStrategies.value[0];
        handleChunkStrategyChange();
      } else {
        toast.warning("没有可用的切块策略");
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } } };
    toast.error(err.response?.data?.detail || "加载切块策略列表失败");
  } finally {
    loadingChunkStrategies.value = false;
  }
};

// 处理切块策略变更
const handleChunkStrategyChange = async () => {
  if (!selectedChunkStrategy.value) {
    chunkStrategyParamsDict.value = {};
    return;
  }

  // 如果选择的是语义切块策略，加载本地嵌入模型列表
  if (selectedChunkStrategy.value.strategy_code === 'semantic') {
    await loadEmbeddingModels();
  }

  // 初始化切块策略参数：从参数定义中提取默认值
  if (selectedChunkStrategy.value.parameters && Array.isArray(selectedChunkStrategy.value.parameters) && selectedChunkStrategy.value.parameters.length > 0) {
    chunkStrategyParamsDict.value = extractDefaultValues(
      selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]
    );
  } else {
    chunkStrategyParamsDict.value = {};
  }
};

// 加载本地嵌入模型列表
const loadEmbeddingModels = async () => {
  // 如果已经加载过，且列表不为空，则跳过
  if (embeddingModels.value.length > 0) {
    return;
  }

  loadingEmbeddingModels.value = true;
  try {
    const response = await getLocalEmbeddingModels(1, 100);
    if (response.success && response.data) {
      embeddingModels.value = response.data.items;
    } else {
      toast.error("加载嵌入模型列表失败");
    }
  } catch (_error: unknown) {
    let message = "加载嵌入模型列表失败";
    if (_error && typeof _error === "object" && "response" in _error) {
      const err = _error as { response?: { data?: { detail?: string } } };
      message = err.response?.data?.detail || message;
    }
    toast.error(message);
  } finally {
    loadingEmbeddingModels.value = false;
  }
};

// 重置切块策略参数（未使用，保留以备将来使用）
// const resetChunkStrategyParams = () => {
//   if (selectedChunkStrategy.value?.parameters) {
//     chunkStrategyParamsDict.value = extractDefaultValues(
//       selectedChunkStrategy.value.parameters as ParameterDefinition[]
//     );
//     toast.success("已重置为默认参数");
//   }
// };

// 处理切块策略参数更新
const handleChunkStrategyParamsUpdate = (value: Record<string, any>) => {
  chunkStrategyParamsDict.value = value;
};

import { getChunkedDocumentDetail } from "@/services/resource/chunkedDocumentApi";

// ... (existing code)

// 处理文档切块（流式 SSE）
const handleChunkDocument = async () => {
  if (!selectedDocument.value || !selectedChunkStrategy.value) {
    return;
  }

  // 转换切块策略参数（使用通用工具函数）
  let chunkStrategyParams: Record<string, any> | undefined;
  if (
    Object.keys(chunkStrategyParamsDict.value).length > 0 &&
    selectedChunkStrategy.value?.parameters
  ) {
    chunkStrategyParams = convertParamsToBackendFormat(
      chunkStrategyParamsDict.value,
      selectedChunkStrategy.value.parameters as unknown as ParameterDefinition[]
    );
    // 如果转换后为空对象，则设为 undefined
    if (Object.keys(chunkStrategyParams).length === 0) {
      chunkStrategyParams = undefined;
    }
  }

  // 重置流式状态
  isStreaming.value = true;
  streamProgress.value = 0;
  streamMessage.value = '准备切块...';
  chunkResult.value = null;
  currentPage.value = 1;
  loading.value = true;

  chunkAbortController = new AbortController();
  try {
    for await (const event of chunkDocumentStream(
      {
        file_id: selectedDocument.value.doc_id,
        chunk_strategy: selectedChunkStrategy.value.strategy_code,
        chunk_strategy_params: chunkStrategyParams,
      },
      chunkAbortController.signal
    )) {
      if (event.type === 'progress') {
        streamProgress.value = event.value;
        streamMessage.value = event.message;
      } else if (event.type === 'done') {
        // SSE 不再返回全量 chunks，只返回元数据
        chunkResult.value = {
          file_path: '',
          filename: '',
          metadata: event.metadata,
          chunks: [],
        };
        streamProgress.value = 100;
        streamMessage.value = `切块任务已完成，正在加载预览数据...`;

        // 手动请求第一页预览数据
        try {
          const detailRes = await getChunkedDocumentDetail(event.metadata.id, 1, pageSize.value);
          if (detailRes.success && detailRes.data) {
             chunkResult.value.chunks = detailRes.data.chunks;
          }
        } catch (e) {
          logger.warn("加载预览数据失败:", e);
        }

        streamMessage.value = `切块完成，共 ${event.total} 个切块`;
        toast.success(`切分文档成功，共 ${event.total} 个切块`);
        break;
      } else if (event.type === 'error') {
        toast.error(event.message || '切分文档失败');
        break;
      }
    }
  } catch (_error: unknown) {
    let message = '切分文档失败';
    if (_error && typeof _error === 'object' && 'message' in _error) {
      message = (_error as Error).message || message;
    }
    toast.error(message);
  } finally {
    loading.value = false;
    isStreaming.value = false;
  }
};

// 组件挂载时加载文档列表
onMounted(() => {
  loadDocuments();
});
</script>
