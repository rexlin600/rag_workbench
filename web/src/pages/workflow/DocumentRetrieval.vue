<template>
  <div class="h-full bg-white rounded-lg overflow-hidden border border-gray-200 page-fade-in">
    <div class="h-full flex min-h-0">
      <!-- 会话列表 -->
      <aside v-show="showSessionSidebar" class="w-64 flex-col border-r border-gray-200 bg-white">
        <div class="h-14 px-4 flex items-center justify-between border-b border-gray-100">
          <span class="text-sm font-semibold text-gray-800">会话</span>
          <button
            class="text-xs px-2 py-1 rounded-md bg-gray-900 text-white hover:bg-gray-800 transition-colors"
            @click="startNewSession"
          >
            新建
          </button>
        </div>
        <div class="flex-1 overflow-y-auto px-3 py-3 space-y-2" @click="closeSessionMenu" @scroll="closeSessionMenu">
          <div v-if="sessionsLoading" class="space-y-2">
            <div v-for="i in 6" :key="i" class="session-skeleton">
              <div class="session-skeleton-line w-[70%]"></div>
              <div class="session-skeleton-line w-[45%]"></div>
            </div>
          </div>
          <TransitionGroup name="session" tag="div" class="space-y-2">
            <div
              v-for="session in sessions"
              :key="session.id"
              class="session-item"
              :class="session.id === selectedSessionId ? 'session-item-active' : ''"
            >
              <div class="session-row">
                <button class="session-title" :title="session.title" @click="selectSession(session.id)">
                  <span class="session-title-text">{{ session.title }}</span>
                  <span class="session-preview">{{ getSessionPreview(session) }}</span>
                </button>
                <button
                  class="session-menu-button"
                  title="更多"
                  @click.stop="toggleSessionMenu(session.id, $event)"
                >
                  <span class="session-menu-dots">...</span>
                </button>
              </div>
              <teleport to="body">
                <div
                  v-if="openSessionMenuId === session.id"
                  class="session-menu session-menu-fixed"
                  :style="{ top: `${openSessionMenuPos.top}px`, left: `${openSessionMenuPos.left}px` }"
                  @click.stop
                >
                  <button class="session-menu-item" @click.stop="openRename(session)">
                    重命名
                  </button>
                  <button class="session-menu-item danger" @click.stop="confirmDeleteSession(session)">
                    删除
                  </button>
                </div>
              </teleport>
            </div>
          </TransitionGroup>
          <div v-if="!sessionsLoading && sessions.length === 0" class="session-empty">
            暂无会话，点击“新建”开始对话
          </div>
        </div>
      </aside>

      <!-- 右侧对话区域 -->
      <div class="flex-1 min-w-0 flex flex-col min-h-0">
        <!-- 顶部配置栏 -->
        <div class="flex-shrink-0 border-b border-gray-200 bg-white">
      <!-- 配置摘要行 -->
      <div class="flex items-center justify-between px-4 py-2.5 border-b border-gray-100 bg-gray-50">
        <div class="flex items-center gap-2 flex-1 min-w-0">
          <button
            class="p-1.5 rounded-lg hover:bg-gray-200 transition-colors"
            title="显示/隐藏会话列表"
            @click="showSessionSidebar = !showSessionSidebar"
          >
            <svg class="w-5 h-5 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          <svg class="w-5 h-5 text-indigo-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
          </svg>
          <span class="text-sm font-medium text-gray-700 flex-shrink-0">知识库配置</span>

          <!-- 配置状态 -->
          <span
            class="text-xs font-semibold flex-shrink-0 px-2 py-1 rounded-full border"
            :class="configStatusBadgeClass"
          >
            {{ configStatusLabel }}
          </span>

          <!-- 配置信息标签（已配置时显示） -->
          <template v-if="selectedCollection">
            <div class="w-px h-4 bg-gray-300 flex-shrink-0"></div>
            <div class="flex items-center gap-1.5 text-xs flex-wrap flex-1">
              <span class="px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded font-medium whitespace-nowrap">{{ selectedCollection.dimension }}D</span>
              <span class="px-2 py-0.5 bg-green-50 text-green-700 rounded font-medium uppercase whitespace-nowrap">{{ selectedCollection.metric_type || '-' }}</span>
              <span v-if="selectedEmbeddingModel" class="px-2 py-0.5 bg-blue-50 text-blue-700 rounded font-medium whitespace-nowrap truncate max-w-[150px]" :title="`${selectedEmbeddingModel.provider_display_name} - ${selectedEmbeddingModel.model_display_name}`">
                {{ selectedEmbeddingModel.provider_display_name }} - {{ selectedEmbeddingModel.model_display_name }}
              </span>
              <span
                v-if="configSourceLabel"
                class="px-2 py-0.5 rounded font-medium whitespace-nowrap"
                :class="configSourceTagClass"
              >
                {{ configSourceLabel }}
              </span>
              <template v-if="qaDefaults">
                <span class="px-2 py-0.5 bg-purple-50 text-purple-700 rounded font-medium whitespace-nowrap truncate max-w-[120px]" :title="qaDefaults.prompt_template?.template_name">{{ qaDefaults.prompt_template?.template_name || '默认提示词' }}</span>
                <span class="px-2 py-0.5 bg-orange-50 text-orange-700 rounded font-medium whitespace-nowrap truncate max-w-[100px]" :title="qaDefaults.llm_config?.model_display_name">{{ qaDefaults.llm_config?.model_display_name || '默认 LLM' }}</span>
                <span class="px-2 py-0.5 bg-gray-100 text-gray-700 rounded font-medium whitespace-nowrap">N={{ retrieveN }}, K={{ topK }}</span>
              </template>
            </div>
          </template>
        </div>

        <!-- 右侧按钮组 -->
        <div class="flex items-center gap-2 flex-shrink-0">
          <button
            v-if="qaDefaults"
            @click="goToConfigPage"
            class="text-xs text-indigo-600 hover:text-indigo-700 flex items-center gap-1 px-2 py-1 rounded hover:bg-indigo-50 transition-colors"
          >
            配置管理
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
            </svg>
          </button>
          <button
            @click="showConfig = !showConfig"
            class="p-1.5 rounded-lg hover:bg-gray-200 transition-colors"
            :title="showConfig ? '收起高级设置' : '展开高级设置'"
          >
            <svg
              :class="showConfig ? 'rotate-180' : ''"
              class="w-5 h-5 text-gray-500 transition-transform"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </button>
        </div>
      </div>
    </div>

    <!-- 配置内容区域（可折叠） -->
    <div v-show="showConfig" class="flex-shrink-0 p-3 bg-white">
      <div class="flex items-center gap-2 flex-wrap">
          <!-- 部署类型 -->
          <div class="flex gap-1.5 shrink-0">
            <button
              v-for="type in deploymentTypes"
              :key="type.value"
              @click="setDeploymentType(type.value)"
              :class="[
                'px-3 py-1.5 text-xs font-medium rounded-lg border transition-all whitespace-nowrap shadow-sm',
                !isAuthenticated ? 'opacity-50 cursor-not-allowed' : '',
                deploymentType === type.value
                  ? 'bg-indigo-600 text-white border-indigo-600 shadow-indigo-200'
                  : 'bg-white text-gray-700 border-gray-300 hover:border-indigo-300 hover:bg-indigo-50'
              ]"
              :disabled="!isAuthenticated"
            >
              {{ type.label }}
            </button>
          </div>

          <div class="w-px h-6 bg-gray-200 shrink-0"></div>

          <!-- 向量数据库 -->
          <select
            v-model="selectedVectorDb"
            class="px-2.5 py-1.5 text-xs border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400 min-w-[140px] transition-all shadow-sm"
            @change="handleVectorDbChange"
            :disabled="!isAuthenticated || !deploymentType || loadingVectorDbs"
          >
            <option :value="null">{{ deploymentType ? '选择数据库' : '先选类型' }}</option>
            <option v-for="db in filteredVectorDbs" :key="db.id" :value="db">
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>

          <!-- 集合选择 -->
          <select
            v-model="selectedCollection"
            class="px-2.5 py-1.5 text-xs border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400 min-w-[120px] transition-all shadow-sm"
            @change="handleCollectionChange"
            :disabled="!isAuthenticated || !selectedVectorDb || loadingCollections"
          >
            <option :value="null">{{ selectedVectorDb ? '选择集合' : '先选数据库' }}</option>
            <option v-for="collection in collections" :key="collection.name" :value="collection">
              {{ collection.name }} ({{ collection.dimension }}D)
            </option>
          </select>

          <!-- 嵌入模型 -->
          <select
            v-model="selectedEmbeddingModel"
            class="px-2.5 py-1.5 text-xs border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400 min-w-[140px] transition-all shadow-sm"
            :disabled="!isAuthenticated || !selectedCollection || loadingEmbeddingModels"
            @change="handleEmbeddingModelChange"
          >
            <option :value="null">选择嵌入模型</option>
            <option v-for="model in filteredEmbeddingModels" :key="model.id" :value="model">
              {{ model.provider_display_name }} - {{ model.model_display_name }}
            </option>
          </select>
        </div>
      </div>

      <!-- 聊天内容区域（可滚动） -->
      <div class="flex-1 min-w-0 relative min-h-0 flex flex-col">
        <div
          v-if="configStatusMessage"
          class="mx-4 mt-3 rounded-xl border px-3 py-2 flex items-center justify-between gap-3"
          :class="configStatusMessageClass"
        >
          <div class="min-w-0 flex items-center gap-2">
            <span class="inline-flex w-2 h-2 rounded-full bg-current opacity-70 shrink-0"></span>
            <p class="text-xs font-medium truncate">{{ compactConfigStatusMessage }}</p>
          </div>
          <button
            v-if="!showConfig"
            class="shrink-0 text-xs font-medium px-2.5 py-1 rounded-lg border border-current/15 hover:bg-white/50 transition-colors"
            @click="showConfig = true"
          >
            调整配置
          </button>
        </div>

        <!-- 空状态提示 -->
        <div v-if="chatHistory.length === 0 && !isProcessing" class="flex flex-col items-center justify-center h-full min-h-[300px] text-gray-400">
          <div class="w-20 h-20 mb-5 rounded-2xl bg-gradient-to-br from-indigo-100 to-purple-100 flex items-center justify-center">
            <svg class="w-10 h-10 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            </svg>
          </div>
          <p class="text-lg font-medium text-gray-600">{{ emptyStateTitle }}</p>
          <p class="text-sm mt-2 text-gray-400">{{ emptyStateDescription }}</p>
          <button
            v-if="!isAuthenticated"
            class="mt-5 px-5 py-2 rounded-full bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-colors"
            @click="goLogin"
          >
            登录后开始
          </button>
          <button
            v-else-if="!canAsk && !showConfig"
            class="mt-5 px-5 py-2 rounded-full bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-colors"
            @click="showConfig = true"
          >
            选择知识库
          </button>
        </div>

        <DynamicScroller
          v-else
          class="flex-1 min-h-0 overflow-y-auto overflow-x-hidden p-4 bg-gray-50"
          ref="chatContainer"
          :items="scrollerItems"
          key-field="_key"
          :min-item-size="40"
          @scroll="handleChatScroll"
        >
          <template #default="{ item, active }">
            <DynamicScrollerItem
              :item="item"
              :active="active"
              :size-dependencies="getItemSizeDependencies(item)"
            >
              <div class="py-2">
                <DocumentRetrievalLoadingItem v-if="item.type === 'loading'" />

                <DocumentRetrievalQuestionItem
                  v-else-if="item.type === 'question'"
                  :item="item"
                  :is-highlighted="item.id === highlightedQuestionId || item._key === highlightedQuestionKey"
                  :on-retry="retrySaveMessage"
                />

                <DocumentRetrievalAnswerItem
                  v-else-if="item.type === 'answer'"
                  :item="item"
                  :highlighted-doc-index="highlightedDocIndex ?? 0"
                  :on-toggle-history-results="toggleHistoryResults"
                  :on-toggle-reasoning="toggleAnswerReasoning"
                  :get-result-content="getResultContent"
                  :is-rerank-result="isRerankResult"
                  :format-float="formatFloat"
                  :format-number="formatNumber"
                  :on-citation-click="handleCitationClick"
                  :on-toggle-feedback="toggleAnswerFeedback"
                  :on-copy="copyText"
                  :on-regenerate="regenerateAnswer"
                  :on-result-click="openResultDetail"
                  :on-retry="retrySaveMessage"
                />

                <DocumentRetrievalStreamItem
                  v-else-if="item.type === 'stream'"
                  :current-stream-search-results="currentStreamSearchResults"
                  :show-current-stream-results="showCurrentStreamResults"
                  :on-toggle-stream-results="toggleCurrentStreamResults"
                  :highlighted-doc-index="highlightedDocIndex ?? 0"
                  :get-result-content="getResultContent"
                  :is-rerank-result="isRerankResult"
                  :format-float="formatFloat"
                  :current-stream-reasoning="currentStreamReasoning"
                  :format-number="formatNumber"
                  :current-stream-answer="currentStreamAnswer"
                  :current-stream-answer-html="currentStreamAnswerHtml"
                  :on-citation-click="handleCitationClick"
                  :on-result-click="openResultDetail"
                />
              </div>
            </DynamicScrollerItem>
          </template>
        </DynamicScroller>

        <div
          v-if="questionNavItems.length > 0"
          class="context-nav"
          aria-label="上下文导航"
          @mouseenter="ensureQuestionIndexLoaded"
          @focusin="ensureQuestionIndexLoaded"
        >
          <div class="context-nav-tab">
            <span class="context-nav-tab-line"></span>
            <span class="context-nav-tab-line"></span>
            <span class="context-nav-tab-line"></span>
          </div>
          <div class="context-nav-panel">
            <div class="context-nav-list" @scroll="handleQuestionNavScroll">
              <button
                v-for="nav in questionNavItems"
                :key="nav.key"
                class="context-nav-item"
                :class="{ active: nav.id === activeQuestionId }"
                @click="navigateToQuestion(nav)"
                :title="nav.content"
              >
                <span class="context-nav-text">{{ nav.display }}</span>
              </button>
              <button
                v-if="questionIndexHasMore && !questionIndexLoading"
                class="context-nav-load"
                @click="loadMoreQuestionIndex"
              >
                加载更多
              </button>
              <div v-else-if="questionIndexLoading" class="context-nav-loading">加载中...</div>
            </div>
          </div>
        </div>

        <div v-if="pendingQuestion && !isProcessing" class="mx-4 mb-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700 flex items-center justify-between gap-2">
          <span>{{ pendingBannerText }}</span>
          <div class="flex items-center gap-2">
            <button class="px-2 py-1 rounded-md bg-amber-600 text-white hover:bg-amber-700" @click="resumePendingQuestion">
              继续生成
            </button>
            <button class="px-2 py-1 rounded-md bg-white text-amber-700 border border-amber-300 hover:bg-amber-100" @click="regeneratePendingQuestion">
              重新生成
            </button>
          </div>
        </div>

        <button
          v-if="showScrollToBottom"
          class="scroll-to-bottom"
          @click="scrollToBottom"
          title="滚动到最新"
        >
          ↓
        </button>
      </div>

        <!-- 底部输入框区域 -->
        <div class="flex-shrink-0 p-4 bg-gray-50">
          <div class="max-w-4xl mx-auto">
            <div class="relative flex items-end gap-2 bg-white border border-gray-200 focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-100 rounded-2xl p-2 shadow-lg transition-all duration-200">
              <!-- 附件按钮（预留位置） -->
              <button class="flex-shrink-0 p-2.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-2xl transition-all disabled:opacity-40 disabled:cursor-not-allowed" title="添加附件" disabled>
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" />
                </svg>
              </button>

              <!-- 输入框 -->
              <textarea
                v-model="question"
                ref="textareaRef"
                rows="1"
                :maxlength="MAX_INPUT_LENGTH"
                :placeholder="inputPlaceholder"
                class="flex-1 min-w-0 bg-transparent border-none focus:outline-none focus:ring-0 text-gray-800 text-sm leading-relaxed resize-none overflow-hidden py-2.5 max-h-[200px] placeholder:text-gray-400 disabled:text-gray-400 transition-all"
                :disabled="!canUse || isProcessing"
                @input="autoResizeTextarea"
                @keydown.enter.prevent="handleEnterKey"
                style="field-sizing: content;"
              ></textarea>

              <!-- 字符计数（有输入时显示） -->
              <span v-if="question.length > 0" class="flex-shrink-0 text-xs text-gray-400 pb-2.5 px-1 select-none">
                {{ question.length }}/{{ MAX_INPUT_LENGTH }}
              </span>

              <!-- 发送按钮 -->
              <button
                @click="handlePrimaryAction"
                :disabled="primaryActionDisabled"
                class="flex-shrink-0 p-2.5 text-white rounded-2xl transition-all duration-200 disabled:opacity-40 disabled:cursor-not-allowed"
                :class="isProcessing ? 'bg-slate-900 hover:bg-slate-800 disabled:hover:bg-slate-900' : 'bg-indigo-600 hover:bg-indigo-700 disabled:hover:bg-indigo-600'"
                :title="isProcessing ? '停止生成' : '发送问题'"
              >
                <svg v-if="!isProcessing" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 12h14M12 5l7 7-7 7" />
                </svg>
                <svg v-else class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <rect x="6" y="6" width="12" height="12" rx="2"></rect>
                </svg>
              </button>
            </div>

            <!-- 提示文本 -->
            <div v-if="!isAuthenticated" class="mt-2 text-center text-xs text-gray-500">
              需要登录后才能使用知识问答。
              <button class="ml-1 text-indigo-600 hover:text-indigo-700 font-medium" @click="goLogin">去登录</button>
            </div>
            <div v-else-if="!canAsk" class="mt-2 text-center text-xs text-gray-400">
              {{ loadingConfigHint }}
            </div>
          </div>
        </div>

        <!-- 知识来源详情弹窗 -->
        <Transition
          enter-active-class="transition duration-200 ease-out"
          enter-from-class="opacity-0"
          enter-to-class="opacity-100"
          leave-active-class="transition duration-150 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0"
        >
          <div v-if="showDocModal" class="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm" @click.self="showDocModal = false">
            <Transition
              enter-active-class="transition duration-300 ease-out"
              enter-from-class="opacity-0 scale-95 translate-y-4"
              enter-to-class="opacity-100 scale-100 translate-y-0"
              leave-active-class="transition duration-200 ease-in"
              leave-from-class="opacity-100 scale-100 translate-y-0"
              leave-to-class="opacity-0 scale-95 translate-y-4"
            >
              <div class="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden border border-gray-200">
            <!-- 弹窗头部 -->
            <div class="flex items-center justify-between px-6 py-4 border-b border-gray-100 bg-gray-50/50">
              <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded-xl bg-indigo-100 flex items-center justify-center text-indigo-600">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </div>
                <div>
                  <h3 class="text-base font-bold text-gray-900">知识来源详情</h3>
                  <div class="flex items-center gap-2 mt-0.5">
                    <span class="text-xs font-mono text-gray-500">ID: #{{ selectedDocForModal?.id }}</span>
                    <span v-if="selectedDocForModal?.score !== undefined" class="text-[10px] px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600 font-bold border border-indigo-100">
                      Score: {{ formatFloat(selectedDocForModal.score) }}
                    </span>
                  </div>
                </div>
              </div>
              <button @click="showDocModal = false" class="p-2 hover:bg-gray-200 rounded-xl transition-colors text-gray-400 hover:text-gray-600">
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            <!-- 弹窗主体内容 -->
            <div class="flex-1 overflow-y-auto p-6">
              <div class="bg-gray-50 rounded-xl p-5 border border-gray-100">
                <div class="prose prose-sm max-w-none text-gray-700 leading-relaxed whitespace-pre-wrap">
                  {{ getResultContent(selectedDocForModal) }}
                </div>
              </div>
              
              <!-- 元数据展示（如果有） -->
              <div v-if="selectedDocForModal?.metadata" class="mt-6">
                <h4 class="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3 px-1">元数据信息</h4>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div v-for="(val, key) in selectedDocForModal.metadata" :key="key" class="p-3 bg-white border border-gray-100 rounded-lg">
                    <div class="text-[10px] text-gray-400 font-medium uppercase mb-1">{{ key }}</div>
                    <div class="text-xs text-gray-700 break-all">{{ val }}</div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 弹窗底部 -->
            <div class="px-6 py-4 bg-gray-50 border-t border-gray-100 flex justify-end">
              <button @click="showDocModal = false" class="px-6 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-xl transition-all shadow-md shadow-indigo-100">
                完成阅读
              </button>
            </div>
              </div>
            </Transition>
          </div>
        </Transition>

        <!-- 重命名对话弹窗 -->
        <Transition
          enter-active-class="transition duration-200 ease-out"
          enter-from-class="opacity-0"
          enter-to-class="opacity-100"
          leave-active-class="transition duration-150 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0"
        >
          <div
            v-if="isRenameModalOpen"
            class="fixed inset-0 z-[120] flex items-center justify-center bg-black/40 px-4"
            @click.self="closeRename"
          >
            <Transition
              enter-active-class="transition duration-200 ease-out"
              enter-from-class="opacity-0 scale-95 translate-y-3"
              enter-to-class="opacity-100 scale-100 translate-y-0"
              leave-active-class="transition duration-150 ease-in"
              leave-from-class="opacity-100 scale-100 translate-y-0"
              leave-to-class="opacity-0 scale-95 translate-y-3"
            >
              <div class="w-full max-w-sm rounded-2xl bg-white shadow-2xl border border-gray-200">
                <div class="px-5 py-4 border-b border-gray-100">
                  <h3 class="text-sm font-semibold text-gray-900">重命名对话</h3>
                  <p class="text-xs text-gray-500 mt-1">修改后将同步到会话列表</p>
                </div>
                <div class="px-5 py-4">
                  <input
                    v-model="renameTitle"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-200 focus:border-indigo-300"
                    placeholder="请输入新标题"
                  />
                </div>
                <div class="px-5 py-4 border-t border-gray-100 flex justify-end gap-2">
                  <button
                    class="px-3 py-1.5 rounded-lg text-sm text-gray-600 hover:bg-gray-50"
                    @click="closeRename"
                  >
                    取消
                  </button>
                  <button
                    class="px-3 py-1.5 rounded-lg text-sm text-white bg-gray-900 hover:bg-gray-800"
                    @click="submitRename"
                  >
                    保存
                  </button>
                </div>
              </div>
            </Transition>
          </div>
        </Transition>
      </div>
    </div>
  </div>
  </template>

