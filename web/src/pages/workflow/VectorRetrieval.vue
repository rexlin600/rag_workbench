<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="相似度检索"
      subtitle="独立测试向量检索，对比 rerank 前后效果，调试 top_k 与阈值"
    />
    <div class="px-6 py-4">
      <MiniStepper :steps="PIPELINE_STEPS" current="retrieve" />
    </div>
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧：参数配置区 -->
    <div class="w-96 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-5 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">检索配置</h2>

      <!-- 1. 知识库 -->
      <div class="space-y-2">
        <h3 class="text-lg font-bold text-indigo-600 flex items-center gap-2">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
          </svg>
          知识库
        </h3>
        <div class="space-y-2">
          <!-- 部署类型 -->
          <div class="flex gap-2">
            <button
              v-for="type in deploymentTypes"
              :key="type.value"
              @click="setDeploymentType(type.value)"
              :class="[
                'flex-1 px-3 py-1.5 text-sm font-medium rounded-lg border transition-colors',
                deploymentType === type.value
                  ? 'bg-indigo-600 text-white border-indigo-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              ]"
            >
              {{ type.label }}
            </button>
          </div>
          <!-- 向量数据库选择 -->
          <select
            v-model="selectedVectorDb"
            class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleVectorDbChange"
            :disabled="!deploymentType || loadingVectorDbs"
          >
            <option :value="null">{{ deploymentType ? '选择数据库' : '先选择部署类型' }}</option>
            <option v-for="db in filteredVectorDbs" :key="db.id" :value="db">
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>
          <!-- 集合选择 -->
          <select
            v-model="selectedCollection"
            class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleCollectionChange"
            :disabled="!selectedVectorDb || loadingCollections"
          >
            <option :value="null">{{ selectedVectorDb ? '选择集合' : '先选择数据库' }}</option>
            <option v-for="collection in collections" :key="collection.name" :value="collection">
              {{ collection.name }} ({{ collection.dimension }}D)
            </option>
          </select>
          <!-- 集合信息 -->
          <div v-if="selectedCollection" class="flex gap-2 text-sm">
            <span class="px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded-lg font-medium">{{ selectedCollection.dimension }}D</span>
            <span class="px-2 py-0.5 bg-green-50 text-green-700 rounded-lg font-medium uppercase">{{ selectedCollection.metric_type || '-' }}</span>
            <span v-if="selectedCollection.embedding_models_used" class="px-2 py-0.5 bg-blue-50 text-blue-700 rounded-lg font-medium">
              {{ getStoredModelName() }}
            </span>
          </div>
        </div>
      </div>

      <!-- 2. 检索参数 -->
      <div class="space-y-2 mt-4">
        <div class="flex justify-between items-center">
          <h3 class="text-lg font-bold text-emerald-600 flex items-center gap-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            检索参数
          </h3>
          <div class="flex gap-2">
            <!-- 配置管理按钮 -->
            <button
              v-if="qaDefaults"
              @click="resetToQaDefaults"
              :disabled="loadingDefaults"
              class="text-xs text-indigo-600 hover:text-indigo-700 flex items-center gap-1 px-2 py-1 rounded hover:bg-indigo-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              title="重置为知识问答配置默认值"
            >
              <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
              重置配置
            </button>
            <!-- 配置来源提示 -->
            <span v-if="qaDefaults" class="text-xs text-gray-500 flex items-center gap-1">
              <svg class="w-3 h-3 text-green-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              从知识问答配置加载
            </span>
          </div>
        </div>
        <div class="space-y-2">
          <!-- 嵌入模型 - 仅在文本查询模式显示 -->
          <div v-if="queryMode === 'text'">
            <label class="text-sm font-semibold text-blue-600 block mb-1.5">
              嵌入模型
            </label>
            <select
              v-model="selectedEmbeddingModel"
              class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection || loadingEmbeddingModels"
              @change="handleEmbeddingModelChange"
            >
              <option :value="null">选择模型</option>
              <option v-for="model in filteredEmbeddingModels" :key="model.id" :value="model">
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
          </div>

          <!-- 维度信息 - 自动匹配集合维度 -->
          <div v-if="queryMode === 'text' && selectedEmbeddingModel">
            <label class="text-sm font-semibold text-blue-600 block mb-1.5">
              向量维度
            </label>
            <div class="flex items-center gap-2">
              <!-- 当前锁定维度 -->
              <span class="px-3 py-1.5 bg-green-100 text-green-700 rounded-lg text-sm font-medium border border-green-200">
                {{ selectedCollection?.dimension }}D
              </span>
              <!-- 模型支持的维度提示 -->
              <span v-if="selectedEmbeddingModel.dimensions.length > 1" class="text-xs text-gray-500">
                模型支持: {{ selectedEmbeddingModel.dimensions.join(', ') }}D
              </span>
            </div>
          </div>

          <!-- 向量检索候选数 Top-N -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                向量检索候选数 Top-N
                <span
                  class="tooltip-icon"
                  data-tooltip="向量检索时返回的候选文档数量，建议 100。N 应大于等于 K"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ vectorTopN }}</span>
            </div>
            <input
              type="range"
              v-model.number="vectorTopN"
              min="1"
              max="200"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
              @input="handleTopNInput"
            >
          </div>

          <!-- Top-K -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                最终返回数量 Top-K
                <span
                  class="tooltip-icon"
                  data-tooltip="最终返回的文档数量，应小于等于 Top-N"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ vectorTopK }}</span>
            </div>
            <input
              type="range"
              v-model.number="vectorTopK"
              min="1"
              max="200"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
              @input="handleTopKInput"
            >
          </div>

          <!-- 阈值 -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                相似度阈值
                <span
                  class="tooltip-icon"
                  data-tooltip="过滤掉相似度低于该阈值的结果。0 表示不过滤，1 表示完全匹配。建议根据实际数据分布调整"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ vectorThreshold.toFixed(2) }}</span>
            </div>
            <input
              type="range"
              v-model.number="vectorThreshold"
              min="0.2"
              max="1"
              step="0.01"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
              @input="updateRangeProgress"
            >
          </div>
        </div>
      </div>

      <!-- 3. Rerank -->
      <div class="space-y-2 mt-4">
        <div class="flex items-center justify-between">
          <h3 class="text-lg font-bold text-green-500 flex items-center gap-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h13M3 8h9m-9 4h6m4 0l4-4m0 0l4 4m-4-4v12" />
            </svg>
            Rerank
            <span
              class="tooltip-icon"
              data-tooltip="对召回结果进行精细化重排序，显著提升相关性，但会增加响应延迟"
            >
              <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
              </svg>
            </span>
          </h3>
          <label
            class="inline-flex items-center cursor-pointer"
            :class="!selectedCollection && 'opacity-50 cursor-not-allowed'"
            title="点击启用/禁用 Rerank"
          >
            <div class="relative">
              <input
                type="checkbox"
                v-model="enableRerank"
                class="sr-only peer"
                :disabled="!selectedCollection"
              >
              <!-- 轨道背景 -->
              <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 peer-focus:ring-offset-1 rounded-full transition-colors duration-200 peer-checked:bg-green-500"></div>
              <!-- 滑块 -->
              <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all duration-200 peer-checked:translate-x-5 peer-checked:border-white shadow-sm"></div>
            </div>
          </label>
        </div>

        <div v-if="enableRerank" class="space-y-2">
          <!-- Rerank 模型 -->
          <div>
            <label class="text-sm font-semibold text-green-500 block mb-1.5">
              Rerank 模型
            </label>
            <select
              v-model="selectedRerankModel"
              class="w-full px-2.5 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="loadingRerankModels"
            >
              <option :value="null">选择模型</option>
              <option v-for="model in rerankModels" :key="model.id" :value="model">
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
            <!-- 模型信息标签 -->
            <div v-if="selectedRerankModel" class="flex flex-wrap items-center gap-2 mt-2">
              <!-- 模型名称标签 -->
              <span
                :class="getModelNameColorClass(selectedRerankModel.model_name)"
                class="px-2 py-0.5 text-xs font-medium rounded-lg"
                :title="`模型技术名称: ${selectedRerankModel.model_name}`"
              >
                {{ selectedRerankModel.model_name }}
              </span>
              <!-- 是否本地模型标签 -->
              <span
                :class="selectedRerankModel.is_local ? 'bg-blue-100 text-blue-700' : 'bg-purple-100 text-purple-700'"
                class="px-2 py-0.5 text-xs font-medium rounded-lg"
              >
                {{ selectedRerankModel.is_local ? '本地' : '云端' }}
              </span>
              <!-- 模型描述 -->
              <span v-if="selectedRerankModel.description" class="text-xs text-gray-600 line-clamp-1" :title="selectedRerankModel.description">
                {{ selectedRerankModel.description }}
              </span>
            </div>
          </div>

          <!-- Top-N -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-green-500 flex items-center gap-1">
                Rerank返回数量 Top-N
                <span
                  class="tooltip-icon"
                  data-tooltip="Rerank 后返回的最终结果数。必须小于等于向量检索的 Top-K"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-green-500">{{ rerankTopN }}</span>
            </div>
            <input
              type="range"
              v-model.number="rerankTopN"
              min="1"
              max="200"
              class="w-full h-2 rounded-lg appearance-none cursor-pointer range-green"
              style="accent-color: #10b981;"
              @input="handleRerankTopNInput"
            >
          </div>

          <!-- 阈值 -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-green-500 flex items-center gap-1">
                Rerank阈值
                <span
                  class="tooltip-icon"
                  data-tooltip="Rerank 分数的最低分数线，过滤掉低于该分数的结果。设为 0 表示不过滤"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-green-500">{{ rerankThreshold.toFixed(2) }}</span>
            </div>
            <input
              type="range"
              v-model.number="rerankThreshold"
              min="0.2"
              max="1"
              step="0.01"
              class="w-full h-2 rounded-lg appearance-none cursor-pointer range-green"
              style="accent-color: #10b981;"
              @input="updateRangeProgress"
            >
          </div>
        </div>
      </div>

      <!-- 4. 过滤条件 -->
      <div class="space-y-2 mt-4">
        <div class="flex items-center justify-between">
          <h3 class="text-lg font-bold text-purple-500 flex items-center gap-2">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z" />
            </svg>
            过滤条件
            <span
              class="tooltip-icon"
              data-tooltip="指定向量数据库特有的一些其他参数"
            >
              <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
              </svg>
            </span>
          </h3>
          <button
            v-if="selectedVectorDb && selectedCollection"
            @click="showFilterDialog = true"
            class="text-sm text-indigo-600 hover:text-indigo-700"
          >
            {{ hasCustomFilters ? '编辑' : '添加' }}
          </button>
        </div>

        <!-- 过滤条件预览 -->
        <div v-if="selectedVectorDb" class="space-y-2">
          <div v-if="hasCustomFilters" class="p-2.5 bg-gray-50 rounded-lg">
            <div v-for="(value, key) in filterSummary" :key="key" class="flex justify-between items-center text-sm py-1">
              <span class="text-gray-600">{{ key }}:</span>
              <span class="font-medium text-gray-900 truncate ml-2" :title="String(value)">{{ value }}</span>
            </div>
          </div>
          <div v-else class="p-3 bg-gray-50 rounded-lg text-center text-sm text-gray-400">
            过滤条件内容
          </div>
        </div>

        <div v-else class="p-3 bg-gray-50 rounded-lg text-center text-sm text-gray-400">
          请先选择知识库
        </div>
      </div>
    </div>

    <!-- 右侧：检索区域 -->
    <div class="flex-1 flex flex-col gap-4">
      <!-- 顶部输入区 -->
      <div class="bg-white border border-gray-200 rounded-lg p-4 shadow-sm">
        <div class="flex items-center gap-3">
          <!-- 查询方式切换 -->
          <div class="flex bg-gray-100 rounded-lg p-1">
            <button
              v-for="mode in queryModes"
              :key="mode.value"
              @click="setQueryMode(mode.value)"
              :class="[
                'px-4 py-2 text-sm font-medium rounded-lg transition-colors',
                queryMode === mode.value
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900 hover:bg-gray-200'
              ]"
              :disabled="!selectedCollection"
            >
              {{ mode.label }}
            </button>
          </div>

          <!-- 输入框 -->
          <div class="flex-1 relative">
            <!-- 文本输入 -->
            <textarea
              v-if="queryMode === 'text'"
              v-model="queryTextInput"
              rows="2"
              :maxlength="MAX_INPUT_LENGTH"
              placeholder="输入查询文本..."
              class="w-full px-4 py-2.5 pr-14 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-y overflow-hidden min-h-[44px] max-h-[200px] disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection"
              @input="autoResizeTextarea"
              @keydown.enter.prevent="handleEnterKey"
            ></textarea>

            <!-- 向量输入 -->
            <textarea
              v-else-if="queryMode === 'vector'"
              v-model="queryVectorInput"
              rows="2"
              :maxlength="MAX_INPUT_LENGTH"
              placeholder='输入向量数组，如: [0.1, 0.2, 0.3, ...]'
              class="w-full px-4 py-2.5 pr-14 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-y overflow-hidden min-h-[44px] max-h-[200px] font-mono disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection"
              @input="autoResizeTextarea"
              @keydown.enter.prevent="handleEnterKey"
            ></textarea>

            <!-- ID 输入 -->
            <input
              v-else
              v-model="entityIdInput"
              type="text"
              :maxlength="MAX_INPUT_LENGTH"
              placeholder="输入实体 ID..."
              class="w-full px-4 py-2.5 pr-14 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent font-mono disabled:bg-gray-100 disabled:text-gray-400"
              :disabled="!selectedCollection"
              @keydown.enter.prevent="handleSearch"
            >

            <!-- 搜索按钮 -->
            <button
              @click="handleSearch"
              :disabled="!canSearch || loading"
              class="absolute right-3 top-1/2 -translate-y-1/2 p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors shadow-sm"
            >
              <svg v-if="!loading" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              <svg v-else class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
            </button>
          </div>
        </div>

        <!-- 提示信息 -->
        <div v-if="queryMode === 'text' && selectedEmbeddingModel" class="mt-3 flex items-center gap-3 text-sm flex-wrap">
          <!-- 模型信息 -->
          <span class="px-2.5 py-0.5 bg-indigo-50 text-indigo-700 rounded-lg text-sm font-semibold">
            {{ selectedEmbeddingModel.model_display_name }}
          </span>

          <!-- 模型匹配状态 -->
          <span v-if="hasStoredModelInfo()" class="px-2 py-0.5 rounded text-sm font-medium" :class="isMatchingStoredModel(selectedEmbeddingModel) ? 'bg-green-100 text-green-700' : 'bg-orange-100 text-orange-700'">
            {{ isMatchingStoredModel(selectedEmbeddingModel) ? '✓ 匹配' : '✗ 不匹配' }}
          </span>

          <!-- 维度信息 (已锁定) -->
          <span class="px-2 py-0.5 bg-green-50 text-green-700 rounded text-sm font-medium border border-green-200">
            {{ selectedDimension || selectedCollection?.dimension }}D
          </span>
        </div>
      </div>

      <!-- 底部渲染区：检索结果 -->
      <div class="flex-1 bg-white border border-gray-200 rounded-lg p-4 overflow-y-auto">
        <!-- 空状态 -->
        <div v-if="!searchResults" class="h-full flex flex-col items-center justify-center text-gray-400">
          <svg class="w-16 h-16 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <p class="text-sm">输入查询内容后点击搜索</p>
        </div>

        <!-- 结果展示 -->
        <div v-else class="space-y-4">
          <!-- 统计信息 -->
          <div class="flex items-center justify-between pb-3 border-b border-gray-200">
            <div>
              <h3 class="text-base font-semibold text-gray-900">检索结果</h3>
              <p class="text-sm text-gray-500 mt-1">
                找到 <span class="font-semibold text-indigo-600">{{ getTotalResults() }}</span> 条结果
                <span v-if="isRerankResult" class="ml-2 text-green-500">| 从召回 <span class="font-semibold">{{ getRecallCountDisplay() }}</span> 条中重排序</span>
              </p>
              <p class="text-xs text-gray-400 mt-1 flex items-center gap-3 flex-wrap">
                <span>{{ getMetricType() }}</span>
                <span class="px-2 py-0.5 bg-blue-100 rounded text-blue-700">相似度: 越大越好 [0-1]</span>
                <!-- 向量相似度阈值 -->
                <span v-if="vectorThreshold > 0" class="px-2 py-0.5 bg-cyan-100 rounded text-cyan-700 font-medium">相似度阈值: {{ vectorThreshold.toFixed(2) }}</span>
                <template v-if="isRerankResult">
                  <span>模型: {{ getDisplayData('model_used') || '-' }}</span>
                  <span class="px-2 py-0.5 bg-green-100 rounded text-green-700 font-medium">Rerank相似度: 越大越好 [0-1]</span>
                  <!-- Rerank 阈值 -->
                  <span v-if="rerankThreshold > 0" class="px-2 py-0.5 bg-green-100 rounded text-green-700 font-medium">Rerank阈值: {{ rerankThreshold.toFixed(2) }}</span>
                  <span>耗时: {{ (getDisplayData('execution_time') || 0).toFixed(0) }}ms</span>
                </template>
              </p>
            </div>
            <div class="text-right">
              <p class="text-sm text-gray-500">Top-K</p>
              <p class="text-xl font-bold" :class="isRerankResult ? 'text-green-600' : 'text-indigo-600'">{{ isRerankResult ? rerankTopN : vectorTopK }}</p>
            </div>
          </div>

          <!-- 结果列表 -->
          <div v-if="getResults().length > 0" class="space-y-3">
            <div
              v-for="result in getResults()"
              :key="result.id"
              class="group bg-gray-50 hover:bg-white border border-gray-200 hover:border-indigo-300 rounded-lg p-4 transition-all"
            >
              <div class="flex items-start gap-3">
                <!-- 排名 -->
                <div class="flex-shrink-0 relative">
                  <div
                    :class="[
                      'w-10 h-10 rounded-full flex items-center justify-center text-base font-bold',
                      getDisplayRank(result) === 1 ? 'bg-yellow-100 text-yellow-700' :
                      getDisplayRank(result) === 2 ? 'bg-gray-100 text-gray-600' :
                      getDisplayRank(result) === 3 ? 'bg-orange-100 text-cyan-600' :
                      'bg-indigo-50 text-indigo-600'
                    ]"
                  >
                    {{ getDisplayRank(result) }}
                  </div>
                  <!-- Rerank 排名变化指示器 -->
                  <div v-if="isRerankResult && 'original_rank' in result" class="absolute -bottom-1 -right-1">
                    <span
                      v-if="(result as any).original_rank !== (result as any).rerank_rank"
                      :class="[
                        'flex items-center justify-center w-5 h-5 rounded-full text-xs font-bold',
                        (result as any).original_rank > (result as any).rerank_rank
                          ? 'bg-green-500 text-white'
                          : 'bg-red-400 text-white'
                      ]"
                      :title="`原排名: ${(result as any).original_rank}`"
                    >
                      {{ (result as any).original_rank > (result as any).rerank_rank ? '↑' : '↓' }}
                    </span>
                  </div>
                </div>

                <!-- 内容 -->
                <div class="flex-1 min-w-0">
                  <div class="flex items-center justify-between mb-2">
                    <div class="flex items-center gap-2">
                      <span class="text-sm font-mono text-gray-500">#{{ result.id }}</span>
                    </div>
                    <div class="flex items-center gap-1.5">
                      <!-- 普通向量检索：卡片式显示 -->
                      <template v-if="!isRerankResult || !('rerank_score' in result)">
                        <div class="flex items-center gap-1 px-1.5 py-0.5 bg-blue-50 border border-blue-200 rounded">
                          <span class="text-xs text-blue-600 font-medium">相似度</span>
                          <span class="text-xs font-semibold text-blue-700">
                            {{ formatFloat(result.score) }}
                          </span>
                        </div>
                      </template>

                      <!-- Rerank 结果：卡片式分离显示，相似度在前，Rerank 在后 -->
                      <template v-else>
                        <div class="flex items-center gap-1">
                          <!-- 相似度分数卡片（蓝色） -->
                          <div class="flex items-center gap-1 px-1 py-0.5 bg-blue-50 border border-blue-200 rounded">
                            <span class="text-xs text-blue-600 font-medium">向量</span>
                            <span class="text-xs font-semibold text-blue-700">
                              {{ formatFloat((result as any).original_score) }}
                            </span>
                          </div>

                          <!-- Rerank 分数卡片（绿色） -->
                          <div class="flex items-center gap-1 px-1 py-0.5 bg-green-50 border border-green-200 rounded">
                            <span class="text-xs text-green-600 font-medium">Rerank</span>
                            <span class="text-xs font-semibold text-green-700">
                              {{ formatFloat((result as any).rerank_score) }}
                            </span>
                          </div>
                        </div>
                      </template>

                      <button
                        @click="copyResultData(result)"
                        class="p-1 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-all"
                        title="复制数据"
                      >
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                        </svg>
                      </button>
                    </div>
                  </div>

                  <p class="text-sm text-gray-800 leading-relaxed">
                    {{ result.content }}
                  </p>

                  <!-- 元数据 -->
                  <div v-if="Object.keys({...result.metadata, ...result.custom_fields}).length > 0" class="mt-2 flex flex-wrap gap-1.5">
                    <span
                      v-for="(value, key) in ({...result.metadata, ...result.custom_fields})"
                      :key="key"
                      class="inline-flex items-center px-2 py-0.5 rounded text-sm bg-gray-200 text-gray-700"
                    >
                      <span class="font-medium">{{ key }}:</span>
                      <span class="ml-1 truncate max-w-[150px]">{{ formatFieldValue(value) }}</span>
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 空结果 -->
          <div v-else class="text-center py-12 bg-gray-50 rounded-lg border border-dashed border-gray-300">
            <p class="text-sm text-gray-500">未找到相似结果</p>
            <p class="text-sm text-gray-400 mt-1">尝试调整检索参数或阈值</p>
          </div>
        </div>
      </div>
    </div>

    <!-- 过滤条件弹窗 -->
    <Dialog
      v-model:visible="showFilterDialog"
      title="配置过滤条件"
      width="max-w-2xl"
      :close-on-click-outside="false"
    >
      <div v-if="selectedVectorDb">
        <div class="mb-4 bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-800">
          <p class="font-semibold">数据库类型：{{ selectedVectorDb.vector_db_name }}</p>
          <p class="mt-1">配置过滤条件来筛选检索结果</p>
        </div>

        <ParameterForm
          :parameters="currentFilterParameterDefinitions"
          :model-value="filterParamsDict as ParameterValue"
          @update:model-value="handleFilterParamsUpdate"
        />
      </div>

      <template #footer>
        <button
          class="text-sm text-gray-600 hover:text-gray-800 hover:underline mr-auto"
          @click="clearFilters"
        >
          清空过滤
        </button>
        <button
          class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
          @click="showFilterDialog = false"
        >
          取消
        </button>
        <button
          class="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700"
          @click="applyFilters"
        >
          确定
        </button>
      </template>
    </Dialog>
  </div>
  </div>
