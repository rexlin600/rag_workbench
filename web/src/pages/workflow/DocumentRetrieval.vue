<template>
  <div class="flex gap-4 h-[calc(100vh-2rem)]">
    <!-- 左侧：参数配置区 -->
    <div class="w-96 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 self-start sticky top-4 max-h-[calc(100vh-2rem)] overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">知识问答配置</h2>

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

      <!-- 2. 检索配置 -->
      <div class="space-y-2">
        <h3 class="text-lg font-bold text-emerald-600 flex items-center gap-2">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          检索配置
        </h3>
        <div class="space-y-2">
          <!-- 嵌入模型 -->
          <div>
            <label class="text-sm font-semibold text-blue-600 block mb-1.5">嵌入模型</label>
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
            <!-- 维度信息 (已锁定) -->
            <div v-if="selectedEmbeddingModel" class="flex items-center gap-2 mt-2 text-sm">
              <span class="px-2 py-0.5 bg-green-100 text-green-700 rounded font-medium border border-green-200">
                {{ selectedCollection?.dimension }}D
              </span>
              <span v-if="selectedEmbeddingModel.dimensions.length > 1" class="text-gray-500">
                模型支持: {{ selectedEmbeddingModel.dimensions.join(', ') }}D
              </span>
            </div>
          </div>

          <!-- Top-K -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                召回数量 Top-K
                <span
                  class="tooltip-icon"
                  data-tooltip="从向量库中召回相似度最高的 K 个结果"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ topK }}</span>
            </div>
            <input
              type="range"
              v-model.number="topK"
              min="1"
              max="50"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-cyan"
            >
          </div>

          <!-- 相似度阈值 -->
          <div>
            <div class="flex justify-between items-center mb-1.5">
              <label class="text-sm font-semibold text-cyan-600 flex items-center gap-1">
                相似度阈值
                <span
                  class="tooltip-icon"
                  data-tooltip="过滤相似度低于此阈值的结果，0 表示不过滤"
                >
                  <svg class="w-3.5 h-3.5" viewBox="0 0 20 20" fill="none">
                    <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                    <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                    <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                  </svg>
                </span>
              </label>
              <span class="text-sm font-semibold text-cyan-600">{{ threshold.toFixed(2) }}</span>
            </div>
            <input
              type="range"
              v-model.number="threshold"
              min="0"
              max="1"
              step="0.01"
              class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-cyan"
            >
          </div>

          <!-- Rerank -->
          <div class="flex items-center justify-between pt-1">
            <h3 class="text-base font-bold text-green-500 flex items-center gap-2">
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h13M3 8h9m-9 4h6m4 0l4-4m0 0l4 4m-4-4v12" />
              </svg>
              Rerank
            </h3>
            <label class="inline-flex items-center cursor-pointer" :class="!selectedCollection && 'opacity-50 cursor-not-allowed'">
              <div class="relative">
                <input
                  type="checkbox"
                  v-model="enableRerank"
                  class="sr-only peer"
                  :disabled="!selectedCollection"
                >
                <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 peer-focus:ring-offset-1 rounded-full transition-colors duration-200 peer-checked:bg-green-500"></div>
                <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all duration-200 peer-checked:translate-x-5 peer-checked:border-white shadow-sm"></div>
              </div>
            </label>
          </div>

          <div v-if="enableRerank" class="space-y-2 mt-2 pl-2 border-l-2 border-green-200">
            <select
              v-model="selectedRerankModel"
              class="w-full px-2 py-1 text-sm border border-gray-300 rounded-lg"
              :disabled="loadingRerankModels"
            >
              <option :value="null">选择模型</option>
              <option v-for="model in rerankModels" :key="model.id" :value="model">
                {{ model.provider_display_name }} - {{ model.model_display_name }}
              </option>
            </select>
            <!-- Top-N 滑块 -->
            <div>
              <div class="flex justify-between items-center mb-1.5">
                <label class="text-sm font-semibold text-green-500 flex items-center gap-1">
                  Top-N
                  <span
                    class="tooltip-icon"
                    data-tooltip="Rerank 后返回的最终结果数，必须小于等于 Top-K"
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
                :max="topK"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-green"
              >
            </div>
            <!-- Rerank 相似度阈值 -->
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
                min="0"
                max="1"
                step="0.01"
                class="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-green"
              >
            </div>
          </div>
        </div>
      </div>

      <!-- 3. 当前使用的默认配置 -->
      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-gray-600">默认配置</h3>
          <button
            @click="goToConfigPage"
            class="text-xs text-indigo-600 hover:text-indigo-700 flex items-center gap-1"
          >
            前往配置管理
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>

        <div v-if="loadingDefaults" class="p-3 bg-gray-50 rounded-lg border border-gray-200 text-center text-sm text-gray-400">
          加载配置中...
        </div>

        <div v-else-if="qaDefaults" class="space-y-2">
          <!-- 提示词模板 -->
          <div class="p-2.5 bg-gray-50 rounded-lg border border-gray-200">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <svg class="w-4 h-4 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <span class="text-sm text-gray-600">提示词</span>
              </div>
              <span class="text-sm font-medium text-gray-800">{{ qaDefaults.prompt_template?.template_name || '未配置' }}</span>
            </div>
          </div>

          <!-- LLM 配置 -->
          <div class="p-2.5 bg-gray-50 rounded-lg border border-gray-200">
            <div class="flex items-center justify-between mb-1.5">
              <div class="flex items-center gap-2">
                <svg class="w-4 h-4 text-orange-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                </svg>
                <span class="text-sm text-gray-600">LLM 模型</span>
              </div>
              <span class="text-sm font-medium text-gray-800">
                {{ qaDefaults.llm_config?.model_display_name || '未配置' }}
              </span>
            </div>
            <div v-if="qaDefaults.llm_config?.parameters" class="flex items-center gap-2 text-xs text-gray-500 pl-6">
              <span v-if="qaDefaults.llm_config.parameters.temperature" class="px-1.5 py-0.5 bg-gray-100 rounded">
                Temp: {{ qaDefaults.llm_config.parameters.temperature }}
              </span>
              <span v-if="qaDefaults.llm_config.parameters.max_tokens" class="px-1.5 py-0.5 bg-gray-100 rounded">
                Max: {{ qaDefaults.llm_config.parameters.max_tokens }}
              </span>
            </div>
          </div>
        </div>

        <div v-else class="p-3 bg-red-50 rounded-lg border border-red-200 text-center text-sm text-red-600">
          加载配置失败，请前往配置管理设置
        </div>
      </div>
    </div>

    <!-- 右侧：对话区域 -->
    <div class="flex-1 flex flex-col min-w-0 bg-gradient-to-br from-white to-indigo-50/30 border border-gray-200 rounded-lg overflow-hidden shadow-sm">
      <!-- 顶部输入框（固定区域） -->
      <div class="flex-shrink-0 p-4 bg-white/80 backdrop-blur-sm border-b border-gray-200/50">
        <!-- 标题栏 -->
        <div class="flex items-center justify-between mb-3">
          <div class="flex items-center gap-2">
            <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-sm">
              <svg class="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
            </div>
            <div>
              <h2 class="text-sm font-semibold text-gray-800">知识问答</h2>
              <p class="text-xs text-gray-500">基于检索增强生成（RAG）</p>
            </div>
          </div>
        </div>

        <!-- 输入框容器 -->
        <div class="relative">
          <div class="absolute left-4 top-4 text-gray-400 pointer-events-none">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
          </div>
          <textarea
            v-model="question"
            rows="2"
            :maxlength="MAX_INPUT_LENGTH"
            placeholder="请输入您的问题..."
            class="w-full pl-12 pr-16 py-3.5 text-sm border-2 border-gray-200 rounded-2xl focus:outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10 resize-none overflow-hidden min-h-[56px] max-h-[200px] bg-gray-50/50 hover:bg-gray-50 focus:bg-white transition-all disabled:bg-gray-100 disabled:text-gray-400 placeholder:text-gray-400"
            :disabled="!canSubmit || isProcessing"
            @input="autoResizeTextarea"
            @keydown.enter.prevent="handleEnterKey"
          ></textarea>

          <!-- 发送按钮 -->
          <button
            @click="handleAsk"
            :disabled="!canAsk || isProcessing"
            class="absolute right-3 top-1/2 -translate-y-1/2 p-2.5 bg-gradient-to-r from-indigo-600 to-purple-600 text-white rounded-xl hover:from-indigo-700 hover:to-purple-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:opacity-40 disabled:cursor-not-allowed transition-all shadow-md hover:shadow-lg disabled:shadow-none"
          >
            <svg v-if="!isProcessing" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
            <svg v-else class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
          </button>
        </div>

        <!-- 底部提示信息 -->
        <div class="flex items-center justify-between mt-2 px-1">
          <div class="flex items-center gap-3 text-xs text-gray-400">
            <span class="flex items-center gap-1">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
              Enter 发送
            </span>
            <span class="flex items-center gap-1">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4" />
              </svg>
              Shift+Enter 换行
            </span>
          </div>
          <span v-if="question" class="text-xs font-medium" :class="question.length > MAX_INPUT_LENGTH * 0.9 ? 'text-red-500' : 'text-gray-400'">
            {{ question.length }}/{{ MAX_INPUT_LENGTH }}
          </span>
        </div>
      </div>

      <!-- 对话历史记录区域（可滚动） -->
      <div class="flex-1 overflow-y-auto p-5 space-y-5" ref="chatContainer">
        <!-- 空状态提示 -->
        <div v-if="chatHistory.length === 0 && !isProcessing" class="flex flex-col items-center justify-center h-full text-gray-400">
          <div class="w-20 h-20 mb-5 rounded-2xl bg-gradient-to-br from-indigo-100 to-purple-100 flex items-center justify-center">
            <svg class="w-10 h-10 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            </svg>
          </div>
          <p class="text-lg font-medium text-gray-600">开始您的知识问答之旅</p>
          <p class="text-sm mt-2 text-gray-400">配置知识库后，在上方输入问题开始对话</p>
        </div>

        <!-- 对话历史 -->
        <template v-for="(msg, idx) in chatHistory" :key="idx">
          <!-- 问题 -->
          <div v-if="msg.type === 'question'" class="flex justify-end">
            <div class="max-w-[80%] bg-gradient-to-br from-indigo-500 to-purple-600 text-white px-5 py-3 rounded-2xl rounded-br-sm shadow-md">
              <p class="whitespace-pre-wrap text-sm leading-relaxed">{{ msg.content }}</p>
            </div>
          </div>

          <!-- 思考过程 -->
          <div v-else-if="msg.type === 'reasoning'" class="flex justify-start">
            <div class="max-w-[85%]">
              <button
                @click="msg.showReasoning = !(msg.showReasoning ?? false)"
                class="flex items-center justify-between w-full px-3 py-2.5 text-xs text-gray-600 bg-blue-50/50 hover:bg-blue-100/70 transition-colors rounded-xl border border-blue-100/50"
              >
                <div class="flex items-center gap-2">
                  <svg class="w-3.5 h-3.5 transition-transform text-gray-400" :class="{ 'rotate-90': msg.showReasoning }" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                  </svg>
                  <span class="font-medium">思考过程</span>
                </div>
                <!-- 思考统计信息 -->
                <div v-if="msg.qaStats" class="flex items-center gap-3 text-xs text-gray-400">
                  <span v-if="msg.qaStats.reasoning_time" class="flex items-center gap-1">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    {{ (msg.qaStats.reasoning_time * 1000).toFixed(0) }}ms
                  </span>
                  <span v-if="msg.qaStats.reasoning_tokens" class="flex items-center gap-1">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    {{ msg.qaStats.reasoning_tokens }} tokens
                  </span>
                </div>
              </button>
              <!-- 思考过程内容 -->
              <div v-show="msg.showReasoning" class="mt-2 px-3">
                <div class="p-2.5 bg-white rounded-xl border border-gray-200/60 text-sm">
                  <div class="prose prose-xs max-w-none text-gray-700" v-html="renderMarkdown(msg.content)"></div>
                </div>
              </div>
            </div>
          </div>

          <!-- 答案 -->
          <div v-else-if="msg.type === 'answer'" class="flex justify-start">
            <div class="max-w-[85%]">
              <!-- 检索结果（如果有） -->
              <div v-if="msg.searchResults && msg.searchResults.results?.length > 0" class="mb-3">
                <button
                  @click="toggleHistoryResults(msg)"
                  class="flex items-center justify-between w-full px-3 py-2.5 text-xs text-gray-600 bg-blue-50/50 hover:bg-blue-100/70 transition-colors group rounded-xl border border-blue-100/50"
                >
                  <div class="flex items-center gap-2">
                    <svg
                      :class="msg.showResults ? 'rotate-90' : ''"
                      class="w-3.5 h-3.5 transition-transform text-gray-400"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                    </svg>
                    <span class="font-medium">检索结果</span>
                    <span class="px-2 py-0.5 bg-indigo-50 text-indigo-600 rounded text-xs font-medium">
                      {{ msg.searchResults.results.length }}条
                    </span>
                    <span v-if="isRerankResult(msg.searchResults)" class="text-xs text-green-600">
                      | 从召回 {{ (msg.searchResults as any).recall_count || '-' }} 条中重排序
                    </span>
                  </div>
                  <!-- 检索统计信息 -->
                  <div v-if="msg.qaStats" class="flex items-center gap-3 text-xs text-gray-400">
                    <span class="flex items-center gap-1">
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      {{ (msg.qaStats.search_time * 1000).toFixed(0) }}ms
                    </span>
                    <span v-if="msg.qaStats.search_tokens" class="flex items-center gap-1">
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                      </svg>
                      {{ msg.qaStats.search_tokens }} tokens
                    </span>
                  </div>
                </button>
                <!-- 检索结果内容 -->
                <div v-if="msg.showResults" class="mt-2 px-3 space-y-2 max-h-64 overflow-y-auto">
                  <div
                    v-for="(result, idx) in msg.searchResults.results"
                    :key="result.id"
                    class="p-2.5 bg-white rounded-xl border border-gray-200/60 text-sm hover:border-indigo-200 hover:shadow-md transition-all"
                  >
                    <div class="flex items-center justify-between mb-1.5">
                      <div class="flex items-center gap-2">
                        <span class="text-xs font-mono text-gray-400">#{{ idx + 1 }}</span>

                        <!-- 普通向量检索：单个分数显示 -->
                        <template v-if="!result.rerank_score">
                          <div class="flex items-center gap-1 px-1.5 py-0.5 bg-blue-50 border border-blue-200 rounded">
                            <span class="text-xs text-blue-600">相似度</span>
                            <span class="text-xs font-semibold text-blue-700">
                              {{ formatFloat(result.score) }}
                            </span>
                          </div>
                        </template>

                        <!-- Rerank 结果：卡片式分离显示 -->
                        <template v-else>
                          <div class="flex items-center gap-1.5">
                            <div class="flex items-center gap-1 px-1.5 py-0.5 bg-blue-50 border border-blue-200 rounded">
                              <span class="text-xs text-blue-600">相似度</span>
                              <span class="text-xs font-semibold text-blue-700">
                                {{ formatFloat(result.original_score || result.score) }}
                              </span>
                            </div>
                            <div class="flex items-center gap-1 px-1.5 py-0.5 bg-green-50 border border-green-200 rounded">
                              <span class="text-xs text-green-600">Rerank</span>
                              <span class="text-xs font-semibold text-green-700">
                                {{ formatFloat(result.rerank_score) }}
                              </span>
                            </div>
                          </div>
                        </template>
                      </div>
                    </div>
                    <!-- 显示文档内容 -->
                    <template v-if="getResultContent(result)">
                      <p class="text-gray-700 text-xs leading-relaxed whitespace-pre-wrap break-words">
                        {{ getResultContent(result) }}
                      </p>
                    </template>
                    <div v-else class="p-1.5 bg-yellow-50 rounded border border-yellow-200">
                      <p class="text-xs text-yellow-700">⚠️ 检索结果无内容</p>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 思考过程（如果有，且在答案之前） -->
              <div v-if="msg.reasoningContent" class="mb-3">
                <button
                  @click="msg.showReasoning = !(msg.showReasoning ?? false)"
                  class="flex items-center justify-between w-full px-3 py-2.5 text-xs text-gray-600 bg-blue-50/50 hover:bg-blue-100/70 transition-colors rounded-xl border border-blue-100/50"
                >
                  <div class="flex items-center gap-2">
                    <svg class="w-3.5 h-3.5 transition-transform text-gray-400" :class="{ 'rotate-90': msg.showReasoning }" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                    </svg>
                    <span class="font-medium">思考过程</span>
                  </div>
                  <div class="flex items-center gap-3 text-xs text-gray-400">
                    <span v-if="msg.qaStats?.reasoning_time" class="flex items-center gap-1">
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      {{ (msg.qaStats.reasoning_time * 1000).toFixed(0) }}ms
                    </span>
                    <span v-if="msg.qaStats?.reasoning_tokens" class="flex items-center gap-1">
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                      </svg>
                      {{ msg.qaStats.reasoning_tokens }} tokens
                    </span>
                  </div>
                </button>
                <!-- 思考过程内容 -->
                <div v-show="msg.showReasoning" class="mt-2 px-3">
                  <div class="p-2.5 bg-white rounded-xl border border-gray-200/60 text-sm">
                    <div class="prose prose-xs max-w-none text-gray-700" v-html="renderMarkdown(msg.reasoningContent)"></div>
                  </div>
                </div>
              </div>

              <!-- 回答内容 -->
              <div class="relative">
                <div class="bg-white/90 backdrop-blur-sm text-gray-800 px-4 py-3 rounded-xl border border-gray-200/60 shadow-sm">
                  <div class="prose prose-sm max-w-none" v-html="renderMarkdown(msg.content)"></div>
                </div>
                <!-- 复制按钮 -->
                <button
                  @click="copyText(msg.content)"
                  class="absolute -top-3 -right-3 p-2 bg-white text-gray-500 rounded-lg shadow-md border border-gray-200 hover:text-indigo-600 hover:border-indigo-300 hover:shadow-lg transition-all group"
                  title="复制答案"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                </button>
              </div>

              <!-- 统计信息 -->
              <div v-if="msg.qaStats" class="mt-2 space-y-2">
                <!-- 时间统计 -->
                <div class="flex flex-wrap items-center gap-2 text-xs">
                  <!-- 检索阶段 -->
                  <div v-if="msg.qaStats.search_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-blue-50 rounded-lg text-blue-700">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    <span class="font-medium">检索</span>
                    <span>{{ formatNumber((msg.qaStats.search_time * 1000).toFixed(0)) }}ms</span>
                  </div>

                  <!-- 思考阶段 -->
                  <div v-if="msg.qaStats.reasoning_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-amber-50 rounded-lg text-amber-700">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                    </svg>
                    <span class="font-medium">思考</span>
                    <span>{{ formatNumber((msg.qaStats.reasoning_time * 1000).toFixed(0)) }}ms</span>
                  </div>

                  <!-- 生成阶段 -->
                  <div v-if="msg.qaStats.generation_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-green-50 rounded-lg text-green-700">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    <span class="font-medium">生成</span>
                    <span>{{ formatNumber((msg.qaStats.generation_time * 1000).toFixed(0)) }}ms</span>
                  </div>

                  <!-- 总耗时 -->
                  <div v-if="msg.qaStats.total_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-gray-100 rounded-lg text-gray-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <span>总计</span>
                    <span>{{ formatNumber((msg.qaStats.total_time * 1000).toFixed(0)) }}ms</span>
                  </div>
                </div>

                <!-- Token 统计 -->
                <div v-if="msg.qaStats.total_tokens || msg.qaStats.search_tokens || msg.qaStats.reasoning_tokens || msg.qaStats.generation_tokens" class="flex flex-wrap items-center gap-2 text-xs">
                  <!-- 检索 Tokens -->
                  <div v-if="msg.qaStats.search_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-blue-100 rounded-lg text-blue-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    <span>检索</span>
                    <span class="text-blue-800">{{ formatNumber(msg.qaStats.search_tokens) }}</span>
                  </div>

                  <!-- 思考 Tokens -->
                  <div v-if="msg.qaStats.reasoning_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-amber-100 rounded-lg text-amber-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                    </svg>
                    <span>思考</span>
                    <span class="text-amber-800">{{ formatNumber(msg.qaStats.reasoning_tokens) }}</span>
                  </div>

                  <!-- 生成 Tokens -->
                  <div v-if="msg.qaStats.generation_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-green-100 rounded-lg text-green-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    <span>生成</span>
                    <span class="text-green-800">{{ formatNumber(msg.qaStats.generation_tokens) }}</span>
                  </div>

                  <!-- Tokens 总计 -->
                  <div v-if="msg.qaStats.total_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-indigo-100 rounded-lg text-indigo-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 8h10M7 12h4m1 8l-4-4H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-3l-4 4z" />
                    </svg>
                    <span>总计</span>
                    <span class="text-indigo-400">·</span>
                    <span class="text-indigo-900">{{ formatNumber(msg.qaStats.input_tokens || 0) }}in + {{ formatNumber(msg.qaStats.output_tokens || 0) }}out = {{ formatNumber(msg.qaStats.total_tokens) }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </template>

        <!-- 当前正在处理的回答 -->
        <div v-if="isProcessing" class="space-y-4">
          <!-- 当前检索结果 -->
          <div v-if="searchResults && searchResults.results?.length > 0" class="flex justify-start">
            <div class="max-w-[90%] bg-gray-50/80 backdrop-blur-sm rounded-2xl border border-gray-200/50 overflow-hidden shadow-sm">
              <!-- 检索结果头部 -->
              <button
                @click="toggleCurrentResults"
                class="w-full flex items-center justify-between px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-100/50 transition-colors group"
              >
                <div class="flex items-center gap-2">
                  <svg
                    :class="showCurrentResults ? 'rotate-90' : ''"
                    class="w-4 h-4 transition-transform text-gray-400"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                  </svg>
                  <span class="font-medium">检索结果</span>
                  <span class="px-2 py-0.5 bg-indigo-50 text-indigo-600 rounded-lg text-xs font-medium">
                    {{ searchResults.results.length }}条
                  </span>
                  <span v-if="isRerankResult(searchResults)" class="text-xs text-green-600">
                    | 从召回 {{ (searchResults as any).recall_count || '-' }} 条中重排序
                  </span>
                </div>
                <!-- 检索统计信息 -->
                <div v-if="qaStats" class="flex items-center gap-3 text-xs text-gray-400">
                  <span class="flex items-center gap-1">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    检索 {{ (qaStats.search_time * 1000).toFixed(0) }}ms
                  </span>
                  <span v-if="qaStats.total_tokens" class="flex items-center gap-1">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    {{ qaStats.total_tokens }} tokens
                  </span>
                </div>
              </button>
              <!-- 检索结果内容 -->
              <div v-if="showCurrentResults" class="px-4 pb-3 space-y-2 max-h-72 overflow-y-auto">
                <div
                  v-for="(result, idx) in searchResults.results"
                  :key="result.id"
                  class="p-3 bg-white rounded-xl border border-gray-200/50 text-sm hover:border-indigo-200 hover:shadow-md transition-all"
                >
                  <div class="flex items-center justify-between mb-2">
                    <div class="flex items-center gap-2">
                      <span class="text-xs font-mono text-gray-400">#{{ idx + 1 }}</span>

                      <!-- 普通向量检索：单个分数显示 -->
                      <template v-if="!result.rerank_score">
                        <div class="flex items-center gap-1.5 px-2 py-1 bg-blue-50 border border-blue-200 rounded">
                          <span class="text-xs text-blue-600 font-medium">相似度</span>
                          <span class="text-sm font-semibold text-blue-700">
                            {{ formatFloat(result.score) }}
                          </span>
                        </div>
                      </template>

                      <!-- Rerank 结果：卡片式分离显示 -->
                      <template v-else>
                        <div class="flex items-center gap-2">
                          <!-- 相似度分数卡片（蓝色） -->
                          <div class="flex items-center gap-1.5 px-2 py-1 bg-blue-50 border border-blue-200 rounded">
                            <span class="text-xs text-blue-600 font-medium">相似度</span>
                            <span class="text-sm font-semibold text-blue-700">
                              {{ formatFloat(result.original_score || result.score) }}
                            </span>
                          </div>

                          <!-- Rerank 分数卡片（绿色） -->
                          <div class="flex items-center gap-1.5 px-2 py-1 bg-green-50 border border-green-200 rounded">
                            <span class="text-xs text-green-600 font-medium">Rerank</span>
                            <span class="text-sm font-semibold text-green-700">
                              {{ formatFloat(result.rerank_score) }}
                            </span>
                          </div>
                        </div>
                      </template>
                    </div>
                  </div>
                  <!-- 显示文档内容 - 支持多种字段来源 -->
                  <template v-if="getResultContent(result)">
                    <p class="text-gray-700 text-sm leading-relaxed whitespace-pre-wrap break-words">
                      {{ getResultContent(result) }}
                    </p>
                  </template>
                  <!-- 无内容时显示调试信息 -->
                  <div v-else class="p-2 bg-yellow-50 rounded border border-yellow-200">
                    <p class="text-xs text-yellow-700 font-medium mb-1">⚠️ 检索结果无内容</p>
                    <div class="text-xs text-yellow-600 space-y-1">
                      <p>content 值: "{{ result.content }}"</p>
                      <p>custom_fields.text: "{{ result.custom_fields?.text || '' }}"</p>
                      <p>可用字段: {{ Object.keys(result).join(', ') }}</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- AI 回答中 -->
          <div class="flex justify-start">
            <div class="max-w-[85%]">
              <!-- 思考过程（如果有） -->
              <div v-if="currentReasoning" class="mb-3">
                <button
                  @click="showReasoning = !showReasoning"
                  class="flex items-center justify-between w-full px-3 py-2.5 text-xs text-gray-600 bg-blue-50/50 hover:bg-blue-100/70 transition-colors rounded-xl border border-blue-100/50"
                >
                  <div class="flex items-center gap-2">
                    <svg class="w-3.5 h-3.5 transition-transform text-gray-400" :class="{ 'rotate-90': showReasoning }" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                    </svg>
                    <span class="font-medium">思考过程</span>
                  </div>
                  <!-- 思考中提示 -->
                  <div class="flex items-center gap-1.5 text-xs text-gray-400">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <span>思考中...</span>
                  </div>
                </button>
                <!-- 思考过程内容 -->
                <div v-show="showReasoning" class="mt-2 px-3">
                  <div class="p-2.5 bg-white rounded-xl border border-gray-200/60 text-sm">
                    <div class="prose prose-xs max-w-none text-gray-700" v-html="renderMarkdown(currentReasoning)"></div>
                  </div>
                </div>
              </div>

              <!-- 回答内容 -->
              <div class="relative">
                <div class="bg-white/80 backdrop-blur-sm text-gray-800 px-5 py-4 rounded-2xl rounded-bl-sm border border-gray-200/50 shadow-sm">
                  <div v-if="currentAnswer" class="prose prose-sm max-w-none" v-html="renderMarkdown(currentAnswer)"></div>
                  <div v-else class="flex items-center gap-3 text-gray-500">
                    <div class="flex items-center gap-2">
                      <div class="w-2 h-2 rounded-full bg-indigo-400 animate-pulse"></div>
                      <div class="w-2 h-2 rounded-full bg-indigo-400 animate-pulse" style="animation-delay: 0.2s"></div>
                      <div class="w-2 h-2 rounded-full bg-indigo-400 animate-pulse" style="animation-delay: 0.4s"></div>
                    </div>
                    <span class="text-sm">正在思考回答...</span>
                  </div>
                </div>

                <!-- 复制按钮 -->
                <button
                  v-if="currentAnswer"
                  @click="copyAnswer"
                  class="absolute -top-3 -right-3 p-2 bg-white text-gray-500 rounded-lg shadow-md border border-gray-200 hover:text-indigo-600 hover:border-indigo-300 hover:shadow-lg transition-all group"
                  title="复制答案"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                </button>
              </div>

              <!-- 统计信息 -->
              <div v-if="qaStats" class="mt-2 space-y-2">
                <!-- 时间统计 -->
                <div class="flex flex-wrap items-center gap-2 text-xs">
                  <!-- 检索时间 -->
                  <span v-if="qaStats.search_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-blue-50 rounded-lg text-blue-700">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    <span class="font-medium">检索</span>
                    <span>{{ formatNumber((qaStats.search_time * 1000).toFixed(0)) }}ms</span>
                  </span>

                  <!-- 生成时间 -->
                  <span v-if="qaStats.generation_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-green-50 rounded-lg text-green-700">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    <span class="font-medium">生成</span>
                    <span>{{ formatNumber((qaStats.generation_time * 1000).toFixed(0)) }}ms</span>
                  </span>

                  <!-- 总耗时 -->
                  <span v-if="qaStats.total_time" class="inline-flex items-center gap-1.5 px-2 py-1 bg-gray-100 rounded-lg text-gray-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <span>总计</span>
                    <span>{{ formatNumber((qaStats.total_time * 1000).toFixed(0)) }}ms</span>
                  </span>
                </div>

                <!-- Token 统计 -->
                <div v-if="qaStats.total_tokens || qaStats.search_tokens || qaStats.generation_tokens" class="flex flex-wrap items-center gap-2 text-xs">
                  <!-- 检索 Tokens -->
                  <span v-if="qaStats.search_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-blue-100 rounded-lg text-blue-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    <span>检索</span>
                    <span class="text-blue-800">{{ formatNumber(qaStats.search_tokens) }}</span>
                  </span>

                  <!-- 生成 Tokens -->
                  <span v-if="qaStats.generation_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-green-100 rounded-lg text-green-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                    <span>生成</span>
                    <span class="text-green-800">{{ formatNumber(qaStats.generation_tokens) }}</span>
                  </span>

                  <!-- Tokens 总计 -->
                  <span v-if="qaStats.total_tokens" class="inline-flex items-center gap-1.5 px-2 py-1 bg-indigo-100 rounded-lg text-indigo-700 font-medium">
                    <svg class="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 8h10M7 12h4m1 8l-4-4H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-3l-4 4z" />
                    </svg>
                    <span>总计</span>
                    <span class="text-indigo-400">·</span>
                    <span class="text-indigo-900">{{ formatNumber(qaStats.input_tokens || 0) }}in + {{ formatNumber(qaStats.output_tokens || 0) }}out = {{ formatNumber(qaStats.total_tokens) }}</span>
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { marked } from 'marked'
import { useToast } from '@/composables/useToast'
import { documentQAStream, documentQASearch, type StreamChunk } from '@/services/documentQAApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { getRerankModels, type RerankModel } from '@/services/rerankModelApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/qaConfigApi'

const toast = useToast()
const router = useRouter()

// 输入框配置
const MAX_INPUT_LENGTH = 200 // 最大输入字符数

// 自动调整文本框高度
const autoResizeTextarea = (event: Event) => {
  const target = event.target as HTMLTextAreaElement
  target.style.height = 'auto'
  target.style.height = target.scrollHeight + 'px'
}

// 部署类型
const deploymentTypes = [
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' }
]

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// Collection 相关
const collections = ref<CollectionInfo[]>([])
const selectedCollection = ref<CollectionInfo | null>(null)
const loadingCollections = ref(false)

// 嵌入模型
const embeddingModels = ref<EmbeddingModel[]>([])
const selectedEmbeddingModel = ref<EmbeddingModel | null>(null)
const selectedDimension = ref<number | null>(null)
const loadingEmbeddingModels = ref(false)

// 检索参数
const topK = ref(30)
const threshold = ref(0.5)

// Rerank 参数
const enableRerank = ref(false)
const rerankModels = ref<RerankModel[]>([])
const selectedRerankModel = ref<RerankModel | null>(null)
const loadingRerankModels = ref(false)
const rerankTopN = ref(20)
const rerankThreshold = ref(0.5)

// 提示词和 LLM 配置（从全局默认配置加载）
const promptConfig = ref<any>({})
const llmConfig = ref<any>({})
const qaDefaults = ref<QAConfigDefaults | null>(null)
const loadingDefaults = ref(false)

// 问题输入
const question = ref('')

// 对话历史（支持多轮对话）
interface ChatMessage {
  type: 'question' | 'answer' | 'reasoning'
  content: string
  question?: string  // 对于 answer 和 reasoning，记录对应的问题
  showReasoning?: boolean  // 每条 reasoning 消息独立的展开状态
  showResults?: boolean  // 检索结果的展开状态
  reasoningContent?: string  // 思考过程内容（用于 answer 消息）
  // 统计信息
  searchResults?: any  // 检索结果
  qaStats?: any  // QA 统计信息
}
const chatHistory = ref<ChatMessage[]>([])
const currentReasoning = ref('')  // 当前正在生成的思考过程
const currentAnswer = ref('')  // 当前正在生成的答案

const searchResults = ref<any>(null)
const isProcessing = ref(false)
const qaStats = ref<any>(null)
const showReasoning = ref(true)  // 是否显示思考过程

// UI 状态
const showCurrentResults = ref(false)

// 组件引用
const chatContainer = ref<HTMLElement>()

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

// 检查是否可以提交问题（不包括问题内容本身）
const canSubmit = computed(() => {
  return !!(
    selectedVectorDb.value &&
    selectedCollection.value &&
    selectedEmbeddingModel.value &&
    selectedDimension.value &&
    qaDefaults.value // 有默认配置
  )
})

// 检查是否有有效的问题可以提交
const canAsk = computed(() => {
  return canSubmit.value && question.value.trim()
})

// 方法
const setDeploymentType = (type: 'local' | 'cloud') => {
  deploymentType.value = deploymentType.value === type ? null : type
  handleDeploymentTypeChange()
}

const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  question.value = ''
}