<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import {
  appendMessage,
  createSession,
  deleteSession,
  getMessageRetrievalDetails,
  listQuestions,
  listMessages,
  listSessions,
  updateSession,
  type ChatSessionInfo,
  type MessageInfo
} from '@/services/chatApi'
import { listCollections, type CollectionInfo } from '@/services/collectionApi'
import { documentQASearch, documentQAStream } from '@/services/documentQAApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/embeddingModelApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/qaConfigApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/vectorDatabaseApi'
import DocumentRetrievalAnswerItem from '@/components/workflow/DocumentRetrievalAnswerItem.vue'
import DocumentRetrievalLoadingItem from '@/components/workflow/DocumentRetrievalLoadingItem.vue'
import DocumentRetrievalQuestionItem from '@/components/workflow/DocumentRetrievalQuestionItem.vue'
import DocumentRetrievalStreamItem from '@/components/workflow/DocumentRetrievalStreamItem.vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { DynamicScroller, DynamicScrollerItem } from 'vue-virtual-scroller'
import 'vue-virtual-scroller/dist/vue-virtual-scroller.css'

const toast = useToast()
const router = useRouter()

// 配置面板折叠状态
const showConfig = ref(false)

type ConfigSource = 'session_restored' | 'auto_default' | 'manual_selected' | 'unconfigured'

// 输入框配置
const MAX_INPUT_LENGTH = 200

const isAuthenticated = ref(!!localStorage.getItem('access_token'))

const refreshAuthState = () => {
  isAuthenticated.value = !!localStorage.getItem('access_token')
}

const SELECTED_SESSION_STORAGE_KEY = 'document_retrieval_selected_session_id'
const LAST_QUESTION_CACHE_KEY = 'document_retrieval_last_question'
const PENDING_QUESTION_KEY = 'document_retrieval_pending_question'

type CachedQuestion = {
  sessionId: number
  content: string
  createdAt: number
}

type PendingQuestion = {
  sessionId: number
  content: string
  createdAt: number
}

const restoreSelectedSessionId = () => {
  const raw = localStorage.getItem(SELECTED_SESSION_STORAGE_KEY)
  if (!raw) return
  const parsed = Number(raw)
  if (!Number.isNaN(parsed) && parsed > 0) {
    selectedSessionId.value = parsed
  }
}