</template>

<script setup lang="ts">
import Dialog from '@/components/ui/Dialog.vue'
import ParameterForm from '@/components/ui/ParameterForm.vue'
import { useToast } from '@/composables/useToast'
import PageHead from '@/components/ui/PageHead.vue'
import MiniStepper from '@/components/ui/MiniStepper.vue'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { getRerankModels, type RerankModel } from '@/services/rerankModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { similaritySearch, type VectorSearchRequest } from '@/services/vectorRetrievalApi'
import { similaritySearchWithRerank } from '@/services/vectorDataApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/qaConfigApi'
import { getModelNameColorClass } from '@/utils/colorUtils'
import type { ParameterDefinition, ParameterValue } from '@/types/parameter'
import { computed, nextTick, onMounted, ref, watch } from 'vue'

const toast = useToast()

const PIPELINE_STEPS = [
  { id: 'load', title: '文档加载', path: '/function/document-load' },
  { id: 'chunk', title: '文档切块', path: '/function/document-chunk' },
  { id: 'embed', title: '文档嵌入', path: '/function/document-embed' },
  { id: 'store', title: '向量存储', path: '/function/vector-store' },
  { id: 'retrieve', title: '相似度检索', path: '/function/vector-retrieval' },
]

// 部署类型
const deploymentTypes = [
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' }
]