const handleVectorDbChange = () => {
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  loadCollections()
}

const handleCollectionChange = () => {
  searchResults.value = null
  selectedDimension.value = null
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    const collectionDimension = selectedCollection.value.dimension
    if (!selectedEmbeddingModel.value.dimensions.includes(collectionDimension)) {
      selectedEmbeddingModel.value = null
      selectedDimension.value = null
    } else {
      // 如果当前模型支持集合维度，自动选中该维度
      selectedDimension.value = collectionDimension
    }
  }
}

const handleEmbeddingModelChange = () => {
  searchResults.value = null
  // 自动锁定为集合的维度
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    selectedDimension.value = selectedCollection.value.dimension
  }
}

// 加载知识问答默认配置
const loadQAConfigDefaults = async () => {
  loadingDefaults.value = true
  try {
    const res = await getQAConfigDefaults()
    if (res.success && res.data) {
      qaDefaults.value = res.data
      // 设置提示词配置
      promptConfig.value = {
        prompt_template_mode: 'system',
        prompt_template_id: res.data.prompt_template?.id
      }
      // 设置 LLM 配置
      // 修复：从根级别读取 llm_parameters，而不是从 llm_config.parameters
      llmConfig.value = {
        llm_provider: res.data.llm_config?.provider,
        llm_model: res.data.llm_config?.model_name,
        llm_parameters: res.data.llm_parameters || {}
      }
    }
  } catch (error) {
    console.error('加载默认配置失败:', error)
    toast.error('加载默认配置失败，请检查配置管理')
  } finally {
    loadingDefaults.value = false
  }
}