const persistSelectedSessionId = (sessionId: number | null) => {
  if (!sessionId) {
    localStorage.removeItem(SELECTED_SESSION_STORAGE_KEY)
    return
  }
  localStorage.setItem(SELECTED_SESSION_STORAGE_KEY, String(sessionId))
}

const saveLastQuestionCache = (sessionId: number, content: string) => {
  const payload: CachedQuestion = {
    sessionId,
    content,
    createdAt: Date.now()
  }
  localStorage.setItem(LAST_QUESTION_CACHE_KEY, JSON.stringify(payload))
}

const readLastQuestionCache = (): CachedQuestion | null => {
  const raw = localStorage.getItem(LAST_QUESTION_CACHE_KEY)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as CachedQuestion
    if (!parsed || typeof parsed.sessionId !== 'number' || typeof parsed.content !== 'string') {
      return null
    }
    return parsed
  } catch {
    return null
  }
}

const clearLastQuestionCache = () => {
  localStorage.removeItem(LAST_QUESTION_CACHE_KEY)
}

const savePendingQuestion = (sessionId: number, content: string) => {
  const payload: PendingQuestion = {
    sessionId,
    content,
    createdAt: Date.now()
  }
  localStorage.setItem(PENDING_QUESTION_KEY, JSON.stringify(payload))
}

const readPendingQuestion = (): PendingQuestion | null => {
  const raw = localStorage.getItem(PENDING_QUESTION_KEY)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as PendingQuestion
    if (!parsed || typeof parsed.sessionId !== 'number' || typeof parsed.content !== 'string') {
      return null
    }
    return parsed
  } catch {
    return null
  }
}

const clearPendingQuestion = () => {
  localStorage.removeItem(PENDING_QUESTION_KEY)
}