// 查询方式
const queryModes = [
  { value: 'text' as const, label: '文本' },
  { value: 'vector' as const, label: '向量' },
  { value: 'id' as const, label: 'ID' }
]

type Collection = CollectionInfo

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// Collection 相关
const collections = ref<Collection[]>([])
const selectedCollection = ref<Collection | null>(null)
const loadingCollections = ref(false)

// 查询方式
const queryMode = ref<'text' | 'vector' | 'id'>('text')
const queryTextInput = ref('')
const queryVectorInput = ref('')
const entityIdInput = ref('')
const MAX_INPUT_LENGTH = 200 // 最大输入字符数

// 自动调整 textarea 高度
const autoResizeTextarea = (event: Event) => {
  const target = event.target as HTMLTextAreaElement
  target.style.height = 'auto'
  target.style.height = target.scrollHeight + 'px'
}

// 嵌入模型
const embeddingModels = ref<EmbeddingModel[]>([])
const selectedEmbeddingModel = ref<EmbeddingModel | null>(null)
const selectedDimension = ref<number | null>(null) // 选择的维度
const loadingEmbeddingModels = ref(false)

// 知识问答配置
const qaDefaults = ref<QAConfigDefaults | null>(null)
const loadingDefaults = ref(false)

// 向量检索参数
const vectorTopN = ref(100)  // 向量检索候选数，默认从QA配置加载
const vectorTopK = ref(10)   // 最终返回数量，默认从QA配置加载
const vectorThreshold = ref(0.7) // 相似度阈值，默认从QA配置加载
const useQaConfigDefaults = ref(true) // 是否使用QA配置的默认值