// 跳转到配置管理页面
const goToConfigPage = () => {
  router.push('/config/qa-defaults')
}

// 获取集合中存储的嵌入模型名称
const getStoredModelName = () => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (stored) {
    return stored.model_name || stored.model
  }
  return '-'
}

// 检查是否有存储的模型信息
const hasStoredModelInfo = () => {
  return !!selectedCollection.value?.embedding_models_used?.primary
}

// 检查当前选择的模型是否与存储的模型匹配
const isMatchingStoredModel = (model: any) => {
  const stored = selectedCollection.value?.embedding_models_used?.primary
  if (!stored) return false
  return model.provider === stored.provider && model.model_name === stored.model
}

const getResultScore = (result: any) => {
  if (result.rerank_score !== undefined) {
    return `Rerank相似度: ${(result.rerank_score * 100).toFixed(1)}%`
  }
  return `相似度: ${(result.score * 100).toFixed(1)}%`
}

/**
 * 格式化浮点数，去除不必要的末尾 0
 */
const formatFloat = (num: number): string => {
  const str = num.toString()
  if (str.includes('.')) {
    return str.replace(/\.?0+$/, '')
  }
  return str
}

/**
 * 格式化数字，添加千位分隔符
 */
const formatNumber = (num: string | number): string => {
  const n = typeof num === 'string' ? parseInt(num, 10) : num
  return n.toLocaleString('en-US')
}

