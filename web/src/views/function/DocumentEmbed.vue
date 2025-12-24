<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
        <div class="p-2 bg-blue-100 rounded-lg">
          <svg
            class="h-6 w-6 text-blue-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M13 10V3L4 14h7v7l9-11h-7z"
            />
          </svg>
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          文档嵌入
        </h2>
      </div>

      <!-- 源文档类型选择 -->
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-blue-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          源文档类型
        </label>
        <div class="flex items-center gap-4">
          <label class="flex items-center gap-2 cursor-pointer">
            <input
              type="radio"
              value="loaded"
              v-model="sourceType"
              @change="handleSourceTypeChange"
              class="w-4 h-4 text-blue-600 focus:ring-blue-500"
            />
            <span class="text-sm text-gray-700">已加载文档</span>
          </label>
          <label class="flex items-center gap-2 cursor-pointer">
            <input
              type="radio"
              value="chunked"
              v-model="sourceType"
              @change="handleSourceTypeChange"
              class="w-4 h-4 text-blue-600 focus:ring-blue-500"
            />
            <span class="text-sm text-gray-700">已切块文档</span>
          </label>
        </div>
      </div>

      <!-- 已加载文档选择 -->
      <div v-if="sourceType === 'loaded'" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-blue-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          选择已加载文档
        </label>
        <div class="relative">
          <select
            v-model="selectedLoadedDocument"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleLoadedDocumentChange"
            :disabled="loadingLoadedDocuments"
          >
            <option :value="null">请选择文档</option>
            <option
              v-for="doc in loadedDocuments"
              :key="doc.file_id"
              :value="doc"
            >
              {{ doc.file_name }}
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              v-if="loadingLoadedDocuments"
              class="animate-spin h-5 w-5 text-gray-400"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <svg
              v-else
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedLoadedDocument" class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">加载器</span>
            <span class="text-xs text-gray-900">{{ selectedLoadedDocument.loader_name }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文档数量</span>
            <span class="text-xs text-gray-900">{{ selectedLoadedDocument.total_documents }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文件大小</span>
            <span class="text-xs text-gray-900">{{ selectedLoadedDocument.file_size ? formatFileSize(selectedLoadedDocument.file_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 已切块文档选择 -->
      <div v-if="sourceType === 'chunked'" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-purple-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM14 5a1 1 0 011-1h4a1 1 0 011 1v7a1 1 0 01-1 1h-4a1 1 0 01-1-1V5zM4 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1H5a1 1 0 01-1-1v-3zM14 16a1 1 0 011-1h4a1 1 0 011 1v3a1 1 0 01-1 1h-4a1 1 0 01-1-1v-3z"
            />
          </svg>
          选择已切块文档
        </label>
        <div class="relative">
          <select
            v-model="selectedChunkedDocument"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleChunkedDocumentChange"
            :disabled="loadingChunkedDocuments"
          >
            <option :value="null">请选择文档</option>
            <option
              v-for="doc in chunkedDocuments"
              :key="doc.chunk_file_id"
              :value="doc"
            >
              {{ doc.file_name }} ({{ doc.total_chunks }} 个切块)
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              v-if="loadingChunkedDocuments"
              class="animate-spin h-5 w-5 text-gray-400"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <svg
              v-else
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>

        <!-- 已选文档信息 -->
        <div v-if="selectedChunkedDocument" class="bg-gray-50 rounded-lg border border-gray-200 p-3 space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">切块策略</span>
            <span class="text-xs text-gray-900">{{ selectedChunkedDocument.chunk_strategy_name }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">切块数量</span>
            <span class="text-xs text-gray-900">{{ selectedChunkedDocument.total_chunks }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-gray-600">文件大小</span>
            <span class="text-xs text-gray-900">{{ selectedChunkedDocument.file_size ? formatFileSize(selectedChunkedDocument.file_size) : '-' }}</span>
          </div>
        </div>
      </div>

      <!-- 嵌入模型提供商选择 -->
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-green-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4"
            />
          </svg>
          嵌入模型提供商
        </label>
        <div class="relative">
          <select
            v-model="selectedProvider"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleProviderChange"
            :disabled="loadingEmbeddingModels"
          >
            <option :value="null">请选择提供商</option>
            <option
              v-for="provider in uniqueProviders"
              :key="provider"
              :value="provider"
            >
              {{ provider }}
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              v-if="loadingEmbeddingModels"
              class="animate-spin h-5 w-5 text-gray-400"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <svg
              v-else
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>
      </div>

      <!-- 嵌入模型选择 -->
      <div v-if="selectedProvider && availableModels.length > 0" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-green-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"
            />
          </svg>
          选择嵌入模型
        </label>
        <div class="relative">
          <select
            v-model="selectedModel"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleModelChange"
          >
            <option :value="null">请选择模型</option>
            <option
              v-for="model in availableModels"
              :key="model.model_name"
              :value="model"
            >
              {{ model.model_display_name }}
            </option>
          </select>
          <div
            class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
          >
            <svg
              class="h-5 w-5 text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </div>
        </div>

        <!-- 模型描述 -->
        <p
          v-if="selectedModel && selectedModel.description"
          class="text-xs text-gray-500 leading-relaxed"
        >
          {{ selectedModel.description }}
        </p>
      </div>

      <!-- 参数配置 -->
      <div v-if="selectedModel" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <!-- 向量维度 -->
        <div>
          <label class="block text-sm font-semibold text-gray-800 mb-2">
            向量维度
          </label>
          <div class="relative">
            <select
              v-model="selectedDimension"
              class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            >
              <option
                v-for="dim in selectedModel.dimensions"
                :key="dim"
                :value="dim"
              >
                {{ dim }}
              </option>
            </select>
            <div
              class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none"
            >
              <svg
                class="h-5 w-5 text-gray-400"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M19 9l-7 7-7-7"
                />
              </svg>
            </div>
          </div>
          <p class="text-xs text-gray-500 mt-1">
            默认值: {{ selectedModel.dimensions[0] }}
          </p>
        </div>

        <!-- 最大输入长度 -->
        <div>
          <label class="block text-sm font-semibold text-gray-800 mb-2">
            最大输入长度
          </label>
          <input
            v-model.number="maxInputLength"
            type="number"
            :min="1"
            :max="selectedModel.max_input_length || undefined"
            class="w-full px-4 py-2.5 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 transition-all hover:border-gray-300 shadow-sm"
            placeholder="留空使用默认值"
          />
          <p class="text-xs text-gray-500 mt-1">
            <span v-if="selectedModel.max_input_length">
              最大值: {{ selectedModel.max_input_length }}（不得超过此值）
            </span>
            <span v-else>无限制</span>
          </p>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div v-if="canStartEmbedding" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
        <button
          class="w-full px-6 py-3 bg-gradient-to-r from-blue-600 to-blue-700 text-white rounded-lg font-semibold shadow-lg hover:from-blue-700 hover:to-blue-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
          :disabled="loading"
          @click="handleEmbedDocument"
        >
          <span class="flex items-center justify-center gap-2">
            <svg
              v-if="loading"
              class="animate-spin h-5 w-5"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <svg
              v-else
              class="h-5 w-5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M13 10V3L4 14h7v7l9-11h-7z"
              />
            </svg>
            {{ loading ? '嵌入中...' : '开始向量映射' }}
          </span>
        </button>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!embedResult" class="text-center text-gray-500 py-12">
        <p>请选择源文档和嵌入模型后开始向量映射</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">嵌入结果</h3>
            <p class="text-sm text-gray-500 mt-1">
              嵌入数量: {{ embedResult.metadata.total_items }}
            </p>
          </div>
          <div class="text-sm text-gray-600">
            <span>文件: {{ embedResult.metadata.file_name }}</span>
            <span class="ml-4">耗时: {{ embedResult.metadata.embed_duration }}秒</span>
          </div>
        </div>

        <!-- 嵌入信息卡片 -->
        <details class="bg-white border border-gray-200 rounded-lg">
          <summary class="cursor-pointer p-6 text-sm font-semibold text-gray-700 hover:text-gray-900 hover:bg-gray-50 select-none">
            嵌入元数据信息
          </summary>
          <div class="p-6 pt-0 space-y-4">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.embed_file_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">源类型</label>
                <p class="text-sm text-gray-900 mt-1">
                  <span
                    :class="embedResult.metadata.source_type === 'loaded' ? 'bg-blue-100 text-blue-800' : 'bg-purple-100 text-purple-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ embedResult.metadata.source_type === 'loaded' ? '已加载文档' : '已切块文档' }}
                  </span>
                </p>
              </div>
              <div v-if="embedResult.metadata.file_id">
                <label class="text-sm font-semibold text-gray-600">原始文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.file_id }}</p>
              </div>
              <div v-if="embedResult.metadata.chunk_file_id">
                <label class="text-sm font-semibold text-gray-600">切块文件ID</label>
                <p class="text-sm text-gray-900 font-mono mt-1">{{ embedResult.metadata.chunk_file_id }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">文件名</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.file_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入提供商</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embedding_provider }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入模型</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embedding_model_display_name }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">向量维度</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.dimension }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">最大输入长度</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.max_input_length || '无限制' }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入数量</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.total_items }}</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入耗时</label>
                <p class="text-sm text-gray-900 mt-1">{{ embedResult.metadata.embed_duration }}秒</p>
              </div>
              <div>
                <label class="text-sm font-semibold text-gray-600">嵌入时间</label>
                <p class="text-sm text-gray-900 mt-1">{{ formatTimestamp(embedResult.metadata.timestamp) }}</p>
              </div>
            </div>
          </div>
        </details>

        <!-- 嵌入列表预览 -->
        <div v-if="embedResult.embeddings && embedResult.embeddings.length > 0" class="space-y-4">
          <h4 class="text-lg font-semibold text-gray-900">嵌入内容预览</h4>
          <div class="grid grid-cols-1 gap-3">
            <div
              v-for="(item, index) in paginatedEmbeddings"
              :key="index"
              class="bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl p-4 hover:shadow-md transition-shadow relative group"
            >
              <!-- 顶部：索引和操作按钮 -->
              <div class="flex items-center justify-between mb-3">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-gray-900">
                    #{{ getEmbeddingNumber(index) }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                    维度 {{ item.dimension }}
                  </span>
                  <span class="text-xs px-2 py-0.5 rounded-full bg-green-50 text-green-700 border border-green-100">
                    向量长度 {{ item.embedding.length }}
                  </span>
                </div>
                <button
                  class="p-1.5 text-gray-400 hover:text-blue-600 transition-colors"
                  title="数据预览"
                  @click="viewEmbeddingPreview(item)"
                >
                  <svg
                    class="w-4 h-4"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                    />
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"
                    />
                  </svg>
                </button>
              </div>

              <!-- 内容区域 -->
              <div>
                <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words leading-relaxed max-h-48 overflow-y-auto bg-white/70 rounded-lg border border-gray-100 p-3">{{ item.content }}</pre>
              </div>
            </div>
          </div>

          <!-- 数据预览弹窗 -->
          <div
            v-if="showPreviewModal && previewEmbedding"
            class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
            @click.self="closePreviewModal"
          >
            <div
              class="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col"
              @click.stop
            >
              <!-- 弹窗头部 -->
              <div class="flex items-center justify-between p-4 border-b border-gray-200">
                <h3 class="text-lg font-semibold text-gray-900">数据预览</h3>
                <button
                  class="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                  @click="closePreviewModal"
                >
                  <svg
                    class="w-5 h-5"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M6 18L18 6M6 6l12 12"
                    />
                  </svg>
                </button>
              </div>

              <!-- 弹窗内容 -->
              <div class="flex-1 overflow-y-auto p-6">
                <!-- 内容 -->
                <div class="mb-6">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">内容</h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-sans leading-relaxed">{{ previewEmbedding?.content || '' }}</pre>
                  </div>
                </div>

                <!-- 元数据 -->
                <div class="mb-6">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">元数据</h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-mono leading-relaxed">{{ JSON.stringify(previewEmbedding?.metadata || {}, null, 2) }}</pre>
                  </div>
                </div>

                <!-- 向量预览（只显示前10个值） -->
                <div>
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">
                    向量嵌入（维度: {{ previewEmbedding?.dimension }}, 显示前10个值）
                  </h4>
                  <div class="bg-gray-50 rounded-lg p-4 border border-gray-200">
                    <pre class="text-sm text-gray-900 whitespace-pre-wrap break-words font-mono leading-relaxed">{{ JSON.stringify((previewEmbedding?.embedding || []).slice(0, 10), null, 2) }}</pre>
                    <p class="text-xs text-gray-500 mt-2">
                      总共有 {{ previewEmbedding?.embedding?.length || 0 }} 个值
                    </p>
                  </div>
                </div>
              </div>

              <!-- 弹窗底部 -->
              <div class="flex items-center justify-end gap-3 p-4 border-t border-gray-200">
                <button
                  class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
                  @click="closePreviewModal"
                >
                  关闭
                </button>
              </div>
            </div>
          </div>

          <!-- 分页控制 -->
          <div
            v-if="embedResult.embeddings.length > pageSize"
            class="flex items-center justify-center gap-2 pt-4"
          >
            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === 1"
              @click="currentPage--"
            >
              <svg
                class="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M15 19l-7-7 7-7"
                />
              </svg>
            </button>

            <div class="flex items-center gap-1">
              <button
                v-for="page in visiblePages"
                :key="page"
                class="px-3 py-1.5 border rounded-md text-sm"
                :class="
                  page === currentPage
                    ? 'bg-blue-600 text-white border-blue-600'
                    : 'border-gray-300 hover:bg-gray-50'
                "
                @click="currentPage = page"
              >
                {{ page }}
              </button>
              <span v-if="showEllipsis" class="px-2 text-gray-500">...</span>
              <button
                v-if="totalPages > 1"
                class="px-3 py-1.5 border border-gray-300 rounded-md text-sm hover:bg-gray-50"
                :class="
                  currentPage === totalPages
                    ? 'bg-blue-600 text-white border-blue-600'
                    : ''
                "
                @click="currentPage = totalPages"
              >
                {{ totalPages }}
              </button>
            </div>

            <button
              class="px-3 py-1.5 border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="currentPage === totalPages"
              @click="currentPage++"
            >
              <svg
                class="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M9 5l7 7-7 7"
                />
              </svg>
            </button>

            <select
              v-model="pageSize"
              class="ml-4 px-2 py-1.5 border border-gray-300 rounded-md text-sm"
              @change="currentPage = 1"
            >
              <option :value="10">10条/页</option>
              <option :value="20">20条/页</option>
              <option :value="50">50条/页</option>
              <option :value="100">100条/页</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  getLoadedDocuments,
  type LoadedDocumentListItem,
} from "@/api/loadedDocumentApi";
import {
  getChunkedDocuments,
  type ChunkedDocumentListItem,
} from "@/api/chunkedDocumentApi";
import {
  getEmbeddingModels,
  type EmbeddingModel,
} from "@/api/embeddingModelApi";
import { embedDocument, type EmbeddingItem } from "@/api/embeddingDocumentApi";
import { useToast } from "@/composables/useToast";
import { formatFileSize } from "@/utils/formatters";
import { computed, onMounted, ref, watch } from "vue";

const toast = useToast();

// 源类型选择
const sourceType = ref<'loaded' | 'chunked' | null>(null);

// 已加载文档相关
const loadedDocuments = ref<LoadedDocumentListItem[]>([]);
const selectedLoadedDocument = ref<LoadedDocumentListItem | null>(null);
const loadingLoadedDocuments = ref(false);

// 已切块文档相关
const chunkedDocuments = ref<ChunkedDocumentListItem[]>([]);
const selectedChunkedDocument = ref<ChunkedDocumentListItem | null>(null);
const loadingChunkedDocuments = ref(false);

// 嵌入模型相关
const embeddingModels = ref<EmbeddingModel[]>([]);
const loadingEmbeddingModels = ref(false);
const selectedProvider = ref<string | null>(null);
const selectedModel = ref<EmbeddingModel | null>(null);
const selectedDimension = ref<number | null>(null);
const maxInputLength = ref<number | null>(null);

// 嵌入结果
const embedResult = ref<any>(null);
const loading = ref(false);

// 分页相关
const currentPage = ref(1);
const pageSize = ref(20);

// 计算可用的提供商列表（按照数据库返回的顺序，保持首次出现的顺序）
const uniqueProviders = computed(() => {
  const providers: string[] = [];
  const seen = new Set<string>();
  
  // 按照模型在数组中的顺序（即数据库返回的顺序）提取提供商
  embeddingModels.value
    .filter((model) => model.is_enabled)
    .forEach((model) => {
      if (!seen.has(model.provider_display_name)) {
        providers.push(model.provider_display_name);
        seen.add(model.provider_display_name);
      }
    });
  
  return providers;
});

// 计算当前提供商下可用的模型列表
const availableModels = computed(() => {
  if (!selectedProvider.value) return [];
  return embeddingModels.value.filter(
    (model) =>
      model.provider_display_name === selectedProvider.value && model.is_enabled
  );
});

// 计算是否可以开始嵌入
const canStartEmbedding = computed(() => {
  if (sourceType.value === 'loaded') {
    return (
      selectedLoadedDocument.value !== null &&
      selectedProvider.value !== null &&
      selectedModel.value !== null
    );
  } else if (sourceType.value === 'chunked') {
    return (
      selectedChunkedDocument.value !== null &&
      selectedProvider.value !== null &&
      selectedModel.value !== null
    );
  }
  return false;
});

// 计算分页后的嵌入项
const paginatedEmbeddings = computed(() => {
  if (!embedResult.value?.embeddings) return [];
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return embedResult.value.embeddings.slice(start, end);
});

// 计算总页数
const totalPages = computed(() => {
  if (!embedResult.value?.embeddings) return 1;
  return Math.ceil(embedResult.value.embeddings.length / pageSize.value);
});

// 计算可见的页码
const visiblePages = computed(() => {
  const pages: (number | string)[] = [];
  const total = totalPages.value;
  const current = currentPage.value;

  if (total <= 7) {
    for (let i = 1; i <= total; i++) {
      pages.push(i);
    }
  } else {
    if (current <= 3) {
      for (let i = 1; i <= 5; i++) {
        pages.push(i);
      }
    } else if (current >= total - 2) {
      for (let i = total - 4; i <= total; i++) {
        pages.push(i);
      }
    } else {
      for (let i = current - 2; i <= current + 2; i++) {
        pages.push(i);
      }
    }
  }

  return pages.filter((p) => typeof p === "number") as number[];
});

// 是否显示省略号
const showEllipsis = computed(() => {
  return totalPages.value > 7 && currentPage.value < totalPages.value - 3;
});

// 获取嵌入项编号（考虑分页）
const getEmbeddingNumber = (index: number) => {
  return (currentPage.value - 1) * pageSize.value + index + 1;
};

// 预览的嵌入数据
const previewEmbedding = ref<EmbeddingItem | null>(null);
const showPreviewModal = ref(false);

// 查看嵌入数据预览
const viewEmbeddingPreview = (item: EmbeddingItem) => {
  previewEmbedding.value = item;
  showPreviewModal.value = true;
};

// 关闭预览弹窗
const closePreviewModal = () => {
  showPreviewModal.value = false;
  previewEmbedding.value = null;
};

// 格式化时间戳
const formatTimestamp = (timestamp: string): string => {
  return new Date(timestamp).toLocaleString("zh-CN");
};

// 处理源类型变更
const handleSourceTypeChange = () => {
  selectedLoadedDocument.value = null;
  selectedChunkedDocument.value = null;
  embedResult.value = null;
  
  if (sourceType.value === 'loaded') {
    loadLoadedDocuments();
  } else if (sourceType.value === 'chunked') {
    loadChunkedDocuments();
  }
};

// 加载已加载文档列表
const loadLoadedDocuments = async () => {
  loadingLoadedDocuments.value = true;
  try {
    const response = await getLoadedDocuments(1, 100); // 获取前100条
    if (response.success && response.data) {
      loadedDocuments.value = response.data.items;
    } else {
      toast.error("加载文档列表失败");
    }
  } catch (error: any) {
    console.error("加载文档列表失败:", error);
    toast.error(error.response?.data?.detail || "加载文档列表失败");
  } finally {
    loadingLoadedDocuments.value = false;
  }
};

// 加载已切块文档列表
const loadChunkedDocuments = async () => {
  loadingChunkedDocuments.value = true;
  try {
    const response = await getChunkedDocuments(1, 100); // 获取前100条
    if (response.success && response.data) {
      chunkedDocuments.value = response.data.items;
    } else {
      toast.error("加载切块文档列表失败");
    }
  } catch (error: any) {
    console.error("加载切块文档列表失败:", error);
    toast.error(error.response?.data?.detail || "加载切块文档列表失败");
  } finally {
    loadingChunkedDocuments.value = false;
  }
};

// 处理已加载文档变更
const handleLoadedDocumentChange = () => {
  embedResult.value = null;
};

// 处理已切块文档变更
const handleChunkedDocumentChange = () => {
  embedResult.value = null;
};

// 加载嵌入模型列表
const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true;
  try {
    const response = await getEmbeddingModels(1, 100); // 获取前100条
    if (response.success && response.data) {
      embeddingModels.value = response.data.items.filter((model) => model.is_enabled);
    } else {
      toast.error("加载嵌入模型列表失败");
    }
  } catch (error: any) {
    console.error("加载嵌入模型列表失败:", error);
    toast.error(error.response?.data?.detail || "加载嵌入模型列表失败");
  } finally {
    loadingEmbeddingModels.value = false;
  }
};

// 处理提供商变更
const handleProviderChange = () => {
  selectedModel.value = null;
  selectedDimension.value = null;
  maxInputLength.value = null;
  embedResult.value = null;
};

// 处理模型变更
const handleModelChange = () => {
  if (selectedModel.value) {
    // 设置默认维度
    if (selectedModel.value.dimensions && selectedModel.value.dimensions.length > 0) {
      selectedDimension.value = selectedModel.value.dimensions[0];
    }
    // 设置默认最大输入长度
    maxInputLength.value = selectedModel.value.max_input_length || null;
  } else {
    selectedDimension.value = null;
    maxInputLength.value = null;
  }
  embedResult.value = null;
};

// 监听模型选择，更新维度选择
watch(selectedModel, (newModel) => {
  if (newModel && newModel.dimensions && newModel.dimensions.length > 0) {
    if (!selectedDimension.value || !newModel.dimensions.includes(selectedDimension.value)) {
      selectedDimension.value = newModel.dimensions[0];
    }
  }
});

// 处理文档嵌入
const handleEmbedDocument = async () => {
  if (!canStartEmbedding.value) {
    return;
  }

  let sourceId: string;
  if (sourceType.value === 'loaded') {
    if (!selectedLoadedDocument.value) return;
    sourceId = selectedLoadedDocument.value.file_id;
  } else {
    if (!selectedChunkedDocument.value) return;
    sourceId = selectedChunkedDocument.value.chunk_file_id;
  }

  if (!selectedModel.value || !sourceType.value) return;

  loading.value = true;
  try {
    // 使用模型的 provider 字段（不是 provider_display_name）
    const response = await embedDocument({
      source_type: sourceType.value,
      source_id: sourceId,
      provider: selectedModel.value.provider,
      model_name: selectedModel.value.model_name,
      dimension: selectedDimension.value || undefined,
      max_input_length: maxInputLength.value || undefined,
    });

    if (response.success && response.data) {
      embedResult.value = response.data;
      // 重置分页到第一页
      currentPage.value = 1;
      toast.success("文档嵌入成功");
    } else {
      toast.error(response.message || "文档嵌入失败");
    }
  } catch (error: any) {
    console.error("文档嵌入失败:", error);
    toast.error(error.response?.data?.detail || "文档嵌入失败");
  } finally {
    loading.value = false;
  }
};

// 组件挂载时加载数据
onMounted(() => {
  loadEmbeddingModels();
});
</script>