// Rerank 参数
const enableRerank = ref(false)
const rerankModels = ref<RerankModel[]>([])
const selectedRerankModel = ref<RerankModel | null>(null)
const loadingRerankModels = ref(false)
const rerankTopN = ref(5)  // Rerank后返回的数量，默认从QA配置加载
const rerankThreshold = ref(0.5) // Rerank阈值，默认从QA配置加载

// 过滤条件
const showFilterDialog = ref(false)
const filterParamsDict = ref<Record<string, unknown>>({})

// 检索结果
const searchResults = ref<any>(null)
const loading = ref(false)
const isRerankResult = ref(false) // 标识当前结果是否来自 Rerank

// ========== 过滤条件参数定义 ==========
// Milvus 过滤参数
const milvusFilterParameterDefinitions: ParameterDefinition[] = [
  {
    name: 'filter_expression',
    type: 'string',
    label: '过滤表达式',
    widget: 'input',
    default: '',
    description: '标量字段过滤条件，例如：color like "red%" and year > 2020',
    placeholder: 'color like "red%" and year > 2020'
  },
  {
    name: 'partition_names',
    type: 'array',
    label: '分区列表',
    widget: 'textarea',
    default: [],
    description: '指定要搜索的分区，用逗号分隔',
    placeholder: 'partition1, partition2'
  },
  {
    name: 'consistency_level',
    type: 'string',
    label: '一致性级别',
    widget: 'select',
    default: '',
    options: [
      { label: '不指定（使用默认）', value: '' },
      { label: 'Strong（强一致性）', value: 'Strong' },
      { label: 'Bounded（有界一致性）', value: 'Bounded' },
      { label: 'Session（会话一致性）', value: 'Session' },
      { label: 'Eventually（最终一致性）', value: 'Eventually' }
    ],
    description: '数据一致性级别，影响查询结果的实时性和性能'
  }
]

// DashVector 过滤参数
const dashvectorFilterParameterDefinitions: ParameterDefinition[] = [
  {
    name: 'filter_expression',
    type: 'string',
    label: '过滤条件',
    widget: 'input',
    default: '',
    description: '标量字段过滤条件，SQL WHERE 风格',
    placeholder: 'age > 18 and city == "Beijing"'
  },
  {
    name: 'partition',
    type: 'string',
    label: '分区名称',
    widget: 'input',
    default: '',
    description: '指定要搜索的分区'
  }
]

// 当前过滤条件参数定义
const currentFilterParameterDefinitions = computed<ParameterDefinition[]>(() => {
  if (!selectedVectorDb.value) return []

  if (selectedVectorDb.value.vector_db_name === 'Milvus') {
    return milvusFilterParameterDefinitions
  } else if (selectedVectorDb.value.vector_db_name === 'DashVector') {
    return dashvectorFilterParameterDefinitions
  }
  return []
})

// 过滤条件摘要（用于显示）
const filterSummary = computed(() => {
  const summary: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(filterParamsDict.value)) {
    if (value !== undefined && value !== null && value !== '' &&
        !(Array.isArray(value) && value.length === 0)) {
      // 找到对应的 label
      const param = currentFilterParameterDefinitions.value.find(p => p.name === key)
      const label = param?.label || key
      if (Array.isArray(value)) {
        summary[label] = value.join(', ')
      } else {
        summary[label] = value
      }
    }
  }
  return summary
})

const hasCustomFilters = computed(() => {
  return Object.keys(filterSummary.value).length > 0
})

// 计算属性
const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => {
    if (deploymentType.value === 'local') return db.is_local === true
    return db.is_local === false
  })
})

const filteredEmbeddingModels = computed(() => {
  if (!selectedCollection.value) return []
  const collectionDimension = selectedCollection.value.dimension
  return embeddingModels.value.filter(model =>
    model.dimensions.includes(collectionDimension)
  )
})

const parsedQueryVector = computed(() => {
  if (!queryVectorInput.value.trim()) return null
  try {
    const parsed = JSON.parse(queryVectorInput.value.trim())
    if (Array.isArray(parsed) && parsed.every((v: unknown) => typeof v === 'number')) {
      return parsed
    }
    return null
  } catch {
    return null
  }
})