/**
 * 判断结果是否来自 Rerank
 */
const isRerankResult = (results: any): boolean => {
  return results.results?.length > 0 && 'rerank_score' in results.results[0]
}

/**
 * 从检索结果中提取内容
 * 支持多种字段来源，确保不遗漏任何内容：
 * 1. content (标准字段)
 * 2. custom_fields.text (兼容旧数据)
 * 3. metadata.text (备选字段)
 */
const getResultContent = (result: any): string => {
  // 尝试 content 字段
  if (result.content && result.content.trim()) {
    return result.content
  }

  // 尝试 custom_fields.text
  if (result.custom_fields?.text && result.custom_fields.text.trim()) {
    return result.custom_fields.text
  }

  // 尝试 metadata.text
  if (result.metadata?.text && result.metadata.text.trim()) {
    return result.metadata.text
  }

  // 所有字段都为空
  return ''
}

// 处理回车键
const handleEnterKey = (event: KeyboardEvent) => {
  if (!event.shiftKey) {
    // Shift+Enter 换行，Enter 提问
    handleAsk()
  }
}

const handleAsk = async () => {
  if (!canAsk.value || isProcessing.value) return

  const questionText = question.value.trim()
  isProcessing.value = true

  // 添加问题到历史记录
  chatHistory.value.push({
    type: 'question',
    content: questionText
  })

  // 清空当前正在生成的内容
  currentReasoning.value = ''
  currentAnswer.value = ''
  searchResults.value = null
  qaStats.value = null
  showCurrentResults.value = false

  // 清空输入框
  question.value = ''

  const request = {
    // 知识库配置
    provider: selectedVectorDb.value!.provider,
    vector_db_name: selectedVectorDb.value!.vector_db_name,
    collection_name: selectedCollection.value!.name,
    // 问题
    question: questionText,
    // 检索配置
    embedding_provider: selectedEmbeddingModel.value!.provider,
    embedding_model: selectedEmbeddingModel.value!.model_name,
    dimension: selectedDimension.value ?? selectedCollection.value!.dimension,
    top_k: enableRerank.value ? topK.value : topK.value,
    threshold: threshold.value > 0 ? threshold.value : undefined,
    threshold_type: 'similarity',
    metric_type: selectedCollection.value!.metric_type,
    // Rerank 配置
    rerank_provider: enableRerank.value ? selectedRerankModel.value?.provider : undefined,
    rerank_model: enableRerank.value ? selectedRerankModel.value?.model_name : undefined,
    recall_top_k: enableRerank.value ? topK.value : undefined,
    rerank_top_n: enableRerank.value ? rerankTopN.value : undefined,
    rerank_threshold: enableRerank.value && rerankThreshold.value > 0 ? rerankThreshold.value : undefined,
    // 提示词配置
    ...promptConfig.value,
    // LLM 配置
    ...llmConfig.value
  }

  // 从 LLM 参数中获取 stream 设置，默认为 true
  const llmParameters = llmConfig.value?.llm_parameters || {}
  const enableStream = llmParameters.stream !== false

  try {
    if (enableStream) {
      // 流式模式
      for await (const chunk of documentQAStream(request)) {
        if (chunk.type === 'search_result') {
          searchResults.value = chunk.data
          scrollToBottom()
        } else if (chunk.type === 'reasoning_chunk') {
          // 思考过程
          currentReasoning.value += chunk.content || ''
          scrollToBottom()
        } else if (chunk.type === 'answer_chunk') {
          currentAnswer.value += chunk.content || ''
          scrollToBottom()
        } else if (chunk.type === 'done') {
          if (chunk.stats) {
            qaStats.value = chunk.stats
          }
          // 将思考过程和答案整合到一条消息中添加到历史记录
          const currentQ = chatHistory.value.findLast(m => m.type === 'question')
          if (currentQ) {
            chatHistory.value.push({
              type: 'answer',
              content: currentAnswer.value,
              question: currentQ.content,
              reasoningContent: currentReasoning.value || undefined,  // 将思考过程作为字段保存
              showReasoning: currentReasoning.value ? showReasoning.value : undefined,  // 如果有思考过程才设置展开状态
              searchResults: JSON.parse(JSON.stringify(searchResults.value)),  // 深拷贝检索结果
              qaStats: JSON.parse(JSON.stringify(qaStats.value))  // 深拷贝统计信息
            })
          }
          toast.success('知识问答完成！')
          scrollToBottom()
        } else if (chunk.type === 'error') {
          toast.error(chunk.error || '知识问答失败')
        }
      }
    } else {
      // 非流式模式
      const response = await documentQASearch(request)

      if (response.success && response.data) {
        searchResults.value = response.data.search_results
        currentAnswer.value = response.data.answer
        qaStats.value = response.data.stats

        // 将答案添加到历史记录（包含检索结果和统计信息）
        const currentQ = chatHistory.value.findLast(m => m.type === 'question')
        if (currentQ) {
          chatHistory.value.push({
            type: 'answer',
            content: currentAnswer.value,
            question: currentQ.content,
            searchResults: JSON.parse(JSON.stringify(searchResults.value)),  // 深拷贝检索结果
            qaStats: JSON.parse(JSON.stringify(qaStats.value))  // 深拷贝统计信息
          })
        }
        scrollToBottom()
        toast.success('知识问答完成！')
      } else {
        toast.error(response.message || '知识问答失败')
      }
    }
  } catch (error: any) {
    toast.error(error.message || '知识问答失败')
  } finally {
    isProcessing.value = false
  }
}