// 自动调整文本框高度
const autoResizeTextarea = (event: Event) => {
  const target = event.target as HTMLTextAreaElement
  // 重置高度到自动
  target.style.height = 'auto'
  // 使用 field-sizing 或 scrollHeight 来设置高度
  const newHeight = Math.min(target.scrollHeight, 200) // 最大高度 200px
  target.style.height = newHeight + 'px'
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
const initializingKnowledgeConfig = ref(false)
const isApplyingAutoConfig = ref(false)
const configSource = ref<ConfigSource>('unconfigured')
const configStatusNotice = ref('')

// 从默认配置加载的检索参数
const retrieveN = ref(100)
const topK = ref(10)
const similarityThreshold = ref(0.0)

// Rerank 参数（从默认配置加载）
const rerankModel = ref<any>(null)
const rerankTopN = ref(5)
const rerankThreshold = ref(0.0)

// 提示词和 LLM 配置（从全局默认配置加载）
const promptConfig = ref<any>({ prompt_template_mode: 'system' })
const llmConfig = ref<any>({})
const qaDefaults = ref<QAConfigDefaults | null>(null)
const loadingDefaults = ref(false)

// 问题输入
const question = ref('')

// 对话历史
interface ChatMessage {
  type: 'question' | 'answer' | 'reasoning' | 'loading' | 'stream'
  content: string
  id?: number
  client_message_id?: string
  _key: string
  _listIndex?: number
  status?: 'ok' | 'failed'
  feedback?: 'up' | 'down' | null
  question?: string
  showReasoning?: boolean
  showResults?: boolean
  reasoningContent?: string
  html?: string
  searchResults?: any
  qaStats?: any
  loadingResults?: boolean
}
const chatHistory = ref<ChatMessage[]>([])
const searchResults = ref<any>(null)
const isProcessing = ref(false)
const currentStreamAnswer = ref('')
const currentStreamAnswerHtml = ref('')
const currentStreamReasoning = ref('')
const currentStreamSearchResults = ref<any>(null)
const showCurrentStreamResults = ref(false)
const toggleCurrentStreamResults = () => {
  showCurrentStreamResults.value = !showCurrentStreamResults.value
}
const pendingQuestion = ref<PendingQuestion | null>(null)
const lastAbortReason = ref<string | null>(null)
let lastQuestionText: string | null = null
let lastRequestPayload: any = null
const fullSearchResultsCache = new Map<string, any>()
const retrievalDetailsCache = new Map<number, Array<Record<string, any>>>()

// UI 状态

// 会话列表（占位，后续接入真实会话 API）
interface SessionItem {
  id: number
  title: string
  summary?: string | null
  metadata?: Record<string, any>
  updated_at: string
}
const sessions = ref<SessionItem[]>([])
const selectedSessionId = ref<number | null>(null)
const sessionsLoading = ref(false)
let sessionsLoadingTimer: ReturnType<typeof setTimeout> | null = null
const showSessionSidebar = ref(true)
const isRenameModalOpen = ref(false)
const renameTargetId = ref<number | null>(null)
const renameTitle = ref('')
const openSessionMenuId = ref<number | null>(null)
const openSessionMenuPos = ref({ top: 0, left: 0 })

// 组件引用
const textareaRef = ref<HTMLTextAreaElement>()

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

const knowledgeConfigLoading = computed(() => (
  initializingKnowledgeConfig.value ||
  loadingVectorDbs.value ||
  loadingCollections.value ||
  loadingEmbeddingModels.value ||
  loadingDefaults.value
))

// 检查配置是否完成（用于输入框是否可用）
const canAsk = computed(() => {
  return !!(
    selectedVectorDb.value &&
    selectedCollection.value &&
    selectedEmbeddingModel.value &&
    selectedDimension.value
  )
})

const canUse = computed(() => {
  return isAuthenticated.value && canAsk.value
})

// 检查是否可以提交问题（用于发送按钮）
const canSubmit = computed(() => {
  return canUse.value && question.value.trim().length > 0
})

const primaryActionDisabled = computed(() => {
  if (isProcessing.value) return false
  return !canSubmit.value
})

const configSourceLabel = computed(() => {
  switch (configSource.value) {
    case 'session_restored':
      return '已恢复会话配置'
    case 'auto_default':
      return '默认知识库'
    case 'manual_selected':
      return '手动选择'
    default:
      return ''
  }
})

const configSourceTagClass = computed(() => {
  switch (configSource.value) {
    case 'session_restored':
      return 'bg-emerald-50 text-emerald-700'
    case 'auto_default':
      return 'bg-sky-50 text-sky-700'
    case 'manual_selected':
      return 'bg-amber-50 text-amber-700'
    default:
      return 'bg-gray-100 text-gray-600'
  }
})

const configStatusLabel = computed(() => {
  if (!isAuthenticated.value) return '登录后可用'
  if (knowledgeConfigLoading.value) return '正在准备'
  if (canAsk.value) return '可直接提问'
  return '需要手动配置'
})

const configStatusBadgeClass = computed(() => {
  if (!isAuthenticated.value) return 'border-slate-200 bg-slate-100 text-slate-600'
  if (knowledgeConfigLoading.value) return 'border-indigo-200 bg-indigo-50 text-indigo-700'
  if (canAsk.value) return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  return 'border-amber-200 bg-amber-50 text-amber-700'
})

const configStatusMessage = computed(() => {
  if (!isAuthenticated.value) return '登录后会自动恢复会话配置，或为你选择默认知识库。'
  if (configStatusNotice.value) return configStatusNotice.value
  if (knowledgeConfigLoading.value) return '系统正在恢复会话配置并准备可用的知识库。'
  if (canAsk.value) return '当前配置已生效，可以直接提问。你也可以展开高级设置切换知识库。'
  return '未找到可直接使用的知识库，请展开高级设置手动选择。'
})

const compactConfigStatusMessage = computed(() => {
  if (!isAuthenticated.value) return '登录后会自动恢复会话和知识库配置。'
  if (knowledgeConfigLoading.value) return '正在准备知识库配置...'
  if (configSource.value === 'session_restored') return '已恢复当前会话的知识库配置，可直接提问。'
  if (configSource.value === 'auto_default') return '已自动选择默认知识库，可直接提问。'
  if (configSource.value === 'manual_selected') return '当前使用手动选择的知识库配置。'
  if (canAsk.value) return '知识库配置已就绪，可直接提问。'
  return '当前没有可直接使用的知识库，请手动调整配置。'
})

const configStatusMessageClass = computed(() => {
  if (!isAuthenticated.value) return 'border-slate-200 bg-slate-50 text-slate-700'
  if (knowledgeConfigLoading.value) return 'border-indigo-100 bg-indigo-50/80 text-indigo-700'
  if (canAsk.value) return 'border-emerald-100 bg-emerald-50/80 text-emerald-700'
  return 'border-amber-100 bg-amber-50/80 text-amber-700'
})

const emptyStateTitle = computed(() => {
  if (!isAuthenticated.value) return '登录后开始知识问答'
  if (knowledgeConfigLoading.value) return '正在为你准备知识库'
  if (canAsk.value) return '直接开始提问'
  return '先完成知识库配置'
})

const emptyStateDescription = computed(() => {
  if (!isAuthenticated.value) return '登录后会自动恢复你的会话和知识库配置。'
  if (knowledgeConfigLoading.value) return '系统正在恢复当前会话配置或自动选择默认知识库。'
  if (canAsk.value) return '当前知识库已就绪，在下方输入问题即可开始对话。'
  return '展开高级设置，选择知识库后即可开始提问。'
})

const inputPlaceholder = computed(() => {
  if (!isAuthenticated.value) return '登录后开始提问'
  if (knowledgeConfigLoading.value) return '正在准备知识库...'
  if (!canAsk.value) return '请先完成知识库配置'
  return '例如：总结这份资料的关键结论，并给出对应依据'
})

const loadingConfigHint = computed(() => {
  if (knowledgeConfigLoading.value) return '系统正在准备知识库，请稍候...'
  return '请先完成知识库配置'
})

const pendingBannerText = computed(() => {
  if (!pendingQuestion.value) return ''
  if (lastAbortReason.value === 'manual_stop') {
    return `你刚刚停止了本次生成：${pendingQuestion.value.content}`
  }
  return `检测到上次生成中断：${pendingQuestion.value.content}`
})

const clearKnowledgeBaseSelection = () => {
  deploymentType.value = null
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
}

const setKnowledgeConfigNotice = (source: ConfigSource, notice: string) => {
  configSource.value = source
  configStatusNotice.value = notice
}

const normalizeSessionText = (text: string) => {
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/[*_~>#-]+/g, ' ')
    .replace(/\[(.*?)\]\((.*?)\)/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
}

const measureDisplayWidth = (text: string) => {
  let width = 0
  for (const char of text) {
    width += /[\u0000-\u00ff]/.test(char) ? 1 : 2
  }
  return width
}

const truncateByDisplayWidth = (text: string, maxWidth: number) => {
  if (!text) return ''
  let width = 0
  let result = ''
  for (const char of text) {
    const charWidth = /[\u0000-\u00ff]/.test(char) ? 1 : 2
    if (width + charWidth > maxWidth) {
      return `${result.trim()}…`
    }
    result += char
    width += charWidth
  }
  return result.trim()
}

const stripRequestPrefix = (text: string) => {
  return text
    .replace(/^(请问一下|请问|帮我|帮忙|麻烦你|麻烦|我想知道|我想了解|想了解|请你|你能不能|你能否|能不能|能否|可以|是否可以|是否能|是否|关于)\s*/u, '')
    .replace(/^(总结|概括|分析|解释|介绍|说明|梳理|整理|归纳|评价|回答|告诉我|写一段|写一下|帮我总结|帮我分析|帮我介绍)(一下|一下子)?\s*/u, '')
    .trim()
}

const cleanupTitleCandidate = (text: string) => {
  const normalized = normalizeSessionText(text)
    .replace(/^[#\d.\-、)\]\s]+/u, '')
    .replace(/[。？！?!；;：:，,、]+$/u, '')
    .trim()

  if (!normalized) return ''

  const colonMatch = normalized.match(/^(.{1,10})[：:](.+)$/u)
  if (colonMatch?.[2]?.trim()) {
    return stripRequestPrefix(colonMatch[2].trim())
  }

  return stripRequestPrefix(normalized)
}

const extractAnswerHeadline = (answerText: string) => {
  if (!answerText) return ''
  const headingMatch = answerText.match(/^\s{0,3}#{1,6}\s+(.+)$/m)
  if (headingMatch?.[1]) {
    return cleanupTitleCandidate(headingMatch[1])
  }

  const lines = normalizeSessionText(answerText)
    .split(/[。！？?!\n]/u)
    .map(line => cleanupTitleCandidate(line))
    .filter(Boolean)

  return lines.find(line => measureDisplayWidth(line) >= 4) || ''
}

const extractRetrievalHeadline = (searchResultData: any) => {
  const results = Array.isArray(searchResultData?.results) ? searchResultData.results : []
  for (const item of results) {
    const candidate = cleanupTitleCandidate(
      item?.title || item?.content || item?.custom_fields?.text || item?.metadata?.text || ''
    )
    if (candidate && measureDisplayWidth(candidate) >= 4) {
      return candidate
    }
  }
  return ''
}

const looksLikeGenericTask = (questionText: string) => {
  const normalized = cleanupTitleCandidate(questionText)
  if (!normalized) return true
  return /^(总结|概括|分析|解释|介绍|说明|梳理|整理|归纳|评价|回答|写|帮我|请|根据|围绕)/u.test(normalized)
}

const buildQuestionPreviewTitle = (questionText: string) => {
  const candidate = cleanupTitleCandidate(questionText) || normalizeSessionText(questionText)
  return truncateByDisplayWidth(candidate, 24) || '新对话'
}

const buildLegacyQuestionPreviewTitle = (questionText: string) => {
  const compact = questionText.trim().replace(/\s+/g, ' ')
  return compact.length > 20 ? `${compact.slice(0, 20)}...` : compact
}

const buildSessionTitleFromContext = (payload: {
  question: string
  answer?: string
  searchResults?: any
}) => {
  const questionCandidate = cleanupTitleCandidate(payload.question)
  const answerCandidate = extractAnswerHeadline(payload.answer || '')
  const retrievalCandidate = extractRetrievalHeadline(payload.searchResults)
  const preferAnswer = looksLikeGenericTask(payload.question) || measureDisplayWidth(questionCandidate) > 24
  const candidates = preferAnswer
    ? [answerCandidate, retrievalCandidate, questionCandidate]
    : [questionCandidate, answerCandidate, retrievalCandidate]
  const best = candidates.find(candidate => candidate && measureDisplayWidth(candidate) >= 4)
  return truncateByDisplayWidth(best || questionCandidate || answerCandidate || retrievalCandidate || '新对话', 24) || '新对话'
}

const getSessionPreview = (session: SessionItem) => {
  const summaryText = cleanupTitleCandidate(session.summary || '')
  if (summaryText && summaryText !== cleanupTitleCandidate(session.title)) {
    return truncateByDisplayWidth(summaryText, 34)
  }
  return session.updated_at
}

const updateSessionInList = (updated: ChatSessionInfo) => {
  const mapped = mapSession(updated)
  sessions.value = sessions.value.map(session => (
    session.id === updated.id ? mapped : session
  ))
}

const isAutoManagedSessionTitle = (session: SessionItem | undefined, questionText: string) => {
  if (!session) return true
  const title = session.title?.trim() || ''
  if (!title || title === '新对话') return true
  if (session.metadata?.title_source === 'manual') return false
  if (session.metadata?.title_source === 'auto_generated') return true
  return title === buildQuestionPreviewTitle(questionText) || title === buildLegacyQuestionPreviewTitle(questionText)
}

const maybeRefreshSessionTitle = async (
  sessionId: number,
  questionText: string,
  answerText: string,
  searchResultData: any
) => {
  const session = sessions.value.find(item => item.id === sessionId)
  if (!isAutoManagedSessionTitle(session, questionText)) return

  const nextTitle = buildSessionTitleFromContext({
    question: questionText,
    answer: answerText,
    searchResults: searchResultData
  })

  if (!nextTitle || nextTitle === session?.title) return

  try {
    const updated = await updateSession(sessionId, {
      title: nextTitle,
      metadata: { title_source: 'auto_generated' }
    })
    updateSessionInList(updated)
  } catch (error) {
    console.warn('自动更新会话标题失败:', error)
  }
}

const markConfigAsManual = () => {
  if (isApplyingAutoConfig.value || !isAuthenticated.value) return
  setKnowledgeConfigNotice('manual_selected', '当前使用你手动选择的知识库配置。')
}

const startNewSession = async () => {
  if (!isAuthenticated.value) {
    toast.error('请先登录后再使用会话')
    router.push('/login')
    return
  }
  try {
    const created = await createSession({ title: '新对话' })
    selectedSessionId.value = created.id
    sessions.value = [mapSession(created), ...sessions.value.filter(s => s.id !== created.id)]
  } catch (error: any) {
    toast.error(error.message || '创建会话失败')
    return
  }
  chatHistory.value = []
  questionIndex.value = []
  questionIndexLoaded.value = false
  questionIndexHasMore.value = false
  questionIndexNextBeforeId.value = null
  fullSearchResultsCache.clear()
  searchResults.value = null
}

const selectSession = async (id: number) => {
  closeSessionMenu()
  selectedSessionId.value = id
  await loadSessionMessages(id)
  const session = sessions.value.find(s => s.id === id)
  await syncKnowledgeConfigState(session ?? null)
}

const toggleSessionMenu = (id: number, event: MouseEvent) => {
  if (openSessionMenuId.value === id) {
    openSessionMenuId.value = null
    return
  }
  const target = event.currentTarget as HTMLElement | null
  if (target) {
    const rect = target.getBoundingClientRect()
    const menuWidth = 150
    const menuHeight = 76
    const padding = 8
    let left = rect.right + 6
    let top = rect.top - 4
    const maxLeft = window.innerWidth - menuWidth - padding
    const maxTop = window.innerHeight - menuHeight - padding
    if (left > maxLeft) {
      left = rect.left - menuWidth - 6
    }
    left = Math.max(padding, Math.min(left, maxLeft))
    top = Math.max(padding, Math.min(top, maxTop))
    openSessionMenuPos.value = { top, left }
  }
  openSessionMenuId.value = id
}

const closeSessionMenu = () => {
  openSessionMenuId.value = null
}

const openRename = (session: SessionItem) => {
  closeSessionMenu()
  renameTargetId.value = session.id
  renameTitle.value = session.title
  isRenameModalOpen.value = true
}

const closeRename = () => {
  isRenameModalOpen.value = false
  renameTargetId.value = null
  renameTitle.value = ''
}

const submitRename = async () => {
  if (!renameTargetId.value) return
  const title = renameTitle.value.trim()
  if (!title) {
    toast.error('标题不能为空')
    return
  }
  try {
    const updated = await updateSession(renameTargetId.value, {
      title,
      metadata: { title_source: 'manual' }
    })
    updateSessionInList(updated)
    closeRename()
  } catch (error: any) {
    toast.error(error.message || '修改标题失败')
  }
}

const confirmDeleteSession = async (session: SessionItem) => {
  closeSessionMenu()
  if (!confirm(`确定删除对话「${session.title}」吗？`)) return
  try {
    await deleteSession(session.id)
    sessions.value = sessions.value.filter(s => s.id !== session.id)
    if (selectedSessionId.value === session.id) {
      selectedSessionId.value = sessions.value[0]?.id ?? null
      persistSelectedSessionId(selectedSessionId.value)
      if (selectedSessionId.value) {
        await loadSessionMessages(selectedSessionId.value)
      } else {
        chatHistory.value = []
      }
    }
  } catch (error: any) {
    toast.error(error.message || '删除会话失败')
  }
}

const formatSessionTime = (value: string) => {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const now = new Date()
  const isToday =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  if (isToday) {
    return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  }
  return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })
}

const mapSession = (session: ChatSessionInfo): SessionItem => ({
  id: session.id,
  title: session.title,
  summary: session.summary,
  metadata: session.metadata_json,
  updated_at: formatSessionTime(session.updated_at)
})

const loadSessions = async () => {
  if (!isAuthenticated.value) {
    sessions.value = []
    selectedSessionId.value = null
    questionIndex.value = []
    questionIndexHasMore.value = false
    questionIndexNextBeforeId.value = null
    return
  }
  sessionsLoading.value = true
  const startAt = Date.now()
  try {
    const res = await listSessions(1, 50)
    sessions.value = res.items.map(mapSession)
    let targetSessionId = selectedSessionId.value
    if (targetSessionId && !res.items.some(item => item.id === targetSessionId)) {
      targetSessionId = null
    }
    if (!targetSessionId && res.items.length > 0) {
      targetSessionId = res.items[0].id
    }
    selectedSessionId.value = targetSessionId
    persistSelectedSessionId(targetSessionId)
    if (targetSessionId) {
      await loadSessionMessages(targetSessionId)
    }
  } catch (error: any) {
    toast.error(error.message || '加载会话失败')
  } finally {
    const elapsed = Date.now() - startAt
    const minDelay = 220
    const remaining = Math.max(minDelay - elapsed, 0)
    if (sessionsLoadingTimer) clearTimeout(sessionsLoadingTimer)
    sessionsLoadingTimer = setTimeout(() => {
      sessionsLoading.value = false
    }, remaining)
  }
}

const normalizeStatisticsData = (raw: any): Record<string, any> => {
  if (!raw) return {}
  if (typeof raw === 'string') {
    try {
      const parsed = JSON.parse(raw)
      return parsed && typeof parsed === 'object' ? parsed : {}
    } catch (_error) {
      return {}
    }
  }
  return raw && typeof raw === 'object' ? raw : {}
}

const extractQaStats = (data: Record<string, any>, fallbackTotalTokens?: number): Record<string, any> | null => {
  const candidate = data.qa_stats || data.stats || data
  if (!candidate || typeof candidate !== 'object') return null
  const merged = { ...candidate }
  if (fallbackTotalTokens !== undefined && merged.total_tokens === undefined) {
    merged.total_tokens = fallbackTotalTokens
  }
  const fields = [
    'search_time',
    'rerank_time',
    'reasoning_time',
    'generation_time',
    'total_time',
    'search_tokens',
    'rerank_tokens',
    'reasoning_tokens',
    'input_tokens',
    'output_tokens',
    'total_tokens'
  ]
  const hasAny = fields.some(key => merged[key] !== undefined && merged[key] !== null)
  return hasAny ? merged : null
}

const mapMessagesToHistory = (items: MessageInfo[]) => {
  const mapped: ChatMessage[] = []
  const ordered = [...items].sort((a, b) => a.id - b.id)
  ordered.forEach((msg) => {
    if (msg.role === 'user') {
      mapped.push({
        type: 'question',
        content: msg.content,
        id: msg.id,
        client_message_id: msg.client_message_id || undefined,
        _key: makeMessageKey({ id: msg.id, client_message_id: msg.client_message_id, type: 'question' })
      })
      return
    }
    if (msg.role === 'assistant') {
      const statsData = normalizeStatisticsData(msg.statistics_data)
      const stats = extractQaStats(statsData, msg.total_tokens)
      const searchRaw = statsData.search_results || statsData.search_results_full || null
      const search = searchRaw && Array.isArray(searchRaw.results) ? searchRaw : null
      mapped.push({
        type: 'answer',
        content: msg.content,
        id: msg.id,
        client_message_id: msg.client_message_id || undefined,
        _key: makeMessageKey({ id: msg.id, client_message_id: msg.client_message_id, type: 'answer' }),
        question: undefined,
        showResults: false,
        showReasoning: false,
        reasoningContent: msg.thought_content || undefined,
        html: renderMarkdown(msg.content),
        searchResults: search,
        qaStats: stats
      })
    }
  })
  return mapped
}

const mergeQuestionIndex = (items: Array<{ id: number; content: string }>) => {
  const seen = new Set<number>()
  const merged: Array<{ id: number; content: string }> = []
  items.forEach(item => {
    if (seen.has(item.id)) return
    seen.add(item.id)
    merged.push(item)
  })
  merged.sort((a, b) => a.id - b.id)
  return merged
}

const loadQuestionIndex = async (sessionId: number) => {
  questionIndexSessionId.value = sessionId
  questionIndexLoading.value = true
  questionIndex.value = []
  questionIndexHasMore.value = false
  questionIndexNextBeforeId.value = null
  try {
    const res = await listQuestions(sessionId, 200, null)
    if (questionIndexSessionId.value !== sessionId) return
    questionIndex.value = mergeQuestionIndex(
      res.items.map(item => ({ id: item.id, content: item.content }))
    )
    questionIndexHasMore.value = !!res.has_more
    questionIndexNextBeforeId.value = res.next_before_id ?? null
    questionIndexLoaded.value = true
  } finally {
    if (questionIndexSessionId.value === sessionId) {
      questionIndexLoading.value = false
    }
  }
}

const loadMoreQuestionIndex = async () => {
  const sessionId = questionIndexSessionId.value
  if (!sessionId) return
  if (!questionIndexHasMore.value || questionIndexLoading.value) return
  const beforeId = questionIndexNextBeforeId.value
  if (!beforeId) return
  questionIndexLoading.value = true
  try {
    const res = await listQuestions(sessionId, 200, beforeId)
    if (questionIndexSessionId.value !== sessionId) return
    const items = res.items.map(item => ({ id: item.id, content: item.content }))
    questionIndex.value = mergeQuestionIndex([...items, ...questionIndex.value])
    questionIndexHasMore.value = !!res.has_more
    questionIndexNextBeforeId.value = res.next_before_id ?? null
  } finally {
    if (questionIndexSessionId.value === sessionId) {
      questionIndexLoading.value = false
    }
  }
}

const ensureQuestionIndexLoaded = () => {
  if (!selectedSessionId.value) return
  if (questionIndexLoaded.value || questionIndexLoading.value) return
  void loadQuestionIndex(selectedSessionId.value)
}

const loadSessionMessages = async (sessionId: number) => {
  try {
    const res = await listMessages(sessionId, 1, 5, null)
    chatHistory.value = mapMessagesToHistory(res.items)
    fullSearchResultsCache.clear()
    retrievalDetailsCache.clear()
    hasMoreMessages.value = !!res.has_more
    nextBeforeId.value = res.next_before_id ?? null
    questionIndex.value = []
    questionIndexSessionId.value = sessionId
    questionIndexHasMore.value = false
    questionIndexNextBeforeId.value = null
    questionIndexLoaded.value = false
    await nextTick()
    const pending = readPendingQuestion()
    pendingQuestion.value = pending && pending.sessionId === sessionId ? pending : null
    const cached = readLastQuestionCache()
    if (cached && cached.sessionId === sessionId) {
      const exists = chatHistory.value.some(
        msg => msg.type === 'question' && msg.content === cached.content
      )
      if (!exists) {
        chatHistory.value.push({
          type: 'question',
          content: cached.content,
          _key: makeMessageKey({ type: 'question' })
        })
      } else {
        clearLastQuestionCache()
      }
    }
    await scrollToBottom()
  } catch (error: any) {
    toast.error(error.message || '加载会话消息失败')
  }
}

const loadMoreMessages = async () => {
  if (!selectedSessionId.value || !hasMoreMessages.value || isLoadingMore.value) return
  const beforeId = nextBeforeId.value
  if (!beforeId) return
  isLoadingMore.value = true
  const scrollEl = getChatScrollEl()
  const previousHeight = scrollEl?.scrollHeight || 0
  try {
    const prevScrollTop = scrollEl?.scrollTop || 0
    const res = await listMessages(selectedSessionId.value, 1, 5, beforeId)
    const more = mapMessagesToHistory(res.items)
    chatHistory.value = [...more, ...chatHistory.value]
    hasMoreMessages.value = !!res.has_more
    nextBeforeId.value = res.next_before_id ?? null
    await nextTick()
    if (scrollEl) {
      const newHeight = scrollEl.scrollHeight
      scrollEl.scrollTop = newHeight - previousHeight + prevScrollTop
    }
  } catch (error: any) {
    toast.error(error.message || '加载更多消息失败')
  } finally {
    isLoadingMore.value = false
  }
}

let scrollThrottleTimer: ReturnType<typeof setTimeout> | null = null
const handleChatScroll = () => {
  const scrollEl = getChatScrollEl()
  if (!scrollEl) return
  scrollTop.value = scrollEl.scrollTop
  const { scrollHeight, clientHeight } = scrollEl
  showScrollToBottom.value = scrollHeight - (scrollTop.value + clientHeight) > 120
  if (scrollThrottleTimer) return
  scrollThrottleTimer = setTimeout(() => {
    scrollThrottleTimer = null
    const el = getChatScrollEl()
    if (!el) return
    if (el.scrollTop <= 4) {
      loadMoreMessages()
    }
  }, 120)

  requestAnimationFrame(() => {
    const container = getChatScrollEl()
    if (!container) return
    const elements = Array.from(container.querySelectorAll('[data-question-id]')) as HTMLElement[]
    if (!elements.length) return
    let bestId: number | null = null
    let bestOffset = Number.POSITIVE_INFINITY
    const containerTop = container.getBoundingClientRect().top
    elements.forEach(el => {
      const idValue = Number(el.dataset.questionId)
      if (!idValue) return
      const offset = Math.abs(el.getBoundingClientRect().top - containerTop)
      if (offset < bestOffset) {
        bestOffset = offset
        bestId = idValue
      }
    })
    activeQuestionId.value = bestId
  })
}

const waitForScrollerPaint = () =>
  new Promise<void>(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
  })

const scrollToBottom = async () => {
  await nextTick()
  await waitForScrollerPaint()
  const scroller = chatContainer.value as any
  const lastIndex = scrollerItems.value.length - 1
  if (scroller && typeof scroller.scrollToItem === 'function' && lastIndex >= 0) {
    scroller.scrollToItem(lastIndex)
  }
  const scrollEl = getChatScrollEl()
  if (scrollEl) {
    scrollEl.scrollTop = scrollEl.scrollHeight
  }
  showScrollToBottom.value = false
}

const ensureSessionId = async (questionText: string) => {
  if (selectedSessionId.value) return selectedSessionId.value
  const title = buildSessionTitleFromContext({ question: questionText })
  const created = await createSession({ title: title || '新对话' })
  selectedSessionId.value = created.id
  sessions.value = [mapSession(created), ...sessions.value.filter(s => s.id !== created.id)]
  return created.id
}

// 方法
const setDeploymentType = (type: 'local' | 'cloud') => {
  deploymentType.value = deploymentType.value === type ? null : type
  handleDeploymentTypeChange()
}

const handleDeploymentTypeChange = () => {
  markConfigAsManual()
  selectedVectorDb.value = null
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  question.value = ''
}

const handleVectorDbChange = () => {
  markConfigAsManual()
  selectedCollection.value = null
  selectedEmbeddingModel.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  loadCollections()
}

const handleCollectionChange = () => {
  markConfigAsManual()
  searchResults.value = null
  selectedDimension.value = null
  if (selectedEmbeddingModel.value && selectedCollection.value) {
    const collectionDimension = selectedCollection.value.dimension
    if (!selectedEmbeddingModel.value.dimensions.includes(collectionDimension)) {
      selectedEmbeddingModel.value = null
      selectedDimension.value = null
    } else {
      selectedDimension.value = collectionDimension
    }
  }
}

const handleEmbeddingModelChange = () => {
  markConfigAsManual()
  searchResults.value = null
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
        prompt_template_mode: res.data.answer_llm_config?.prompt_template_mode || 'system',
        prompt_template_id: res.data.answer_llm_config?.prompt_template_id
      }
      // 设置 LLM 配置
      llmConfig.value = {
        llm_provider: res.data.llm_config?.provider,
        llm_model: res.data.llm_config?.model_name,
        llm_parameters: res.data.answer_llm_config?.llm_parameters || {}
      }
      // 设置检索配置（从默认配置加载）
      retrieveN.value = res.data.retrieval_config?.retrieve_n || 100
      topK.value = res.data.retrieval_config?.top_k || 10
      similarityThreshold.value = res.data.retrieval_config?.similarity_threshold || 0.0
      // 设置 Rerank 配置
      rerankModel.value = res.data.rerank_model || null
      rerankTopN.value = res.data.retrieval_config?.rerank_top_n || 5
      rerankThreshold.value = res.data.retrieval_config?.rerank_threshold || 0.0
    }
  } catch (error) {
    console.error('加载默认配置失败:', error)
  } finally {
    loadingDefaults.value = false
  }
}