const embeddingDimensionMismatch = computed(() => {
  if (queryMode.value !== 'text') return false
  if (!selectedCollection.value || !selectedEmbeddingModel.value) return false
  const collectionDimension = selectedCollection.value.dimension
  return !selectedEmbeddingModel.value.dimensions.includes(collectionDimension)
})

const canSearch = computed(() => {
  if (!selectedVectorDb.value || !selectedCollection.value) return false
  if (queryMode.value === 'text') {
    return (
      queryTextInput.value.trim() !== '' &&
      selectedEmbeddingModel.value !== null &&
      !embeddingDimensionMismatch.value
    )
  } else if (queryMode.value === 'vector') {
    return parsedQueryVector.value !== null
  } else {
    return entityIdInput.value.trim() !== ''
  }
})

// 方法
const setDeploymentType = (type: 'local' | 'cloud') => {
  if (deploymentType.value === type) {
    deploymentType.value = null
  } else {
    deploymentType.value = type
  }
  handleDeploymentTypeChange()
}

const setQueryMode = (mode: 'text' | 'vector' | 'id') => {
  queryMode.value = mode
  if (mode === 'text') {
    queryVectorInput.value = ''
    entityIdInput.value = ''
  } else if (mode === 'vector') {
    queryTextInput.value = ''
    entityIdInput.value = ''
  } else {
    queryTextInput.value = ''
    queryVectorInput.value = ''
  }
  searchResults.value = null
  isRerankResult.value = false
}

const handleEnterKey = (event: KeyboardEvent) => {
  if (!event.shiftKey) {
    handleSearch()
  }
}

const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  searchResults.value = null
  isRerankResult.value = false
  queryTextInput.value = ''
  queryVectorInput.value = ''
  entityIdInput.value = ''
  filterParamsDict.value = {}
}

const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  collections.value = []
  searchResults.value = null
  isRerankResult.value = false
  queryTextInput.value = ''
  queryVectorInput.value = ''
  entityIdInput.value = ''
  filterParamsDict.value = {}
  loadCollections()
}

const handleCollectionChange = () => {
  searchResults.value = null
  isRerankResult.value = false
  // 自动设置为新集合的维度
  if (selectedCollection.value) {
    selectedDimension.value = selectedCollection.value.dimension
    // 如果当前选择的嵌入模型不支持新集合的维度，清空嵌入模型选择
    if (selectedEmbeddingModel.value && !selectedEmbeddingModel.value.dimensions.includes(selectedCollection.value.dimension)) {
      selectedEmbeddingModel.value = null
    }
  }
}

const handleEmbeddingModelChange = () => {
  searchResults.value = null
  isRerankResult.value = false
  // 自动锁定为集合的维度
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    selectedDimension.value = selectedCollection.value.dimension
  }
}

const handleFilterParamsUpdate = (value: Record<string, unknown>) => {
  filterParamsDict.value = value
}

const applyFilters = () => {
  showFilterDialog.value = false
  searchResults.value = null
  isRerankResult.value = false
}

const clearFilters = () => {
  filterParamsDict.value = {}
  showFilterDialog.value = false
  searchResults.value = null
  isRerankResult.value = false
}

const buildRequestParams = (): VectorSearchRequest | null => {
  if (!selectedVectorDb.value) return null

  const params: VectorSearchRequest = {
    top_k: enableRerank.value ? rerankTopN.value : vectorTopN.value
  }

  if (selectedVectorDb.value.vector_db_name === 'Milvus') {
    // 相似度阈值（应用层过滤）
    if (vectorThreshold.value > 0) {
      params.threshold = vectorThreshold.value
      params.threshold_type = 'similarity'
    }

    // 过滤条件
    if (filterParamsDict.value.filter_expression && typeof filterParamsDict.value.filter_expression === 'string') {
      params.filter_expression = filterParamsDict.value.filter_expression
    }
    if (filterParamsDict.value.partition_names) {
      const partitions = filterParamsDict.value.partition_names
      if (typeof partitions === 'string') {
        const names = partitions.split(',').map(f => f.trim()).filter(f => f)
        if (names.length > 0) params.partition_names = names
      } else if (Array.isArray(partitions) && partitions.length > 0) {
        params.partition_names = partitions as string[]
      }
    }
    if (filterParamsDict.value.consistency_level && typeof filterParamsDict.value.consistency_level === 'string') {
      params.consistency_level = filterParamsDict.value.consistency_level
    }

    params.search_params = {
      metric_type: selectedCollection.value?.metric_type || 'COSINE',
      params: {}
    }

    // Rerank 参数
    if (enableRerank.value) {
      (params as unknown as Record<string, unknown>).rerank_enabled = true
      ;(params as unknown as Record<string, unknown>).rerank_top_n = rerankTopN.value
      ;(params as unknown as Record<string, unknown>).rerank_threshold = rerankThreshold.value
      if (selectedRerankModel.value) {
        ;(params as unknown as Record<string, unknown>).rerank_model = selectedRerankModel.value.model_name
      }
    }
  } else if (selectedVectorDb.value.vector_db_name === 'DashVector') {
    // DashVector 参数
    ;(params as unknown as Record<string, unknown>).include_vector = false

    // Rerank 参数
    if (enableRerank.value) {
      ;(params as unknown as Record<string, unknown>).rerank_enabled = true
      ;(params as unknown as Record<string, unknown>).rerank_top_n = rerankTopN.value
      ;(params as unknown as Record<string, unknown>).rerank_threshold = rerankThreshold.value
      if (selectedRerankModel.value) {
        ;(params as unknown as Record<string, unknown>).rerank_model = selectedRerankModel.value.model_name
      }
    }

    // 相似度阈值（应用层过滤）
    if (vectorThreshold.value > 0) {
      params.threshold = vectorThreshold.value
      params.threshold_type = 'similarity'
    }

    // 过滤条件
    if (filterParamsDict.value.filter_expression && typeof filterParamsDict.value.filter_expression === 'string') {
      params.filter_expression = filterParamsDict.value.filter_expression
    }
    if (filterParamsDict.value.partition) {
      ;(params as unknown as Record<string, unknown>).partition = filterParamsDict.value.partition
    }
  }

  return params
}