// 重置当前状态（保留兼容性）
const resetCurrentState = () => {
  chatHistory.value = []
  currentReasoning.value = ''
  currentAnswer.value = ''
  searchResults.value = null
  qaStats.value = null
  showCurrentResults.value = false
  question.value = ''
}

// 复制文本到剪贴板
const copyText = async (text: string) => {
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    toast.success('已复制到剪贴板')
  } catch (error) {
    toast.error('复制失败')
  }
}

// 复制答案到剪贴板（保留兼容性）
const copyAnswer = async () => {
  await copyText(currentAnswer.value)
}

// 渲染 Markdown
const renderMarkdown = (content: string) => {
  return marked(content || '')
}

// 折叠控制
const toggleCurrentResults = () => {
  showCurrentResults.value = !showCurrentResults.value
}

// 切换历史记录中检索结果的展开状态
const toggleHistoryResults = (msg: ChatMessage) => {
  msg.showResults = !(msg.showResults ?? false)
}

// 滚动到底部
const scrollToBottom = () => {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

// 加载数据
const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error(error.message || '加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
}

const loadCollections = async () => {
  if (!selectedVectorDb.value) return
  loadingCollections.value = true
  try {
    const res = await listCollections(selectedVectorDb.value.provider, selectedVectorDb.value.vector_db_name, 1, 100)
    if (res.success && res.data) {
      collections.value = res.data.items
    }
  } catch (error: any) {
    toast.error(error.message || '加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}

const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      embeddingModels.value = res.data.items.filter(model => model.is_enabled)
    }
  } catch (error: any) {
    toast.error(error.message || '加载嵌入模型失败')
  } finally {
    loadingEmbeddingModels.value = false
  }
}

const loadRerankModels = async () => {
  loadingRerankModels.value = true
  try {
    const res = await getRerankModels(1, 1000)
    if (res.success && res.data) {
      rerankModels.value = res.data.items.filter(m => m.is_enabled)
    }
  } catch (error: any) {
    toast.error(error.message || '加载 Rerank 模型失败')
  } finally {
    loadingRerankModels.value = false
  }
}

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

// 监听 Rerank 启用状态，更新滑块进度条
watch(enableRerank, async (enabled) => {
  if (enabled) {
    await nextTick()
    updateRangeProgress()
  }
})

// 监听 Top-K 变化，确保 Top-N 不超过 Top-K
watch(topK, (newTopK) => {
  if (enableRerank.value && rerankTopN.value > newTopK) {
    rerankTopN.value = newTopK
  }
})

// 监听滑块值变化，更新进度条
watch([topK, threshold, rerankTopN], () => {
  updateRangeProgress()
})

// 更新滑块进度条
const updateRangeProgress = () => {
  const ranges = document.querySelectorAll('input[type="range"]')
  ranges.forEach(range => {
    const isGreen = range.classList.contains('range-green')
    const isCyan = range.classList.contains('range-cyan')
    const updateProgress = () => {
      const min = parseFloat(range.min)
      const max = parseFloat(range.max)
      const val = parseFloat(range.value)
      const percentage = ((val - min) / (max - min)) * 100
      let color = '#3b82f6' // 默认蓝色
      if (isGreen) {
        color = '#10b981' // 绿色
      } else if (isCyan) {
        color = '#06b6d4' // 青色
      }
      range.style.setProperty('--progress', percentage + '%')
      range.style.setProperty('--progress-color', color)
    }
    updateProgress()
    range.addEventListener('input', updateProgress)
  })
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

  // 默认行为：1. 选择本地知识库
  deploymentType.value = 'local'

  // 等待下一帧，确保过滤后的向量数据库已更新
  await nextTick()

  // 2. 默认选择本地知识库中的第一个数据库
  const localVectorDbs = filteredVectorDbs.value
  if (localVectorDbs.length > 0) {
    selectedVectorDb.value = localVectorDbs[0]

    // 加载集合列表
    await loadCollections()

    // 等待集合列表加载完成
    await nextTick()

    // 3. 默认选择本地数据库中的第一个集合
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
})
</script>

<style scoped>
/* Tooltip 图标样式 */
.tooltip-icon {
  @apply inline-flex items-center justify-center cursor-pointer relative;
}

.tooltip-icon::before {
  content: attr(data-tooltip);
  @apply absolute left-full top-1/2 -translate-y-1/2 ml-2 px-3 py-2 bg-white text-gray-900 text-sm font-normal border border-gray-300 rounded-lg whitespace-normal opacity-0 invisible pointer-events-none transition-all duration-200 z-50 w-48;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

.tooltip-icon:hover::before {
  @apply opacity-100 visible;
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
  transition: transform 0.1s;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  transition: transform 0.1s;
}

input[type="range"]::-webkit-slider-thumb:hover {
  transform: scale(1.1);
}

input[type="range"]::-moz-range-thumb:hover {
  transform: scale(1.1);
}

/* 滑块轨道进度条 */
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

/* 青色滑块 */
input[type="range"].range-cyan {
  accent-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-webkit-slider-thumb {
  border-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-moz-range-thumb {
  border-color: #06b6d4 !important;
}

/* 绿色滑块 (Rerank) */
input[type="range"].range-green {
  accent-color: #10b981 !important;
}

input[type="range"].range-green::-webkit-slider-thumb {
  border-color: #10b981 !important;
}

input[type="range"].range-green::-moz-range-thumb {
  border-color: #10b981 !important;
}

/* 对话消息样式 - prose 类用于 Markdown 内容 */
.prose {
  max-width: none;
}

.prose :deep(p) {
  margin-top: 0.25em;
  margin-bottom: 0.25em;
}

.prose :deep(p:last-child) {
  margin-bottom: 0;
}

.prose :deep(h1),
.prose :deep(h2),
.prose :deep(h3),
.prose :deep(h4),
.prose :deep(h5),
.prose :deep(h6) {
  margin-top: 0.5em;
  margin-bottom: 0.25em;
  font-weight: 600;
}

.prose :deep(h1) { font-size: 1.25em; }
.prose :deep(h2) { font-size: 1.125em; }
.prose :deep(h3) { font-size: 1em; }

.prose :deep(ul),
.prose :deep(ol) {
  margin-top: 0.25em;
  margin-bottom: 0.25em;
  padding-left: 1.25em;
}

.prose :deep(li) {
  margin-top: 0.125em;
  margin-bottom: 0.125em;
}

.prose :deep(code) {
  background-color: rgba(0, 0, 0, 0.05);
  padding: 0.125em 0.25em;
  border-radius: 0.25em;
  font-size: 0.875em;
}

.prose :deep(pre) {
  background-color: #1f2937;
  color: #f9fafb;
  padding: 0.75em;
  border-radius: 0.375em;
  overflow-x: auto;
  margin: 0.5em 0;
}

.prose :deep(pre code) {
  background-color: transparent;
  color: inherit;
  padding: 0;
}

.prose :deep(blockquote) {
  border-left: 3px solid #e5e7eb;
  padding-left: 0.75em;
  color: #6b7280;
  font-style: italic;
  margin: 0.5em 0;
}

.prose :deep(a) {
  color: #4f46e5;
  text-decoration: underline;
}

.prose :deep(a:hover) {
  color: #4338ca;
}

.prose :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0.5em 0;
  font-size: 0.875em;
}

.prose :deep(th),
.prose :deep(td) {
  border: 1px solid #e5e7eb;
  padding: 0.375em 0.5em;
}

.prose :deep(th) {
  background-color: #f9fafb;
  font-weight: 600;
}
</style>