// 跳转到配置管理页面
const goToConfigPage = () => {
  router.push('/config/qa-defaults')
}

/**
 * 格式化浮点数，去除不必要的末尾 0
 */
const formatFloat = (num: number | undefined | null): string => {
  if (num === undefined || num === null) return '-'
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
 * 从检索结果中提取内容
 */
const getResultContent = (result: any): string => {
  if (result.content && result.content.trim()) {
    return result.content
  }
  if (result.title && result.title.trim()) {
    return result.title
  }
  if (result.custom_fields?.text && result.custom_fields.text.trim()) {
    return result.custom_fields.text
  }
  if (result.metadata?.text && result.metadata.text.trim()) {
    return result.metadata.text
  }
  return ''
}

const cloneIfDefined = <T,>(value: T): T | null => {
  if (value === undefined) return null
  return JSON.parse(JSON.stringify(value))
}

const makeMessageKey = (payload: { id?: number; client_message_id?: string; type?: string }) => {
  if (payload.id) return `id-${payload.id}`
  if (payload.client_message_id) return `cid-${payload.client_message_id}`
  return `tmp-${payload.type || 'msg'}-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
}

const generateClientMessageId = () => {
  if (crypto && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `msg_${Date.now()}_${Math.random().toString(16).slice(2, 10)}`
}

const buildRequestPayload = (questionText: string) => ({
  // 知识库配置
  provider: selectedVectorDb.value!.provider,
  vector_db_name: selectedVectorDb.value!.vector_db_name,
  collection_name: selectedCollection.value!.name,
  // 问题
  question: questionText,
  // 会话
  session_id: selectedSessionId.value ?? undefined,
  // 检索配置 - 使用 N 和 K 分离
  embedding_provider: selectedEmbeddingModel.value!.provider,
  embedding_model: selectedEmbeddingModel.value!.model_name,
  dimension: selectedDimension.value ?? selectedCollection.value!.dimension,
  top_k: topK.value,  // 最终返回的 Top-K
  recall_top_k: retrieveN.value,  // 向量检索候选数 N
  threshold: similarityThreshold.value > 0 ? similarityThreshold.value : undefined,
  metric_type: selectedCollection.value!.metric_type,
  // Rerank 配置（从默认配置加载）
  rerank_provider: rerankModel.value?.provider,
  rerank_model: rerankModel.value?.model_name,
  rerank_top_n: rerankModel.value ? rerankTopN.value : undefined,
  rerank_threshold: rerankModel.value && rerankThreshold.value > 0 ? rerankThreshold.value : undefined,
  // 提示词配置
  ...promptConfig.value,
  // LLM 配置
  ...llmConfig.value
})

const normalizeRequestForCompare = (request: any) => ({
  provider: request.provider,
  vector_db_name: request.vector_db_name,
  collection_name: request.collection_name,
  embedding_provider: request.embedding_provider,
  embedding_model: request.embedding_model,
  dimension: request.dimension,
  top_k: request.top_k,
  recall_top_k: request.recall_top_k,
  threshold: request.threshold,
  metric_type: request.metric_type,
  rerank_provider: request.rerank_provider,
  rerank_model: request.rerank_model,
  rerank_top_n: request.rerank_top_n,
  rerank_threshold: request.rerank_threshold,
  prompt_template_mode: request.prompt_template_mode,
  prompt_template_id: request.prompt_template_id,
  llm_provider: request.llm_provider,
  llm_model: request.llm_model,
  llm_parameters: request.llm_parameters
})

const isSameRequestConfig = (a: any, b: any) => {
  if (!a || !b) return false
  return JSON.stringify(normalizeRequestForCompare(a)) === JSON.stringify(normalizeRequestForCompare(b))
}

const saveSessionConfig = async (sessionId: number) => {
  if (!sessionId) return
  try {
    await updateSession(sessionId, {
      metadata: { kb_config: normalizeRequestForCompare(buildRequestPayload('')) }
    })
  } catch (e) {
    console.warn('保存会话知识库配置失败:', e)
  }
}

const restoreSessionConfig = async (session: SessionItem): Promise<boolean> => {
  const config = session.metadata?.kb_config
  if (!config) return false

  // 1. 匹配向量数据库
  const matchedDb = vectorDbs.value.find(
    db => db.provider === config.provider && db.vector_db_name === config.vector_db_name
  )
  if (!matchedDb) return false

  deploymentType.value = matchedDb.is_local ? 'local' : 'cloud'
  selectedVectorDb.value = matchedDb

  // 2. 加载集合并匹配
  await loadCollections()
  await nextTick()

  const matchedCollection = collections.value.find(c => c.name === config.collection_name)
  if (!matchedCollection) return false

  selectedCollection.value = matchedCollection

  // 3. 匹配嵌入模型
  const dimension = config.dimension || matchedCollection.dimension
  const matchedModel = embeddingModels.value.find(
    m => m.provider === config.embedding_provider &&
         m.model_name === config.embedding_model &&
         m.dimensions.includes(dimension)
  )
  if (!matchedModel) return false

  selectedEmbeddingModel.value = matchedModel
  selectedDimension.value = dimension

  return true
}

const applyDefaultKnowledgeBase = async (): Promise<boolean> => {
  clearKnowledgeBaseSelection()
  deploymentType.value = 'local'

  await nextTick()

  const localVectorDbs = filteredVectorDbs.value
  if (localVectorDbs.length === 0) return false

  selectedVectorDb.value = localVectorDbs[0]
  await loadCollections()
  await nextTick()

  if (collections.value.length === 0) return false

  selectedCollection.value = collections.value[0]
  const collectionDimension = selectedCollection.value.dimension
  const storedModel = selectedCollection.value.embedding_models_used?.primary

  let matchedModel: EmbeddingModel | null = null
  if (storedModel) {
    matchedModel = embeddingModels.value.find(model =>
      model.provider === storedModel.provider &&
      model.model_name === storedModel.model_name &&
      model.dimensions.includes(collectionDimension)
    ) || null
  }

  if (!matchedModel) {
    matchedModel = embeddingModels.value.find(model =>
      model.dimensions.includes(collectionDimension)
    ) || null
  }

  if (!matchedModel) return false

  selectedEmbeddingModel.value = matchedModel
  selectedDimension.value = collectionDimension
  return true
}

const syncKnowledgeConfigState = async (session?: SessionItem | null) => {
  if (!isAuthenticated.value) return
  initializingKnowledgeConfig.value = true
  isApplyingAutoConfig.value = true
  configStatusNotice.value = '系统正在恢复会话配置并准备可用的知识库。'

  try {
    if (session) {
      const restored = await restoreSessionConfig(session)
      if (restored) {
        setKnowledgeConfigNotice('session_restored', '已恢复当前会话上次使用的知识库配置，可以直接提问。')
        showConfig.value = false
        return
      }
    }

    const defaultApplied = await applyDefaultKnowledgeBase()
    if (defaultApplied) {
      setKnowledgeConfigNotice('auto_default', '未找到可恢复的会话配置，已为你选择默认知识库，可直接提问。')
      showConfig.value = false
      return
    }

    clearKnowledgeBaseSelection()
    setKnowledgeConfigNotice('unconfigured', '当前没有可直接使用的知识库，请展开高级设置手动选择。')
    showConfig.value = true
  } finally {
    isApplyingAutoConfig.value = false
    initializingKnowledgeConfig.value = false
  }
}

const summarizeSearchResults = (results: any) => {
  if (!results || !Array.isArray(results.results)) return null
  return {
    is_summary: true,
    model_used: results.model_used,
    recall_count: results.recall_count,
    results: results.results.map((item: any) => ({
      id: item.id,
      title: item.title,
      content: item.content || item.title || item.custom_fields?.text || item.metadata?.text || '',
      score: item.score,
      rerank_score: item.rerank_score
    }))
  }
}

// 处理回车键
const handleEnterKey = (event: KeyboardEvent) => {
  // Shift+Enter 换行，Enter 发送
  if (event.shiftKey) {
    // 允许换行，不做任何处理
    return
  }
  // Enter 发送消息
  handleAsk()
}

const handleAsk = async () => {
  if (!isAuthenticated.value) {
    toast.error('请先登录后再使用知识问答')
    router.push('/login')
    return
  }
  if (!canSubmit.value || isProcessing.value) return

  const questionText = question.value.trim()
  await startAsk(questionText, { persistUser: true, pushUser: true })
}

const handlePrimaryAction = async () => {
  if (isProcessing.value) {
    stopGenerating()
    return
  }
  await handleAsk()
}

const stopGenerating = () => {
  if (!isProcessing.value) return
  abortCurrentStream('manual_stop')
  pendingQuestion.value = readPendingQuestion()
  toast.warning('已停止当前生成')
}

const ensureQuestionInHistory = (questionText: string) => {
  const existing = chatHistory.value.findLast(m => m.type === 'question' && m.content === questionText)
  if (existing) return
  chatHistory.value.push({
    type: 'question',
    content: questionText,
    status: 'ok',
    _key: makeMessageKey({ type: 'question' })
  })
}

const findQuestionForAnswer = (answerIndex: number) => {
  for (let i = answerIndex - 1; i >= 0; i -= 1) {
    const msg = chatHistory.value[i]
    if (msg.type === 'question') return msg.content
  }
  return ''
}

const regenerateAnswer = async (answerIndex?: number) => {
  if (typeof answerIndex !== 'number') return
  if (isProcessing.value) return
  const questionText = findQuestionForAnswer(answerIndex)
  if (!questionText) {
    toast.warning('未找到对应的提问，无法重新生成')
    return
  }
  clearPendingQuestion()
  pendingQuestion.value = null
  await startAsk(questionText, { persistUser: false, pushUser: false })
}

const toggleAnswerFeedback = (answerIndex: number | undefined, type: 'up' | 'down') => {
  if (typeof answerIndex !== 'number') return
  const msg = chatHistory.value[answerIndex]
  if (!msg || msg.type !== 'answer') return
  const current = msg.feedback
  const next = current === type ? null : type
  msg.feedback = next
  if (next) {
    toast.success(next === 'up' ? '已点赞' : '已点踩')
  }
}

const toggleAnswerReasoning = (msg: ChatMessage) => {
  if (msg.type !== 'answer') return
  msg.showReasoning = !(msg.showReasoning ?? false)
}

const resumePendingQuestion = async () => {
  if (!pendingQuestion.value || !selectedSessionId.value) return
  if (lastRequestPayload && lastQuestionText === pendingQuestion.value.content) {
    const currentPayload = buildRequestPayload(pendingQuestion.value.content)
    if (isSameRequestConfig(lastRequestPayload, currentPayload)) {
      await startAsk(pendingQuestion.value.content, { persistUser: false, pushUser: false }, lastRequestPayload)
    } else {
      toast.warning('配置已变化，继续生成将使用当前配置')
      await startAsk(pendingQuestion.value.content, { persistUser: false, pushUser: false }, currentPayload)
    }
    return
  }
  ensureQuestionInHistory(pendingQuestion.value.content)
  await startAsk(pendingQuestion.value.content, { persistUser: false, pushUser: false })
}

const regeneratePendingQuestion = async () => {
  if (!pendingQuestion.value || !selectedSessionId.value) return
  if (!selectedVectorDb.value || !selectedCollection.value || !selectedEmbeddingModel.value) {
    toast.warning('请先完成知识库配置后再重新生成')
    return
  }
  const text = pendingQuestion.value.content
  clearPendingQuestion()
  pendingQuestion.value = null
  ensureQuestionInHistory(text)
  await startAsk(text, { persistUser: false, pushUser: false })
}

const startAsk = async (
  questionText: string,
  options: { persistUser: boolean; pushUser: boolean },
  requestOverride?: any
) => {
  let sessionId: number | null = null
  abortCurrentStream('new_request')
  lastAbortReason.value = null
  isProcessing.value = true

  try {
    sessionId = await ensureSessionId(questionText)
  } catch (error: any) {
    toast.error(error.message || '创建会话失败')
    isProcessing.value = false
    return
  }

  lastQuestionText = questionText
  currentStreamSessionId.value = sessionId

  let userClientId: string | undefined
  if (options.persistUser) {
    userClientId = generateClientMessageId()
  }
  if (options.pushUser) {
    chatHistory.value.push({
      type: 'question',
      content: questionText,
      client_message_id: userClientId,
      status: 'ok',
      _key: makeMessageKey({ client_message_id: userClientId, type: 'question' })
    })
  }

  if (sessionId && options.persistUser) {
    saveLastQuestionCache(sessionId, questionText)
    savePendingQuestion(sessionId, questionText)
    pendingQuestion.value = readPendingQuestion()
    const saved = await persistUserMessage(sessionId, questionText, userClientId)
    if (!saved) {
      const lastMsg = chatHistory.value.findLast(m => m.type === 'question' && m.content === questionText)
      if (lastMsg) lastMsg.status = 'failed'
    }
  }

  // 清空当前正在生成的内容
  searchResults.value = null
  currentStreamAnswer.value = ''
  currentStreamAnswerHtml.value = ''
  currentStreamReasoning.value = ''
  currentStreamSearchResults.value = null
  showCurrentStreamResults.value = false

  if (options.pushUser) {
    question.value = ''
    if (textareaRef.value) {
      textareaRef.value.style.height = 'auto'
    }
  }

  // 构建请求（使用 N/K 分离）
  const request = requestOverride ?? buildRequestPayload(questionText)

  lastRequestPayload = request

  // 从 LLM 参数中获取 stream 设置，默认为 true
  const llmParameters = llmConfig.value?.llm_parameters || {}
  const enableStream = llmParameters.stream !== false

  try {
    let answerText = ''
    let reasoningText = ''
    let finalSearchResults: any = null
    let finalStats: any = null
  if (enableStream) {
      const controller = new AbortController()
      currentStreamController.value = controller
      const streamSessionId = sessionId
      const STREAM_UPDATE_INTERVAL = 260
      let streamUpdateTimer: ReturnType<typeof setTimeout> | null = null
      let pendingAnswerUpdate = false
      const flushStreamUpdates = () => {
        if (streamUpdateTimer) {
          clearTimeout(streamUpdateTimer)
          streamUpdateTimer = null
        }
        if (pendingAnswerUpdate) {
          currentStreamAnswer.value = answerText
          pendingAnswerUpdate = false
        }
      }
      const scheduleStreamUpdate = () => {
        if (streamUpdateTimer) return
        streamUpdateTimer = setTimeout(() => {
          streamUpdateTimer = null
          if (pendingAnswerUpdate) {
            currentStreamAnswer.value = answerText
            pendingAnswerUpdate = false
          }
        }, STREAM_UPDATE_INTERVAL)
      }
      // 流式模式
      // console.log('开始流式请求:', request)
      let finished = false
      for await (const chunk of documentQAStream(request, controller.signal)) {
        if (currentStreamSessionId.value !== streamSessionId || selectedSessionId.value !== streamSessionId) {
          break
        }
        if (chunk.type === 'search_result') {
          finalSearchResults = chunk.data
          currentStreamSearchResults.value = chunk.data
          // console.log('设置检索结果:', chunk.data)
        } else if (chunk.type === 'reasoning_chunk') {
          reasoningText += chunk.content || ''
          currentStreamReasoning.value = reasoningText
          // console.log('追加思考内容')
        } else if (chunk.type === 'answer_chunk') {
          answerText += chunk.content || ''
          pendingAnswerUpdate = true
          scheduleStreamUpdate()
          // console.log('追加回答内容')
        } else if (chunk.type === 'done') {
          // console.log('流式响应完成')
          finished = true
          if (chunk.stats) {
            finalStats = chunk.stats
          }
          flushStreamUpdates()
          const currentQ = chatHistory.value.findLast(m => m.type === 'question')
          if (currentQ && selectedSessionId.value === streamSessionId) {
            const effectiveSearchResults = finalSearchResults || currentStreamSearchResults.value
            const assistantClientId = generateClientMessageId()
            if (assistantClientId && effectiveSearchResults) {
              fullSearchResultsCache.set(assistantClientId, cloneIfDefined(effectiveSearchResults))
            }
            chatHistory.value.push({
              type: 'answer',
              content: answerText,
              html: currentStreamAnswerHtml.value || renderMarkdown(answerText),
              client_message_id: assistantClientId,
              _key: makeMessageKey({ client_message_id: assistantClientId, type: 'answer' }),
              question: currentQ.content,
              showResults: false,
              showReasoning: false,  // 默认折叠思考过程
              reasoningContent: reasoningText || undefined,
              searchResults: summarizeSearchResults(effectiveSearchResults) || null,
              qaStats: cloneIfDefined(finalStats)
            })
          }
          toast.success('知识问答完成！')
          if (sessionId) {
            const effectiveSearchResults = finalSearchResults || currentStreamSearchResults.value
            const saved = await persistAssistantMessage(
              sessionId,
              answerText,
              reasoningText,
              effectiveSearchResults,
              finalStats,
              chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id
            )
            if (!saved) {
              const lastAnswer = chatHistory.value.findLast(m => m.type === 'answer')
              if (lastAnswer) lastAnswer.status = 'failed'
            } else if (chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id) {
              fullSearchResultsCache.delete(chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id as string)
            }
            await saveSessionConfig(sessionId)
            await maybeRefreshSessionTitle(sessionId, questionText, answerText, effectiveSearchResults)
          }
          if (selectedSessionId.value === streamSessionId) {
            currentStreamAnswer.value = ''
            currentStreamAnswerHtml.value = ''
            currentStreamReasoning.value = ''
            currentStreamSearchResults.value = null
            clearPendingQuestion()
            pendingQuestion.value = null
          }
        } else if (chunk.type === 'error') {
          flushStreamUpdates()
          console.error('流式响应错误:', chunk.error)
          toast.error(chunk.error || '知识问答失败')
          pendingQuestion.value = readPendingQuestion()
        }
      }
      if (!finished && selectedSessionId.value === streamSessionId) {
        flushStreamUpdates()
        toast.error('生成中断，请重试')
        pendingQuestion.value = readPendingQuestion()
      }
    } else {
      // 非流式模式
      const response = await documentQASearch(request)

      if (response.success && response.data) {
        if (selectedSessionId.value !== sessionId) {
          return
        }
        finalSearchResults = response.data.search_results
        answerText = response.data.answer
        reasoningText = response.data.reasoning_content || ''
        finalStats = response.data.stats
        currentStreamAnswer.value = answerText
        currentStreamAnswerHtml.value = renderMarkdown(answerText)
        currentStreamReasoning.value = reasoningText
        currentStreamSearchResults.value = finalSearchResults

        const currentQ = chatHistory.value.findLast(m => m.type === 'question')
        if (currentQ) {
          const assistantClientId = generateClientMessageId()
          if (assistantClientId && finalSearchResults) {
            fullSearchResultsCache.set(assistantClientId, cloneIfDefined(finalSearchResults))
          }
          chatHistory.value.push({
            type: 'answer',
            content: answerText,
            html: currentStreamAnswerHtml.value || renderMarkdown(answerText),
            client_message_id: assistantClientId,
            _key: makeMessageKey({ client_message_id: assistantClientId, type: 'answer' }),
            question: currentQ.content,
            showResults: false,
            showReasoning: false,
            reasoningContent: reasoningText || undefined,
            searchResults: summarizeSearchResults(finalSearchResults) || null,
            qaStats: cloneIfDefined(finalStats)
          })
        }
        toast.success('知识问答完成！')
        if (sessionId) {
          const saved = await persistAssistantMessage(
            sessionId,
            answerText,
            reasoningText,
            finalSearchResults,
            finalStats,
            chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id
          )
          if (!saved) {
            const lastAnswer = chatHistory.value.findLast(m => m.type === 'answer')
            if (lastAnswer) lastAnswer.status = 'failed'
          } else if (chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id) {
            fullSearchResultsCache.delete(chatHistory.value.findLast(m => m.type === 'answer')?.client_message_id as string)
          }
          await saveSessionConfig(sessionId)
          await maybeRefreshSessionTitle(sessionId, questionText, answerText, finalSearchResults)
        }
        if (selectedSessionId.value === sessionId) {
          currentStreamAnswer.value = ''
          currentStreamAnswerHtml.value = ''
          currentStreamReasoning.value = ''
          currentStreamSearchResults.value = null
          clearPendingQuestion()
          pendingQuestion.value = null
        }
      } else {
        toast.error(response.message || '知识问答失败')
        pendingQuestion.value = readPendingQuestion()
      }
    }
  } catch (error: any) {
    if (error?.name !== 'AbortError') {
      toast.error(error.message || '知识问答失败')
    }
    pendingQuestion.value = readPendingQuestion()
  } finally {
    if (currentStreamSessionId.value === sessionId) {
      currentStreamController.value = null
      currentStreamSessionId.value = null
      isProcessing.value = false
    }
  }
}

const persistUserMessage = async (
  sessionId: number,
  questionText: string,
  clientMessageId?: string
) => {
  try {
    await appendMessage(sessionId, {
      client_message_id: clientMessageId,
      role: 'user',
      content: questionText,
      total_tokens: 0
    })
    return true
  } catch (error: any) {
    console.warn('保存用户消息失败:', error)
    toast.error('用户消息保存失败，请稍后重试')
    return false
  }
}

const persistAssistantMessage = async (
  sessionId: number,
  answerText: string,
  reasoningText: string,
  searchResultData: any,
  statsData: any,
  clientMessageId?: string
) => {
  try {
    const summary = summarizeSearchResults(searchResultData)
    await appendMessage(sessionId, {
      client_message_id: clientMessageId,
      role: 'assistant',
      content: answerText,
      thought_content: reasoningText || null,
      total_tokens: statsData?.total_tokens || 0,
      statistics_data: {
        qa_stats: statsData || null,
        search_results: summary || null,
        search_results_full: searchResultData || null
      },
      retrieval_refs: []
    })
    return true
  } catch (error: any) {
    console.warn('保存会话消息失败:', error)
    toast.error('回答保存失败，请稍后重试')
    return false
  }
}

const retrySaveMessage = async (msg: ChatMessage) => {
  if (!selectedSessionId.value) return
  if (msg.type === 'question') {
    const saved = await persistUserMessage(
      selectedSessionId.value,
      msg.content,
      msg.client_message_id
    )
    if (saved) msg.status = 'ok'
    return
  }
  if (msg.type === 'answer') {
    const cachedResults = msg.client_message_id
      ? fullSearchResultsCache.get(msg.client_message_id)
      : null
    const saved = await persistAssistantMessage(
      selectedSessionId.value,
      msg.content,
      msg.reasoningContent || '',
      cachedResults || msg.searchResults,
      msg.qaStats || null,
      msg.client_message_id
    )
    if (saved) {
      msg.status = 'ok'
      if (msg.client_message_id) fullSearchResultsCache.delete(msg.client_message_id)
    }
  }
}

// 复制文本到剪贴板
const copyText = async (text: string) => {
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    toast.success('已复制到剪贴板')
  } catch (_error) {
    toast.error('复制失败')
  }
}

// 弹窗相关状态
const showDocModal = ref(false)
const selectedDocForModal = ref<any>(null)
const chatContainer = ref<any>()
const hasMoreMessages = ref(false)
const nextBeforeId = ref<number | null>(null)
const isLoadingMore = ref(false)
const scrollTop = ref(0)
const showScrollToBottom = ref(false)
const highlightedQuestionKey = ref<string | null>(null)
const highlightedQuestionId = ref<number | null>(null)
const activeQuestionId = ref<number | null>(null)
const questionIndex = ref<Array<{ id: number; content: string }>>([])
const questionIndexSessionId = ref<number | null>(null)
const questionIndexHasMore = ref(false)
const questionIndexNextBeforeId = ref<number | null>(null)
const questionIndexLoading = ref(false)
const questionIndexLoaded = ref(false)

// 高亮显示的文档索引
const highlightedDocIndex = ref<number | null>(null)
const currentStreamSessionId = ref<number | null>(null)
const currentStreamController = ref<AbortController | null>(null)

const abortCurrentStream = (reason?: string) => {
  lastAbortReason.value = reason || null
  if (currentStreamController.value) {
    try {
      currentStreamController.value.abort(reason)
    } catch (_e) {
      // ignore
    }
  }
  currentStreamController.value = null
  currentStreamSessionId.value = null
  currentStreamAnswer.value = ''
  currentStreamAnswerHtml.value = ''
  currentStreamReasoning.value = ''
  currentStreamSearchResults.value = null
  showCurrentStreamResults.value = false
  isProcessing.value = false
}

const getChatScrollEl = () => {
  const el = chatContainer.value?.$el || chatContainer.value
  return el as HTMLElement | undefined
}

const scrollerItems = computed(() => {
  const items: ChatMessage[] = []
  if (isLoadingMore.value) {
    items.push({ type: 'loading', content: '', _key: '__loading__' })
  }
  chatHistory.value.forEach((msg, idx) => {
    msg._listIndex = idx
    items.push(msg)
  })
  if (isProcessing.value) {
    items.push({ type: 'stream', content: '', _key: '__stream__' })
  }
  return items
})

const NAV_TEXT_MAX_LEN = 15
const ellipsizeNavText = (text: string) => {
  const trimmed = (text || '').trim()
  if (!trimmed) return ''
  if (trimmed.length <= NAV_TEXT_MAX_LEN) return trimmed
  return `${trimmed.slice(0, NAV_TEXT_MAX_LEN)}...`
}

const questionNavItems = computed(() => {
  const items: Array<{ key: string; id?: number; content: string; display: string }> = []
  const seenIds = new Set<number>()
  questionIndex.value.forEach(item => {
    items.push({
      key: `id-${item.id}`,
      id: item.id,
      content: item.content,
      display: ellipsizeNavText(item.content)
    })
    seenIds.add(item.id)
  })
  chatHistory.value.forEach(msg => {
    if (msg.type !== 'question') return
    if (msg.id && seenIds.has(msg.id)) return
    items.push({
      key: msg._key,
      id: msg.id,
      content: msg.content,
      display: ellipsizeNavText(msg.content)
    })
  })
  return items
})

const getItemSizeDependencies = (item: ChatMessage) => {
  if (item.type === 'stream') {
    return [
      currentStreamAnswer.value,
      currentStreamReasoning.value,
      currentStreamSearchResults.value,
      showCurrentStreamResults.value
    ]
  }
  if (item.type === 'answer') {
    return [
      item.content,
      item.reasoningContent,
      item.searchResults,
      item.showResults,
      item.loadingResults
    ]
  }
  if (item.type === 'question') {
    return [item.content]
  }
  return [isLoadingMore.value]
}

const getScrollerIndexByQuestion = (target: { id?: number; key: string }) => {
  if (target.id) {
    return scrollerItems.value.findIndex(item => item.id === target.id && item.type === 'question')
  }
  return scrollerItems.value.findIndex(item => item._key === target.key)
}

const ensureQuestionLoaded = async (targetId?: number) => {
  if (!targetId || !selectedSessionId.value) return
  if (chatHistory.value.some(msg => msg.id === targetId)) return
  let guard = 0
  while (hasMoreMessages.value && nextBeforeId.value && guard < 50) {
    guard += 1
    const res = await listMessages(selectedSessionId.value, 1, 50, nextBeforeId.value)
    const more = mapMessagesToHistory(res.items)
    chatHistory.value = [...more, ...chatHistory.value]
    hasMoreMessages.value = !!res.has_more
    nextBeforeId.value = res.next_before_id ?? null
    if (chatHistory.value.some(msg => msg.id === targetId)) break
    if (!nextBeforeId.value) break
  }
}

const navigateToQuestion = async (target: { id?: number; key: string }) => {
  await ensureQuestionLoaded(target.id)
  const targetIndex = getScrollerIndexByQuestion(target)
  if (targetIndex < 0) return
  await nextTick()
  await waitForScrollerPaint()
  const scroller = chatContainer.value as any
  if (scroller && typeof scroller.scrollToItem === 'function') {
    scroller.scrollToItem(targetIndex)
  } else {
    const scrollEl = getChatScrollEl()
    if (scrollEl) {
      scrollEl.scrollTop = 0
    }
  }
  highlightedQuestionKey.value = target.key
  highlightedQuestionId.value = target.id ?? null
  setTimeout(() => {
    if (highlightedQuestionKey.value === target.key) {
      highlightedQuestionKey.value = null
    }
    if (highlightedQuestionId.value === target.id) {
      highlightedQuestionId.value = null
    }
  }, 2400)
}

const handleQuestionNavScroll = (event: Event) => {
  const target = event.target as HTMLElement
  if (!target) return
  const nearBottom = target.scrollTop + target.clientHeight >= target.scrollHeight - 24
  if (nearBottom) {
    loadMoreQuestionIndex()
  }
}

const mapRetrievalDetailsToResults = (
  msg: ChatMessage,
  details: Array<Record<string, any>>
) => ({
  is_summary: false,
  model_used: msg.searchResults?.model_used,
  recall_count: msg.searchResults?.recall_count,
  results: details.map(item => ({
    id: item.doc_id || item.id,
    title: item.title,
    content: item.raw_content,
    score: item.score
  }))
})

const ensureHistorySearchResults = async (msg: ChatMessage) => {
  if (!msg.id || !selectedSessionId.value) return msg.searchResults
  if (!msg.searchResults?.is_summary) return msg.searchResults
  if (msg.loadingResults) return msg.searchResults

  const cached = retrievalDetailsCache.get(msg.id)
  if (cached) {
    msg.searchResults = mapRetrievalDetailsToResults(msg, cached)
    return msg.searchResults
  }

  msg.loadingResults = true
  try {
    const details = await getMessageRetrievalDetails(selectedSessionId.value, msg.id)
    retrievalDetailsCache.set(msg.id, details)
    msg.searchResults = mapRetrievalDetailsToResults(msg, details)
    return msg.searchResults
  } catch (error: any) {
    toast.error(error.message || '加载检索详情失败')
    return msg.searchResults
  } finally {
    msg.loadingResults = false
  }
}

const openResultDetail = async (resultIndex: number, msg?: ChatMessage) => {
  highlightResult(resultIndex + 1)

  if (msg?.type === 'answer') {
    await ensureHistorySearchResults(msg)
  }

  const results = msg?.type === 'answer'
    ? msg.searchResults?.results
    : currentStreamSearchResults.value?.results

  const result = results?.[resultIndex]
  if (!result) return
  selectedDocForModal.value = result
  showDocModal.value = true
}

// 处理引用点击
const handleCitationClick = (event: MouseEvent, msg?: any) => {
  const target = event.target as HTMLElement
  const anchor = target.closest('.citation-anchor')
  
  if (anchor) {
    const index = parseInt(anchor.getAttribute('data-index') || '0')
    if (index > 0) {
      void openResultDetail(index - 1, msg?.type === 'answer' ? msg : undefined)
    }
  }
}

const goLogin = () => {
  router.push('/login')
}

// 高亮指定序号的结果卡片
const highlightResult = (index: number) => {
  highlightedDocIndex.value = index
  
  // 3秒后取消高亮
  setTimeout(() => {
    highlightedDocIndex.value = null
  }, 3000)
}

// 渲染 Markdown
const normalizeMarkdown = (content: string) => {
  return (content || '')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
}

const renderMarkdown = (content: string) => {
  let html = marked(normalizeMarkdown(content))
  
  // 仅匹配明确的 [doc:N] 格式，避免与论文中的参考文献 [57] 混淆
  // 后端 Prompt 已更新为要求 LLM 使用 [doc:N] 格式
  // 更新：支持 doc:N 格式，以兼容 LLM 将多个引用合并的情况（如 [依据: doc:1, doc:2]）
  const citationRegex = /\[doc:(\d+)\]|\bdoc:(\d+)\b|\[mem\]/gi
  
  html = (html as string).replace(citationRegex, (match, p1, p2) => {
    if (/^\[mem\]$/i.test(match)) {
      return `<span class="inline-flex items-center justify-center text-indigo-600 bg-indigo-50 px-1 rounded-sm text-[10px] font-bold mx-0.5 align-top mt-0.5 select-none" title="引用记忆">[mem]</span>`
    }
    const index = p1 || p2
    return `<span class="citation-anchor inline-flex items-center justify-center cursor-pointer text-indigo-600 bg-indigo-50 hover:bg-indigo-100 px-1 rounded-sm text-[10px] font-bold mx-0.5 align-top mt-0.5 transition-colors select-none" data-index="${index}" title="点击查看详情">[${index}]</span>`
  })

  return DOMPurify.sanitize(html, {
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'link', 'meta'],
    FORBID_ATTR: ['style']
  })
}

// 切换历史记录中检索结果的展开状态
const toggleHistoryResults = async (msg: ChatMessage) => {
  msg.showResults = !(msg.showResults ?? false)
  if (!msg.showResults) return
  if (!msg.searchResults || !msg.searchResults.is_summary) return
  await ensureHistorySearchResults(msg)
}

/**
 * 判断检索结果是否来自 Rerank
 * 通过检查是否有 model_used 或 recall_count 字段来判断
 */
const isRerankResult = (searchResults: any): boolean => {
  if (!searchResults) return false
  if (searchResults.model_used || searchResults.recall_count) return true
  const results = searchResults.results
  if (Array.isArray(results)) {
    return results.some((item: any) => item && item.rerank_score != null)
  }
  return false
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

// 监听集合变化，自动选择第一个兼容的嵌入模型
watch(selectedCollection, async (newCollection) => {
  if (newCollection && !selectedEmbeddingModel.value) {
    const compatibleModel = embeddingModels.value.find(model =>
      model.dimensions.includes(newCollection.dimension)
    )
    if (compatibleModel) {
      selectedEmbeddingModel.value = compatibleModel
      selectedDimension.value = newCollection.dimension
    }
  }
})

watch(isAuthenticated, () => {
  loadSessions()
})

watch(selectedSessionId, (value) => {
  persistSelectedSessionId(value)
  if (isProcessing.value && currentStreamSessionId.value && currentStreamSessionId.value !== value) {
    abortCurrentStream('session_changed')
  }
})

onMounted(async () => {
  refreshAuthState()
  restoreSelectedSessionId()
  await loadSessions()
  if (!isAuthenticated.value) {
    return
  }
  // 并行加载数据
  await Promise.all([
    loadVectorDatabases(),
    loadEmbeddingModels(),
    loadQAConfigDefaults()
  ])

  const currentSession = selectedSessionId.value
    ? sessions.value.find(s => s.id === selectedSessionId.value) ?? null
    : null
  await syncKnowledgeConfigState(currentSession)
})

onBeforeUnmount(() => {
  if (sessionsLoadingTimer) clearTimeout(sessionsLoadingTimer)
})
</script>

<style scoped>
/* 自定义滚动条样式 */
.flex-1.overflow-y-auto {
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 #f1f5f9;
}

.flex-1.overflow-y-auto::-webkit-scrollbar {
  width: 6px;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-track {
  background: #f1f5f9;
  border-radius: 3px;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 3px;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

/* Shimmer 波浪动画 */
@keyframes shimmer {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(100%);
  }
}

@keyframes fadeUp {
  0% {
    opacity: 0;
    transform: translateY(6px);
  }
  100% {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes softGlow {
  0% {
    box-shadow: 0 0 0 rgba(99, 102, 241, 0.0);
  }
  100% {
    box-shadow: 0 12px 32px rgba(99, 102, 241, 0.08);
  }
}

.page-fade-in {
  animation: fadeUp 360ms ease-out;
}

.chat-enter-active {
  animation: fadeUp 240ms ease-out;
}

.chat-leave-active {
  transition: opacity 160ms ease-in;
}

.chat-leave-to {
  opacity: 0;
}

.skeleton-card {
  position: relative;
  overflow: hidden;
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid rgba(229, 231, 235, 0.8);
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.9), rgba(249, 250, 251, 0.9));
  animation: softGlow 800ms ease-out;
}

.skeleton-card::after {
  content: "";
  position: absolute;
  top: 0;
  left: -100%;
  width: 120%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.7), transparent);
  animation: shimmer 1.6s infinite;
}

.skeleton-line {
  height: 10px;
  border-radius: 999px;
  background: linear-gradient(90deg, #e5e7eb, #f3f4f6);
}

.skeleton-line + .skeleton-line {
  margin-top: 8px;
}

.session-item {
  width: 100%;
  text-align: left;
  padding: 6px 8px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: #f9fafb;
  transition: background-color 160ms ease, border-color 160ms ease;
  position: relative;
}

.session-item:hover {
  background: #f3f4f6;
}

.session-item-active {
  background: #eef2ff;
  border-color: rgba(99, 102, 241, 0.35);
}

.session-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.session-title {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: left;
  padding: 8px 6px;
  border-radius: 8px;
}

.session-title-text {
  display: block;
  min-width: 0;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.3;
  color: #111827;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-preview {
  display: block;
  min-width: 0;
  font-size: 11px;
  line-height: 1.35;
  color: #9ca3af;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-item-active .session-preview {
  color: #6366f1;
}

.session-title:hover {
  background: rgba(0, 0, 0, 0.04);
}

.session-menu-button {
  opacity: 0;
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  margin-top: 2px;
  border-radius: 8px;
  background: transparent;
  color: #6b7280;
  transition: opacity 120ms ease, background-color 120ms ease, color 120ms ease;
}

.session-item:hover .session-menu-button {
  opacity: 1;
}

.session-menu-button:hover {
  background: #e5e7eb;
  color: #111827;
}

.session-menu-dots {
  font-weight: 700;
  letter-spacing: 1px;
  line-height: 1;
}

.session-menu {
  position: absolute;
  right: 8px;
  top: 42px;
  min-width: 120px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.12);
  padding: 6px;
  z-index: 10;
}

.session-menu-fixed {
  position: fixed;
  width: max-content;
}

.session-menu-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: 8px;
  font-size: 12px;
  color: #111827;
  transition: background-color 120ms ease, color 120ms ease;
}

.session-menu-item:hover {
  background: #f3f4f6;
}

.session-menu-item.danger:hover {
  background: #fee2e2;
  color: #b91c1c;
}

.session-empty {
  padding: 16px 10px;
  border-radius: 12px;
  text-align: center;
  font-size: 12px;
  color: #94a3b8;
  background: #f8fafc;
  border: 1px dashed #e2e8f0;
}

.session-skeleton {
  position: relative;
  overflow: hidden;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid rgba(229, 231, 235, 0.9);
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.9), rgba(248, 250, 252, 0.9));
}

.session-skeleton::after {
  content: "";
  position: absolute;
  top: 0;
  left: -100%;
  width: 140%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.8), transparent);
  animation: shimmer 1.4s infinite;
}

.session-skeleton-line {
  height: 8px;
  border-radius: 999px;
  background: linear-gradient(90deg, #e5e7eb, #f1f5f9);
}

.session-skeleton-line + .session-skeleton-line {
  margin-top: 6px;
}

.session-enter-active {
  animation: fadeUp 220ms ease-out;
}

.session-leave-active {
  transition: opacity 160ms ease-in;
}

.session-leave-to {
  opacity: 0;
}

.chat-item {
  content-visibility: auto;
  contain-intrinsic-size: 1px 120px;
}

.scroll-to-bottom {
  position: absolute;
  right: 24px;
  bottom: 96px;
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background: #111827;
  color: #ffffff;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.2);
  font-size: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: transform 120ms ease, box-shadow 120ms ease;
  z-index: 20;
}

.scroll-to-bottom:hover {
  transform: translateY(-2px);
  box-shadow: 0 16px 30px rgba(15, 23, 42, 0.25);
}

/* Contextual sidebar navigation */
.context-nav {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  width: 36px;
  height: 220px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  z-index: 18;
  pointer-events: auto;
}

.context-nav-tab {
  width: 32px;
  height: 70px;
  border-radius: 16px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.14);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
}

.context-nav-tab-line {
  width: 14px;
  height: 2px;
  background: #ef4444;
  border-radius: 999px;
}

.context-nav-panel {
  position: absolute;
  right: 0;
  top: 50%;
  transform: translate(110%, -50%);
  width: 220px;
  max-height: 320px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 16px;
  box-shadow: none;
  padding: 8px 8px 10px;
  opacity: 0;
  pointer-events: none;
  transition: opacity 160ms ease, transform 160ms ease;
}

.context-nav:hover .context-nav-panel {
  opacity: 1;
  transform: translate(-8px, -50%);
  pointer-events: auto;
}

.context-nav-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 260px;
  overflow-y: auto;
  padding: 0 2px 2px;
}

.context-nav-item {
  text-align: left;
  border-radius: 10px;
  padding: 6px 8px;
  background: transparent;
  border: 1px solid transparent;
  font-size: 12px;
  color: #6b7280;
  transition: background-color 120ms ease, border-color 120ms ease, color 120ms ease;
}

.context-nav-item:hover {
  background: transparent;
  border-color: transparent;
  color: #2563eb;
}

.context-nav-item.active {
  background: transparent;
  border-color: transparent;
  color: #2563eb;
}

.context-nav-text {
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.3;
}

.context-nav-load {
  width: 100%;
  margin-top: 4px;
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 12px;
  color: #2563eb;
  background: transparent;
  border: 1px dashed rgba(37, 99, 235, 0.25);
  transition: border-color 120ms ease, color 120ms ease;
}

.context-nav-load:hover {
  color: #1d4ed8;
  border-color: rgba(37, 99, 235, 0.45);
}

.context-nav-loading {
  width: 100%;
  margin-top: 4px;
  font-size: 12px;
  color: #94a3b8;
  text-align: center;
  padding: 6px 0;
}

@media (max-width: 1024px) {
  .context-nav {
    display: none;
  }
}

/* 对话消息样式 */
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