const handleSearch = async () => {
  if (!canSearch.value || !selectedVectorDb.value || !selectedCollection.value) {
    toast.error('请完成所有必填项')
    return
  }

  // Rerank 模式需要文本查询
  if (enableRerank.value && queryMode.value !== 'text') {
    toast.error('Rerank 模式仅支持文本查询')
    return
  }

  // Rerank 模式需要选择 Rerank 模型
  if (enableRerank.value && !selectedRerankModel.value) {
    toast.error('Rerank 模式下请选择 Rerank 模型')
    return
  }

  loading.value = true
  try {
    // Rerank 模式
    if (enableRerank.value && queryMode.value === 'text') {
      // 保存当前的vectorTopN值，避免异步操作中值被改变
      const originalVectorTopN = vectorTopN.value

      const response = await similaritySearchWithRerank({
        provider: selectedVectorDb.value.provider,
        vector_db_name: selectedVectorDb.value.vector_db_name,
        collection_name: selectedCollection.value.name,
        query_text: queryTextInput.value.trim(),
        embedding_provider: selectedEmbeddingModel.value!.provider,
        embedding_model: selectedEmbeddingModel.value!.model_name,
        dimension: selectedDimension.value || selectedCollection.value.dimension,
        rerank_provider: selectedRerankModel.value!.provider,
        rerank_model: selectedRerankModel.value!.model_name,
        recall_top_k: originalVectorTopN, // 向量检索候选数量 N
        rerank_top_n: rerankTopN.value, // Rerank 后返回数量 N
        rerank_threshold: rerankThreshold.value > 0 ? rerankThreshold.value : undefined, // Rerank 阈值
        // 向量检索参数
        filter_expression: filterParamsDict.value.filter_expression as string | undefined,
        metric_type: selectedCollection.value?.metric_type || undefined,
        search_params: filterParamsDict.value.search_params as Record<string, unknown> | undefined,
        output_fields: filterParamsDict.value.output_fields as string[] | undefined,
        partition_names: filterParamsDict.value.partition_names as string[] | undefined,
        consistency_level: filterParamsDict.value.consistency_level as string | undefined,
        timeout: filterParamsDict.value.timeout as number | undefined,
        // 应用层阈值过滤参数
        threshold: vectorThreshold.value > 0 ? vectorThreshold.value : undefined,
        threshold_type: 'similarity'
      })

      if (response.success && response.data) {
        searchResults.value = response.data
        isRerankResult.value = true
        const recallCount = typeof response.data.recall_count === 'number' ? response.data.recall_count : '-'
        toast.success(`Rerank 检索成功！从 ${originalVectorTopN} 个候选中召回 ${recallCount} 条，最终返回 ${response.data.total} 条结果`)
      } else {
        toast.error(response.message || 'Rerank 检索失败')
      }
    } else {
      // 普通向量检索模式
      const requestParams = buildRequestParams()
      if (!requestParams) {
        toast.error('无效的数据库类型')
        return
      }

      if (queryMode.value === 'text') {
        requestParams.query_text = queryTextInput.value.trim()
        requestParams.embedding_provider = selectedEmbeddingModel.value!.provider
        requestParams.embedding_model = selectedEmbeddingModel.value!.model_name
        requestParams.dimension = selectedDimension.value || selectedCollection.value.dimension
      } else if (queryMode.value === 'vector') {
        requestParams.query_vector = parsedQueryVector.value!
      } else {
        requestParams.entity_id = entityIdInput.value.trim()
      }

      const response = await similaritySearch(
        selectedVectorDb.value.provider,
        selectedVectorDb.value.vector_db_name,
        selectedCollection.value.name,
        requestParams
      )

      if (response.success && response.data) {
        searchResults.value = response.data
        isRerankResult.value = false
        toast.success(`检索成功！找到 ${response.data.total} 条相似结果`)
      } else {
        toast.error(response.message || '检索失败')
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '相似度检索失败')
  } finally {
    loading.value = false
  }
}

const getDisplayRank = (result: any): number => {
  // 检查result的类型，决定使用哪个rank字段
  if ('rerank_rank' in result && isRerankResult.value) {
    return result.rerank_rank
  }
  return result.rank || 0
}

// const getDisplayScore = (result: any): number => {
//   // 检查result的类型，决定使用哪个score字段
//   if ('rerank_score' in result && isRerankResult.value) {
//     return result.rerank_score
//   }
//   return result.score || 0
// }

// 安全获取recall_count的显示值
const getRecallCountDisplay = (): string => {
  if (!searchResults.value || !isRerankResult.value) return '-'
  const recallCount = searchResults.value.recall_count
  return typeof recallCount === 'number' ? recallCount.toString() : '-'
}

// 安全获取Rerank结果的字段值
const getDisplayData = (field: string): any => {
  if (!searchResults.value || !isRerankResult.value) return null
  return searchResults.value[field] || null
}

// 安全获取结果的total
const getTotalResults = () => {
  if (!searchResults.value) return 0
  return searchResults.value.total || 0
}

// 安全获取结果的metric_type
const getMetricType = () => {
  if (!searchResults.value) return selectedCollection.value?.metric_type || 'COSINE'
  return searchResults.value.metric_type || selectedCollection.value?.metric_type || 'COSINE'
}

// 安全获取results数组
const getResults = () => {
  if (!searchResults.value) return []
  return searchResults.value.results || []
}

// /**
//  * 获取分数说明信息
//  * 所有分数现在都已标准化为相似度 [0, 1]，越大越好
//  */
// const getScoreDescription = (): string => {
//   // 向量检索分数已标准化为相似度，越大越好
//   return '相似度分数: 越大越好'
// }
//
// /**
//  * 获取 Rerank 分数说明信息
//  * Rerank 分数也已标准化为相似度 [0, 1]，越大越好
//  */
// const getRerankScoreDescription = (): string => {
//   // Rerank 分数已标准化为相似度，越大越好
//   return '相似度分数: 越大越好'
// }
//
// /**
//  * 获取原始分数方向说明（简化版，用于统计区）
//  * 注意：后端已对原始分数进行标准化，所有分数都是相似度
//  */
// const getOriginalScoreDirectionDescription = (): string => {
//   // 原始分数已标准化为相似度，越大越好
//   return '越大越好（已标准化）'
// }
//
// /**
//  * 检查 Rerank 分数和原始分数方向是否一致
//  * 所有分数都已标准化为相似度，方向一致
//  */
// const isScoreDirectionConsistent = (): boolean => {
//   // 所有分数都已标准化为相似度 [0, 1]，越大越好
//   // 因此方向总是一致的
//   return true
// }
//
// /**
//  * 判断分数是"越大越好"还是"越小越好"
//  * 所有分数都已标准化为相似度，总是越大越好
//  */
// const isHigherBetter = (): boolean => {
//   // 所有分数都已标准化为相似度 [0, 1]，越大越好
//   return true
// }
//
// const getScoreColor = (score: number): string => {
//   // 所有分数都已标准化为相似度 [0, 1]，越大越好
//   // 分数越高（越接近 1）= 相关性越高 = 绿色
//   // 分数越低（越接近 0）= 相关性越低 = 灰色
//
//   if (score >= 0.8) return 'bg-green-100 text-green-800'
//   if (score >= 0.6) return 'bg-blue-100 text-blue-800'
//   if (score >= 0.4) return 'bg-yellow-100 text-yellow-700'
//   return 'bg-gray-200 text-gray-700'
// }

/**
 * 智能格式化浮点数，保持完整精度
 * 去除不必要的末尾 0，但保留有效精度
 */
const formatFloat = (num: number): string => {
  // 转为字符串
  const str = num.toString()
  // 如果包含小数点，去除末尾的 0
  if (str.includes('.')) {
    return str.replace(/\.?0+$/, '')
  }
  return str
}

// const formatRerankScore = (result: any) => {
//   // 格式化 Rerank 分数 - 显示标准化后的相似度分数 [0, 1]
//   const rerankScore = result.rerank_score ?? result.score ?? 0
//
//   // 显示标准化后的 Rerank 分数，保持完整精度
//   const rerankScoreDisplay = formatFloat(rerankScore)
//
//   // 原始分数（向量检索标准化分数）- 这更符合用户预期
//   // 因为它是 [0, 1] 范围的相似度，与 Rerank 分数可比
//   const originalScore = result.original_score ?? result.original_raw_score ?? 0
//   const originalScoreDisplay = formatFloat(originalScore)
//
//   return `${rerankScoreDisplay} (向量检索: ${originalScoreDisplay})`
// }
//
// const formatScore = (score: number, rawScore?: number | null) => {
//   // 显示标准化后的相似度分数 [0, 1]
//   // 原始分数作为参考信息单独显示
//   const displayScore = score
//
//   // 使用智能格式化，保持完整精度
//   return formatFloat(displayScore)
// }


const formatFieldValue = (value: unknown) => {
  if (Array.isArray(value)) {
    return `[${value.slice(0, 3).join(', ')}${value.length > 3 ? '...' : ''}]`
  }
  if (typeof value === 'object' && value !== null) {
    return JSON.stringify(value).slice(0, 50)
  }
  return String(value)
}

const copyResultData = async (result: any) => {
  try {
    const dataToCopy: any = {
      id: result.id,
      content: result.content,
    }

    // 添加通用字段
    if ('rank' in result) dataToCopy.rank = result.rank
    if ('score' in result) dataToCopy.score = result.score
    if ('raw_score' in result) dataToCopy.raw_score = result.raw_score
    if ('vector' in result) dataToCopy.vector = result.vector
    if ('metadata' in result) dataToCopy.metadata = result.metadata
    if ('custom_fields' in result) dataToCopy.custom_fields = result.custom_fields

    // 添加 Rerank 特定字段
    if ('original_rank' in result) dataToCopy.original_rank = result.original_rank
    if ('original_score' in result) dataToCopy.original_score = result.original_score
    if ('original_raw_score' in result) dataToCopy.original_raw_score = result.original_raw_score
    if ('rerank_score' in result) dataToCopy.rerank_score = result.rerank_score
    if ('rerank_rank' in result) dataToCopy.rerank_rank = result.rerank_rank
    if ('score_delta' in result) dataToCopy.score_delta = result.score_delta
    if ('rank_delta' in result) dataToCopy.rank_delta = result.rank_delta

    const jsonString = JSON.stringify(dataToCopy, null, 2)
    await navigator.clipboard.writeText(jsonString)
    toast.success('数据已复制到剪贴板')
  } catch {
    toast.error('复制失败')
  }
}

const getStoredModelName = () => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (stored) {
    return stored.model_name || stored.model
  }
  return '-'
}

const hasStoredModelInfo = () => {
  return !!selectedCollection.value?.embedding_models_used?.primary
}

const isMatchingStoredModel = (model: EmbeddingModel) => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (!stored) return false
  return model.provider === stored.provider && model.model_name === stored.model
}

// const isDimensionMatching = () => {
//   if (!selectedCollection.value || !selectedEmbeddingModel.value) return false
//   const collectionDimension = selectedCollection.value.dimension
//   // 如果选择了维度，使用选择的维度；否则使用模型的默认维度（第一个维度）
//   const actualDimension = selectedDimension.value || selectedEmbeddingModel.value.dimensions[0]
//   return actualDimension === collectionDimension
// }

const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    } else {
      toast.error(res.message || '加载向量数据库失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
}

const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      embeddingModels.value = res.data.items.filter(model => model.is_enabled)
    } else {
      toast.error(res.message || '加载嵌入模型失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载嵌入模型失败')
  } finally {
    loadingEmbeddingModels.value = false
  }
}

const loadRerankModels = async () => {
  loadingRerankModels.value = true
  try {
    // 调用 Rerank 模型分页接口，获取所有启用的模型
    const response = await getRerankModels(1, 1000)
    if (response.success && response.data) {
      // 只显示启用的模型
      rerankModels.value = response.data.items.filter(m => m.is_enabled)
    } else {
      toast.error(response.message || '加载 Rerank 模型失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载 Rerank 模型失败')
  } finally {
    loadingRerankModels.value = false
  }
}

const loadCollections = async () => {
  if (!selectedVectorDb.value) return

  loadingCollections.value = true
  collections.value = []
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      1,
      100
    )
    if (res.success && res.data) {
      collections.value = res.data.items
    } else {
      toast.error(res.message || '加载集合列表失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    toast.error(err.response?.data?.detail || err.message || '加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}

// 统一量程后的约束逻辑处理
const handleTopNInput = (event: Event) => {
  const target = event.target as HTMLInputElement
  const val = parseInt(target.value)
  vectorTopN.value = val

  // 级联约束：K 不能超过 N
  if (vectorTopK.value > val) {
    vectorTopK.value = val
  }
  // 级联约束：Rerank 不能超过 K
  if (rerankTopN.value > vectorTopK.value) {
    rerankTopN.value = vectorTopK.value
  }

  updateRangeProgress()
}

const handleTopKInput = (event: Event) => {
  const target = event.target as HTMLInputElement
  let val = parseInt(target.value)

  // 1. 不能超过 Top-N
  if (val > vectorTopN.value) {
    val = vectorTopN.value
  }
  
  // 移除之前的 50 硬上限，统一量程为 200 以保证体感一致

  vectorTopK.value = val
  updateRangeProgress()
}

const handleRerankTopNInput = (event: Event) => {
  const target = event.target as HTMLInputElement
  let val = parseInt(target.value)

  // 不能超过 Top-K
  if (val > vectorTopK.value) {
    val = vectorTopK.value
  }

  rerankTopN.value = val
  updateRangeProgress()
}

// 监听部署类型变化
watch(deploymentType, async () => {
  // 清空向量数据库和集合选择
  selectedVectorDb.value = null
  selectedCollection.value = null
  collections.value = []
  searchResults.value = null
})

// 监听 Top-K 变化，确保 Top-N 不小于 Top-K
watch(vectorTopK, (newTopK) => {
  if (vectorTopN.value < newTopK) {
    vectorTopN.value = newTopK
    // toast.warning('Top-N 已自动调整为大于等于 Top-K 的值')
  }
  // 同时确保 rerankTopN 不超过新的 vectorTopK
  if (rerankTopN.value > newTopK) {
    rerankTopN.value = newTopK
  }
  nextTick(() => updateRangeProgress())
})

// 监听 Top-N 变化，确保 Top-K 不超过 Top-N
watch(vectorTopN, (newTopN) => {
  if (vectorTopK.value > newTopN) {
    vectorTopK.value = newTopN
  }
  nextTick(() => updateRangeProgress())
})

// 监听 Rerank Top-N 变化，确保不超过向量检索的 Top-K
watch(rerankTopN, (newRerankTopN) => {
  if (newRerankTopN > vectorTopK.value) {
    rerankTopN.value = vectorTopK.value
  }
  nextTick(() => updateRangeProgress())
})

// 监听 Rerank 启用状态，更新滑块进度条
watch(enableRerank, async (enabled) => {
  if (enabled) {
    // 如果启用 Rerank 且未选择模型，自动选择第一个可用模型
    if (!selectedRerankModel.value && rerankModels.value.length > 0) {
      selectedRerankModel.value = rerankModels.value[0]
    }
  }
  await nextTick()
  updateRangeProgress()
})

// 监听集合变化，更新滑块进度条
watch(selectedCollection, async () => {
  await nextTick()
  updateRangeProgress()
})

// 监听向量数据库变化，更新滑块进度条
watch(selectedVectorDb, async () => {
  await nextTick()
  updateRangeProgress()
})

// 监听集合变化，自动选择第一个兼容的嵌入模型
watch(selectedCollection, async (newCollection) => {
  if (newCollection && !selectedEmbeddingModel.value) {
    // 找到第一个支持该集合维度的嵌入模型
    const compatibleModel = embeddingModels.value.find(model =>
      model.dimensions.includes(newCollection.dimension)
    )
    if (compatibleModel) {
      selectedEmbeddingModel.value = compatibleModel
      selectedDimension.value = newCollection.dimension
    }
  }
})

// 加载知识问答默认配置
const loadQAConfigDefaults = async () => {
  loadingDefaults.value = true
  try {
    const res = await getQAConfigDefaults()
    if (res.success && res.data) {
      qaDefaults.value = res.data
      // 使用QA配置的默认值
      if (useQaConfigDefaults.value) {
        vectorTopN.value = res.data.retrieval_config?.retrieve_n || 100
        vectorTopK.value = res.data.retrieval_config?.top_k || 10
        vectorThreshold.value = res.data.retrieval_config?.similarity_threshold || 0.0
        enableRerank.value = res.data.retrieval_config?.enable_rerank || false
        rerankTopN.value = res.data.retrieval_config?.rerank_top_n || 5
        rerankThreshold.value = res.data.retrieval_config?.rerank_threshold || 0.0
      }
    }
  } catch (error) {
    console.error('加载默认配置失败:', error)
    toast.error('加载默认配置失败')
  } finally {
    loadingDefaults.value = false
    nextTick(() => updateRangeProgress())
  }
}

// 重置为QA配置默认值
const resetToQaDefaults = () => {
  if (qaDefaults.value) {
    vectorTopN.value = qaDefaults.value.retrieval_config?.retrieve_n || 100
    vectorTopK.value = qaDefaults.value.retrieval_config?.top_k || 10
    vectorThreshold.value = qaDefaults.value.retrieval_config?.similarity_threshold || 0.0
    enableRerank.value = qaDefaults.value.retrieval_config?.enable_rerank || false
    rerankTopN.value = qaDefaults.value.retrieval_config?.rerank_top_n || 5
    rerankThreshold.value = qaDefaults.value.retrieval_config?.rerank_threshold || 0.0

    // 等待DOM更新后刷新滑块进度条
    nextTick(() => {
      updateRangeProgress()
    })

    toast.success('已重置为知识问答配置默认值')
  }
}

onMounted(async () => {
  // 并行加载数据
  await Promise.all([
    loadVectorDatabases(),
    loadEmbeddingModels(),
    loadRerankModels(),
    loadQAConfigDefaults()
  ])

  // 初始化滑块进度条样式
  updateRangeProgress()

  // 默认行为：1. 选择本地知识库，无可用时回退到云端
  deploymentType.value = 'local'

  // 等待下一帧，确保过滤后的向量数据库已更新
  await nextTick()

  // 优先本地，无可用数据库时回退到云端
  let candidateDbs = filteredVectorDbs.value
  if (candidateDbs.length === 0 && vectorDbs.value.length > 0) {
    // 本地无可用数据库，尝试切换到云端
    deploymentType.value = 'cloud'
    await nextTick()
    candidateDbs = filteredVectorDbs.value
  }

  // 2. 默认选择第一个可用的数据库
  if (candidateDbs.length > 0) {
    selectedVectorDb.value = candidateDbs[0]

    // 加载集合列表
    await loadCollections()

    // 等待集合列表加载完成
    await nextTick()

    // 3. 默认选择第一个集合
    if (collections.value.length > 0) {
      selectedCollection.value = collections.value[0]

      // 4. 默认匹配对应的嵌入模型，如果未匹配到则默认选中适配该维度的第一个嵌入模型
      const collectionDimension = selectedCollection.value.dimension

      // 首先尝试匹配集合中存储的嵌入模型
      const storedModel = selectedCollection.value.embedding_models_used?.primary
      let matchedModel: EmbeddingModel | null = null

      if (storedModel) {
        // 查找与存储模型匹配的嵌入模型
        matchedModel = embeddingModels.value.find(model =>
          model.provider === storedModel.provider &&
          model.model_name === storedModel.model_name &&
          model.dimensions.includes(collectionDimension)
        ) || null
      }

      // 如果未匹配到存储的模型，则选择第一个支持该维度的嵌入模型
      if (!matchedModel) {
        matchedModel = embeddingModels.value.find(model =>
          model.dimensions.includes(collectionDimension)
        ) || null
      }

      if (matchedModel) {
        selectedEmbeddingModel.value = matchedModel
        selectedDimension.value = collectionDimension
      }
    }
  }

  // 5. Rerank 模型自动选中（放在 Promise.all 之后，确保 rerankModels 已加载）
  if (enableRerank.value && !selectedRerankModel.value && rerankModels.value.length > 0) {
    selectedRerankModel.value = rerankModels.value[0]
  }
})

// 更新滑块进度条
const updateRangeProgress = () => {
  const ranges = document.querySelectorAll('input[type="range"]')
  ranges.forEach(range => {
    const input = range as HTMLInputElement
    const isGreen = input.classList.contains('range-green')
    const isCyan = input.classList.contains('range-cyan')
    const updateProgress = () => {
      const min = parseFloat(input.min)
      const max = parseFloat(input.max)
      const val = parseFloat(input.value)
      const percentage = ((val - min) / (max - min)) * 100
      let color = '#3b82f6' // 默认蓝色
      if (isGreen) {
        color = '#14b8a6' // 绿色
      } else if (isCyan) {
        color = '#06b6d4' // 青色
      }
      input.style.setProperty('--progress', percentage + '%')
      input.style.setProperty('--progress-color', color)
    }
    updateProgress()
    input.addEventListener('input', updateProgress)
  })
}

</script>

<style scoped>
/* 滚动条美化 */
.overflow-y-auto::-webkit-scrollbar {
  width: 6px;
}
.overflow-y-auto::-webkit-scrollbar-track {
  background: transparent;
}
.overflow-y-auto::-webkit-scrollbar-thumb {
  background: #e2e8f0;
  border-radius: 10px;
}
.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: #cbd5e1;
}

/* 滑块样式 */
input[type="range"] {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  margin-top: -6px;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

input[type="range"]::-webkit-slider-thumb:hover {
  transform: scale(1.1);
}

input[type="range"]::-moz-range-thumb:hover {
  transform: scale(1.1);
}

/* 滑块轨道蓝色进度条 */
input[type="range"]::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

input[type="range"]::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

/* Rerank �块浅绿色进度条 */
input[type="range"].range-green {
  accent-color: #10b981 !important;
}

input[type="range"].range-green::-webkit-slider-thumb {
  -webkit-appearance: none !important;
  appearance: none !important;
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #10b981 !important;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  margin-top: -6px;
}

input[type="range"].range-green::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #10b981 !important;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

input[type="range"].range-green::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #14b8a6) 0%, var(--progress-color, #14b8a6) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
  border-radius: 4px;
  height: 4px;
}

input[type="range"].range-green::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #14b8a6) 0%, var(--progress-color, #14b8a6) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
  border-radius: 4px;
  height: 4px;
}

/* 混合权重 Alpha 青色进度条 */
input[type="range"].range-cyan {
  accent-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-webkit-slider-thumb {
  -webkit-appearance: none !important;
  appearance: none !important;
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #06b6d4 !important;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  margin-top: -6px;
}

input[type="range"].range-cyan::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #06b6d4 !important;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

input[type="range"].range-cyan::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color, #06b6d4) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
  border-radius: 4px;
  height: 4px;
}

input[type="range"].range-cyan::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color, #06b6d4) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
  border-radius: 4px;
  height: 4px;
}

/* Tooltip 样式 */
.tooltip-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1rem;
  height: 1rem;
  color: #9ca3af;
  cursor: pointer;
  position: relative;
}

.tooltip-icon:hover {
  color: #4b5563;
}

.tooltip-icon::before {
  content: attr(data-tooltip);
  position: absolute;
  left: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-left: 0.5rem;
  padding: 0.5rem 0.75rem;
  background-color: white;
  color: #111827;
  font-size: 0.875rem;
  font-weight: 400;
  border: 1px solid #d1d5db;
  border-radius: 0.5rem;
  white-space: normal;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: all 0.2s;
  z-index: 50;
  min-width: 200px;
  max-width: 320px;
  text-align: left;
  line-height: 1.5;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
}

.tooltip-icon::after {
  content: '';
  position: absolute;
  left: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-left: 0;
  border-width: 5px;
  border-style: solid;
  border-color: transparent;
  border-right-color: #d1d5db;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: all 0.2s;
  z-index: 50;
}

.tooltip-icon:hover::before,
.tooltip-icon:hover::after {
  opacity: 1;
  visibility: visible;
}
</style>
