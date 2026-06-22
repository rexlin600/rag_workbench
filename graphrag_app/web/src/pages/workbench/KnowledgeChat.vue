<template>
  <div class="content-inner is-wide page-fade-in" :style="`padding: 0; display: grid; grid-template-columns: ${showSessionSidebar ? '260px 1fr' : '0 1fr'}; height: 100%; overflow: hidden; transition: grid-template-columns 0.2s ease;`" style="background: var(--bg-app);">
    
    <!-- 会话面板 (左栏) -->
    <div v-show="showSessionSidebar" style="border-right: 1px solid var(--border-soft); display: flex; flex-direction: column; background: var(--bg-surface); min-height: 0; overflow: hidden;">
      <div style="padding: 12px; border-bottom: 1px solid var(--border-soft);">
        <button class="btn btn-primary" style="width: 100%; justify-content: center;" @click="startNewSession">
          <svg class="w-3.5 h-3.5 mr-1.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"></path></svg>
          新对话
        </button>
      </div>
      
      <div style="flex: 1; overflow-y: auto; padding: 8px;" @click="closeSessionMenu" @scroll="closeSessionMenu">
        <div class="t-eyebrow" style="padding: 8px 8px 4px;">最近会话</div>
        
        <div v-if="sessionsLoading" style="padding: 8px; display: flex; flex-direction: column; gap: 8px;">
          <div v-for="i in 6" :key="i" class="session-skeleton" style="height: 54px;"></div>
        </div>

        <TransitionGroup name="session" tag="div" v-else>
          <div
            v-for="session in sessions"
            :key="session.id"
            class="nav-item"
            :class="{ active: session.id === selectedSessionId }"
            style="flex-direction: column; align-items: flex-start; gap: 2px; padding: 8px 10px; margin-bottom: 2px; position: relative;"
            @click="selectSession(session.id)"
          >
            <div class="row-between" style="width: 100%;">
              <span class="t-body" :style="{ fontWeight: session.id === selectedSessionId ? 600 : 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }" :title="session.title">
                {{ session.title }}
              </span>
              <span class="t-caption" style="flex-shrink: 0; margin-left: 6px;">{{ session.updated_at }}</span>
            </div>
            
            <div class="row-between" style="width: 100%;">
              <div class="t-caption" style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; margin-right: 8px;">
                {{ getSessionPreview(session) }}
              </div>
              <button class="btn btn-ghost btn-sm" style="padding: 0 4px; height: 18px; line-height: 1; opacity: 0.6;" @click.stop="toggleSessionMenu(session.id, $event)">
                <svg class="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 20 20"><path d="M10 6a2 2 0 110-4 2 2 0 010 4zM10 12a2 2 0 110-4 2 2 0 010 4zM10 18a2 2 0 110-4 2 2 0 010 4z"></path></svg>
              </button>
            </div>

            <!-- Session Context Menu Teleport -->
            <teleport to="body">
              <div
                v-if="openSessionMenuId === session.id"
                class="session-menu session-menu-fixed"
                :style="{ top: `${openSessionMenuPos.top}px`, left: `${openSessionMenuPos.left}px` }"
                @click.stop
              >
                <button class="session-menu-item" @click.stop="openRename(session)">重命名</button>
                <button class="session-menu-item danger" @click.stop="confirmDeleteSession(session)">删除</button>
              </div>
            </teleport>
          </div>
        </TransitionGroup>

        <div v-if="!sessionsLoading && sessions.length === 0" class="empty" style="padding: 32px 16px;">
          <div class="t-caption">暂无会话</div>
          <div class="t-caption" style="margin-top: 4px;">点击“新对话”开始</div>
        </div>
      </div>
    </div>

    <!-- 对话与配置区域 (右栏) -->
    <div style="display: grid; grid-template-rows: auto 1fr auto; min-height: 0; overflow: hidden;">
      
      <!-- 顶部配置栏 & 控制器 -->
      <div style="display: flex; flex-direction: column; background: var(--bg-surface); z-index: 10;">
        <div style="padding: 12px 24px; border-bottom: 1px solid var(--border-soft); display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
          <button class="btn btn-ghost btn-sm" style="padding: 4px; margin-left: -8px;" @click="showSessionSidebar = !showSessionSidebar" title="切换列表">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"></path></svg>
          </button>
          
          <h2 class="t-section" style="margin: 0; font-weight: 600;">知识库问答</h2>

          <div class="row" style="gap: 6px; flex: 1; min-width: 0;">
            <span class="chip" :class="configStatusBadgeClass" style="font-family: var(--font-mono); font-size: 10px;">
              {{ configStatusLabel }}
            </span>
            
            <template v-if="selectedCollection">
              <div style="width: 1px; height: 12px; background: var(--border-soft); margin: 0 4px;"></div>
              <span class="chip chip-outline" style="font-family: var(--font-mono); max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                <svg class="w-3 h-3 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79-8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"></path></svg>
                {{ selectedCollection.name }}
              </span>
              <span v-if="selectedEmbeddingModel" class="chip chip-outline" style="font-family: var(--font-mono); max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" :title="selectedEmbeddingModel.model_display_name">
                {{ selectedEmbeddingModel.model_display_name }}
              </span>
              <span v-if="selectedDimension" class="chip chip-outline" style="font-family: var(--font-mono);">
                {{ selectedDimension }}D
              </span>
              <span v-if="qaDefaults" class="chip chip-outline" style="font-family: var(--font-mono);">
                N={{ retrieveN }}, K={{ topK }}
              </span>
              <span v-if="rerankModel" class="chip chip-outline" style="font-family: var(--font-mono);">
                Rerank
              </span>
            </template>
          </div>

          <div class="row" style="gap: 6px; margin-left: auto;">
            <button v-if="qaDefaults" class="btn btn-ghost btn-sm" @click="goToConfigPage" style="color: var(--accent-600); font-weight: 500;">
              管理配置 <svg class="w-3 h-3 ml-1" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"></path></svg>
            </button>
            <button class="btn btn-ghost btn-sm" @click="showConfig = !showConfig" :title="showConfig ? '收起配置' : '展开配置'">
              <svg :class="{ 'rotate-180': showConfig }" class="w-4 h-4 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path></svg>
            </button>
          </div>
        </div>

        <!-- 高级设置展开区 -->
        <div v-show="showConfig" style="padding: 12px 24px; background: var(--bg-surface-2); border-bottom: 1px solid var(--border-soft); display: flex; flex-wrap: wrap; gap: 12px; align-items: center;">
          <div class="row" style="background: var(--bg-surface); border: 1px solid var(--border-default); border-radius: var(--radius-md); padding: 2px;">
            <button
              v-for="type in deploymentTypes"
              :key="type.value"
              @click="setDeploymentType(type.value)"
              class="btn btn-sm"
              :class="deploymentType === type.value ? 'btn-primary' : 'btn-ghost'"
              style="padding: 4px 12px; font-size: 11px;"
              :disabled="!isAuthenticated"
            >
              {{ type.label }}
            </button>
          </div>

          <div style="width: 1px; height: 16px; background: var(--border-soft);"></div>

          <select v-model="selectedVectorDbId" class="input" style="width: auto; height: 32px; padding: 0 8px; font-size: 12px;" @change="handleVectorDbChange" :disabled="!isAuthenticated || !deploymentType || loadingVectorDbs">
            <option :value="null">{{ deploymentType ? '选择数据库' : '请先选择类型' }}</option>
            <option v-for="db in filteredVectorDbs" :key="db.id" :value="db.id">{{ db.provider_display_name }} - {{ db.vector_db_display_name }}</option>
          </select>

          <select v-model="selectedCollectionName" class="input" style="width: auto; height: 32px; padding: 0 8px; font-size: 12px;" @change="handleCollectionChange" :disabled="!isAuthenticated || !selectedVectorDbId || loadingCollections">
            <option value="">{{ selectedVectorDbId ? (loadingCollections ? '加载中...' : '选择集合') : '请先选择数据库' }}</option>
            <option v-for="collection in collections" :key="collection.name" :value="collection.name">{{ collection.name }} {{ collection.dimension ? `(${collection.dimension}D)` : '' }}</option>
          </select>

          <select v-model="selectedEmbeddingModelId" class="input" style="width: auto; height: 32px; padding: 0 8px; font-size: 12px;" :disabled="!isAuthenticated || !selectedCollection || loadingEmbeddingModels" @change="handleEmbeddingModelChange">
            <option :value="null">选择嵌入模型</option>
            <option v-for="model in filteredEmbeddingModels" :key="model.id" :value="model.id">{{ model.provider_display_name }} - {{ model.model_display_name }}</option>
          </select>
        </div>
      </div>

      <!-- 消息滚动区域 (中栏) -->
      <div style="flex: 1; overflow: hidden; position: relative; background: var(--bg-app);">
        
        <!-- 状态提示条 -->
        <div v-if="configStatusMessage" style="margin: 12px 24px 0; padding: 8px 16px; border-radius: var(--radius-lg); border: 1px solid var(--border-soft); display: flex; align-items: center; justify-content: space-between; gap: 12px;" :class="configStatusMessageClass">
          <div class="row" style="min-width: 0;">
            <span class="blink" style="width: 6px; height: 6px; border-radius: 50%; background: currentColor; flex-shrink: 0; margin-right: 8px;"></span>
            <p class="t-caption" style="margin: 0; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ compactConfigStatusMessage }}</p>
          </div>
          <button v-if="!showConfig" class="btn btn-ghost btn-sm" style="font-size: 11px; white-space: nowrap;" @click="showConfig = true">调整配置</button>
        </div>

        <!-- 聊天容器 -->
        <div v-if="chatHistory.length === 0 && !isProcessing" class="empty" style="height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 48px 24px;">
          <div style="width: 64px; height: 64px; background: var(--ink-50); border-radius: 20px; display: grid; place-items: center; margin-bottom: 20px;">
            <svg class="w-8 h-8 text-ink-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"></path></svg>
          </div>
          <h2 class="empty-title">{{ emptyStateTitle }}</h2>
          <p class="t-caption" style="max-width: 320px; text-align: center;">{{ emptyStateDescription }}</p>
          
          <button v-if="!isAuthenticated" class="btn btn-primary btn-lg" style="margin-top: 24px;" @click="goLogin">登录后开始</button>
          <button v-else-if="!canAsk && !showConfig" class="btn btn-primary" style="margin-top: 24px;" @click="showConfig = true">配置知识库</button>
        </div>

        <DynamicScroller
          v-else
          class="flex-1 h-full overflow-y-auto"
          style="padding: 32px 24px;"
          ref="chatContainer"
          :items="scrollerItems"
          key-field="_key"
          :min-item-size="40"
          @scroll="handleChatScroll"
        >
          <template #default="{ item, active }">
            <DynamicScrollerItem :item="item" :active="active" :size-dependencies="getItemSizeDependencies(item)">
              <div style="max-width: 820px; margin: 0 auto; padding-bottom: 32px;">
                
                <DocumentRetrievalLoadingItem v-if="item.type === 'loading'" />

                <ChatMessage
                  v-else-if="item.type === 'question'"
                  :message="item"
                  :is-highlighted="item.id === highlightedQuestionId || item._key === highlightedQuestionKey"
                  @retry="(msg: any) => retrySaveMessage(msg)"
                />

                <ChatMessage
                  v-else-if="item.type === 'answer'"
                  :message="item"
                  :highlighted-doc-index="highlightedDocIndex"
                  @retry="(msg: any) => retrySaveMessage(msg)"
                  @feedback="(idx: any, type: any) => toggleAnswerFeedback(idx, type)"
                  @copy="copyText"
                  @regenerate="regenerateAnswer"
                  @citation-click="(index: number) => openResultDetail(index - 1, item)"
                  @result-click="(_index: number, msg?: any) => openResultDetail(_index, msg)"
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
                  :on-citation-click="handleCitationClick"
                  :on-result-click="openResultDetail"
                  :current-stream-steps="currentStreamSteps"
                  :stream-elapsed-seconds="streamElapsedSeconds"
                />
              </div>
            </DynamicScrollerItem>
          </template>
        </DynamicScroller>

        <!-- 悬浮功能组件 -->
        <button v-if="showScrollToBottom" class="scroll-to-bottom" @click="scrollToBottom" title="到底部">↓</button>
        
        <div
          v-if="questionNavItems.length > 0"
          class="context-nav"
          :class="{ 'context-nav-open': isQuestionNavOpen }"
          @mouseenter="handleQuestionNavEnter"
          @mouseleave="handleQuestionNavLeave"
        >
          <div class="context-nav-tab">
            <span class="context-nav-tab-line" v-for="i in 3" :key="i"></span>
          </div>
          <div class="context-nav-bridge" aria-hidden="true"></div>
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
              <div v-if="questionIndexLoading" class="context-nav-loading">加载中...</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入框区域 (底部，浮于内容上层) -->
      <div style="position: relative; background: var(--bg-surface);">
        <!-- 渐变过渡层，视觉上无硬分割线 -->
        <div style="position: absolute; top: -28px; left: 0; right: 0; height: 28px; background: linear-gradient(to bottom, transparent, var(--bg-surface)); pointer-events: none;"></div>

        <div v-if="pendingQuestion && !isProcessing" style="margin: 12px 24px 0; padding: 10px 16px; border-radius: var(--radius-md); border: 1px solid var(--border-soft); background: var(--bg-surface-2); display: flex; align-items: center; justify-content: space-between; gap: 12px;">
          <span class="t-caption" style="font-weight: 500;">{{ pendingBannerText }}</span>
          <div class="row" style="gap: 8px;">
            <button class="btn btn-primary btn-sm" @click="resumePendingQuestion">继续生成</button>
            <button class="btn btn-ghost btn-sm" @click="regeneratePendingQuestion">重新生成</button>
          </div>
        </div>

        <ChatComposer
          v-model="question"
          :disabled="!canUse"
          :placeholder="inputPlaceholder"
          :is-processing="isProcessing"
          :max-length="MAX_INPUT_LENGTH"
          :hint-text="composerHintText"
          :presets="availablePresets"
          v-model:selected-preset-id="selectedPresetId"
          v-model:thinking-enabled="thinkingEnabled"
          @send="onComposerSend"
          @stop="stopGenerating"
        />
      </div>

    </div>

    <!-- 弹窗组件 -->
    <Transition name="fade">
      <div v-if="showDocModal" class="drawer-mask" @click="showDocModal = false">
        <div class="drawer" @click.stop>
          <div class="drawer-head">
            <div style="width: 36px; height: 36px; border-radius: 10px; background: var(--ink-950); color: var(--ink-0); display: grid; place-items: center;">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
            </div>
            <div style="flex: 1;">
              <div class="t-section" style="margin: 0;">知识来源详情</div>
              <div class="row" style="gap: 8px; margin-top: 2px;">
                <span class="t-caption">ID: #{{ selectedDocForModal?.id }}</span>
                <span v-if="selectedDocForModal?.score !== undefined" class="chip chip-success" style="font-family: var(--font-mono); font-size: 10px;">
                  Score: {{ formatFloat(selectedDocForModal.score) }}
                </span>
              </div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="showDocModal = false"><svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path></svg></button>
          </div>
          <div class="drawer-body">
            <div style="background: var(--bg-app); border: 1px solid var(--border-soft); border-radius: var(--radius-lg); padding: 20px; line-height: 1.7; white-space: pre-wrap; font-size: var(--text-md);">
              {{ getResultContent(selectedDocForModal) }}
            </div>
            
            <div v-if="selectedDocForModal?.metadata" style="margin-top: 24px;">
              <div class="t-eyebrow" style="margin-bottom: 12px;">元数据信息</div>
              <div class="grid-12">
                <div v-for="(val, key) in selectedDocForModal.metadata" :key="key" style="grid-column: span 6; background: var(--bg-surface); border: 1px solid var(--border-soft); border-radius: var(--radius-md); padding: 10px;">
                  <div class="t-eyebrow" style="font-size: 9px; margin-bottom: 2px; color: var(--fg-subtle);">{{ key }}</div>
                  <div class="t-caption" style="color: var(--fg-default); overflow-wrap: break-word;">{{ val }}</div>
                </div>
              </div>
            </div>
          </div>
          <div class="drawer-foot">
            <button class="btn btn-primary" @click="showDocModal = false">完成阅读</button>
          </div>
        </div>
      </div>
    </Transition>

    <Transition name="fade">
      <div v-if="isRenameModalOpen" class="palette-mask" @click="closeRename">
        <div class="palette" @click.stop style="max-width: 400px;">
          <div style="padding: 16px 20px; border-bottom: 1px solid var(--border-soft);">
            <div class="t-section" style="margin: 0;">重命名对话</div>
            <div class="t-caption" style="margin-top: 2px;">修改后的标题将同步到会话列表</div>
          </div>
          <div style="padding: 20px;">
            <input v-model="renameTitle" class="input" style="width: 100%;" placeholder="请输入新标题" @keyup.enter="submitRename" />
          </div>
          <div class="row-between" style="padding: 12px 20px; background: var(--bg-surface-2); border-top: 1px solid var(--border-soft);">
            <button class="btn btn-ghost" @click="closeRename">取消</button>
            <button class="btn btn-primary" @click="submitRename">保存修改</button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- 删除会话确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      title="对话"
      :message="`确定删除对话「${deleteSessionTarget?.title}」吗？`"
      :loading="deleteSessionLoading"
      @confirm="handleDeleteSessionConfirm"
      @cancel="deleteSessionTarget = null"
    />

  </div>
</template>

<script setup lang="ts">
import { useDocumentQAConversation } from '@/composables/useDocumentQAConversation'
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
  updateMessageRating,
  type ChatSessionInfo,
  type MessageInfo
} from '@/services/chat/chatApi'
import { submitQATask } from '@/services/chat/documentQAApi'
import { listCollections, type CollectionInfo } from '@/services/resource/collectionApi'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/configuration/embeddingModelApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/configuration/qaConfigApi'
import { getVectorDatabases, type VectorDatabase } from '@/services/configuration/vectorDatabaseApi'
import DocumentRetrievalLoadingItem from '@/components/chat/DocumentRetrievalLoadingItem.vue'
import DocumentRetrievalStreamItem from '@/components/chat/DocumentRetrievalStreamItem.vue'
import ChatMessage from '@/components/chat/ChatMessage.vue'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import { useQASessionStore, type SessionItem } from '@/stores/qaSessionStore'
import { DynamicScroller, DynamicScrollerItem } from 'vue-virtual-scroller'
import 'vue-virtual-scroller/dist/vue-virtual-scroller.css'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import { appStorage, STORAGE_KEYS } from '@/utils/storage'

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
  const raw = appStorage.getItem(STORAGE_KEYS.SELECTED_SESSION)
  if (!raw) return
  const parsed = Number(raw)
  if (!Number.isNaN(parsed) && parsed > 0) {
    selectedSessionId.value = parsed
  }
}

const persistSelectedSessionId = (sessionId: number | null) => {
  if (!sessionId) {
    appStorage.removeItem(STORAGE_KEYS.SELECTED_SESSION)
    return
  }
  appStorage.setItem(STORAGE_KEYS.SELECTED_SESSION, String(sessionId))
}

const saveLastQuestionCache = (sessionId: number, content: string) => {
  const payload: CachedQuestion = {
    sessionId,
    content,
    createdAt: Date.now()
  }
  appStorage.setItem(STORAGE_KEYS.LAST_QUESTION, JSON.stringify(payload))
}

const readLastQuestionCache = (): CachedQuestion | null => {
  const raw = appStorage.getItem(STORAGE_KEYS.LAST_QUESTION)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as CachedQuestion
    if (!parsed || typeof parsed.sessionId !== 'number' || typeof parsed.content !== 'string') {
      return null
    }
    // Discard stale cache older than 24 hours
    if (Date.now() - parsed.createdAt > 86_400_000) {
      appStorage.removeItem(STORAGE_KEYS.LAST_QUESTION)
      return null
    }
    return parsed
  } catch {
    return null
  }
}

const clearLastQuestionCache = () => {
  appStorage.removeItem(STORAGE_KEYS.LAST_QUESTION)
}

const savePendingQuestion = (sessionId: number, content: string) => {
  const payload: PendingQuestion = {
    sessionId,
    content,
    createdAt: Date.now()
  }
  appStorage.setItem(STORAGE_KEYS.PENDING_QUESTION, JSON.stringify(payload))
}

const readPendingQuestion = (): PendingQuestion | null => {
  const raw = appStorage.getItem(STORAGE_KEYS.PENDING_QUESTION)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as PendingQuestion
    if (!parsed || typeof parsed.sessionId !== 'number' || typeof parsed.content !== 'string') {
      return null
    }
    // Discard stale pending question older than 1 hour
    if (Date.now() - parsed.createdAt > 3_600_000) {
      appStorage.removeItem(STORAGE_KEYS.PENDING_QUESTION)
      return null
    }
    return parsed
  } catch {
    return null
  }
}

const clearPendingQuestion = () => {
  appStorage.removeItem(STORAGE_KEYS.PENDING_QUESTION)
}

// 部署类型
const deploymentTypes = [
  { value: 'local' as const, label: '本地' },
  { value: 'cloud' as const, label: '云端' }
]

// 向量数据库相关
const deploymentType = ref<'local' | 'cloud' | null>(null)
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDbId = ref<number | null>(null)
const selectedVectorDb = computed(() => 
  vectorDbs.value.find(db => db.id === selectedVectorDbId.value) || null
)
const loadingVectorDbs = ref(false)

// Collection 相关
const collections = ref<CollectionInfo[]>([])
const selectedCollectionName = ref('')
const selectedCollection = computed(() => 
  collections.value.find(c => c.name === selectedCollectionName.value) || null
)
const loadingCollections = ref(false)

// 嵌入模型
const embeddingModels = ref<EmbeddingModel[]>([])
const selectedEmbeddingModelId = ref<number | null>(null)
const selectedEmbeddingModel = computed(() => 
  embeddingModels.value.find(m => m.id === selectedEmbeddingModelId.value) || null
)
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

// 多 preset 支持
const availablePresets = ref<any[]>([])
const selectedPresetId = ref<string | null>(null)
const thinkingEnabled = ref<boolean>(false)

/** 从 preset 的 provider_extra 检测思考模式状态（兼容 Alibaba enable_thinking 和 DeepSeek/Bytedance/ZhipuAI thinking.type）*/
const detectThinkingFromPreset = (preset: any): boolean => {
  if (!preset?.thinking?.supported) return false
  const pe = preset.llm_parameters?.provider_extra
  if (!pe) return false
  if (typeof pe.enable_thinking === 'boolean') return pe.enable_thinking
  if (pe.thinking?.type === 'enabled') return true
  return false
}

watch(selectedPresetId, (newId) => {
  const preset = availablePresets.value.find((p: any) => p.id === newId)
  if (preset) {
    thinkingEnabled.value = detectThinkingFromPreset(preset)
  }
})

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
const fullSearchResultsCache = new Map<string, any>()
const retrievalDetailsCache = new Map<number, Array<Record<string, any>>>()

// UI 状态

const qaSessionStore = useQASessionStore()
const { sessions, selectedSessionId, sessionsLoading } = storeToRefs(qaSessionStore)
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
  const allEnabled = embeddingModels.value.filter(m => m.is_enabled)
  
  if (!selectedCollection.value || !selectedCollection.value.dimension) {
    return allEnabled
  }
  
  const collectionDimension = selectedCollection.value.dimension
  const filtered = allEnabled.filter(model =>
    model.dimensions && model.dimensions.includes(collectionDimension)
  )
  
  // 关键修复：如果过滤后为空，返回所有启用的模型作为兜底，避免用户无法选择
  return filtered.length > 0 ? filtered : allEnabled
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

const configStatusLabel = computed(() => {
  if (!isAuthenticated.value) return '登录后可用'
  if (knowledgeConfigLoading.value) return '正在准备'
  if (canAsk.value) return '可直接提问'
  return '需要手动配置'
})

const configStatusBadgeClass = computed(() => {
  if (!isAuthenticated.value) return 'chip-outline'
  if (knowledgeConfigLoading.value) return 'chip-accent'
  if (canAsk.value) return 'chip-success'
  return 'chip-warning'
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
  if (configSource.value === 'session_restored') return canAsk.value ? '已恢复当前会话的知识库配置，可直接提问。' : '已恢复部分会话配置，请在高级设置中补全知识库选择。'
  if (configSource.value === 'auto_default') return canAsk.value ? '已自动选择默认知识库，可直接提问。' : '已选择默认配置，请在高级设置中选择知识库集合。'
  if (configSource.value === 'manual_selected') return '当前使用手动选择的知识库配置。'
  if (canAsk.value) return '知识库配置已就绪，可直接提问。'
  return '当前没有可直接使用的知识库，请手动调整配置。'
})

const configStatusMessageClass = computed(() => {
  if (!isAuthenticated.value) return ''
  if (knowledgeConfigLoading.value) return ''
  if (canAsk.value) return ''
  return ''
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

const composerHintText = computed(() => {
  if (!isAuthenticated.value) {
    return '需要登录后才能使用知识问答。'
  }
  if (!canAsk.value) return loadingConfigHint.value
  return ''
})

const onComposerSend = (text: string) => {
  question.value = text
  handleAsk()
}

const pendingBannerText = computed(() => {
  if (!pendingQuestion.value) return ''
  const hasInterruptedDraft = Boolean(interruptedDraft.value?.answer || interruptedDraft.value?.reasoning)
  if (lastAbortReason.value === 'manual_stop') {
    return hasInterruptedDraft
      ? `你刚刚停止了本次生成，可继续补全这条回答：${pendingQuestion.value.content}`
      : `你刚刚停止了本次生成：${pendingQuestion.value.content}`
  }
  return hasInterruptedDraft
    ? `检测到上次生成中断，可继续补全这条回答：${pendingQuestion.value.content}`
    : `检测到上次生成中断：${pendingQuestion.value.content}`
})

const clearKnowledgeBaseSelection = () => {
  deploymentType.value = null
  selectedVectorDb.value = null
  selectedCollectionName.value = ''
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
    width += char.charCodeAt(0) <= 255 ? 1 : 2
  }
  return width
}

const truncateByDisplayWidth = (text: string, maxWidth: number) => {
  if (!text) return ''
  let width = 0
  let result = ''
  for (const char of text) {
    const charWidth = char.charCodeAt(0) <= 255 ? 1 : 2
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
  sessions.value = sortSessionsByIdDesc(
    sessions.value.map(session => (
      session.id === updated.id ? mapped : session
    ))
  )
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
    sessions.value = sortSessionsByIdDesc(
      [mapSession(created), ...sessions.value.filter(s => s.id !== created.id)]
    )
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

// ── 删除确认弹窗 ────────────────────────────────────────────────────────────
const showDeleteDialog = ref(false)
const deleteSessionTarget = ref<SessionItem | null>(null)
const deleteSessionLoading = ref(false)

const confirmDeleteSession = (session: SessionItem) => {
  closeSessionMenu()
  deleteSessionTarget.value = session
  showDeleteDialog.value = true
}

const handleDeleteSessionConfirm = async () => {
  const session = deleteSessionTarget.value
  if (!session) return
  deleteSessionLoading.value = true
  try {
    await deleteSession(session.id)
    sessions.value = sortSessionsByIdDesc(sessions.value.filter(s => s.id !== session.id))
    if (selectedSessionId.value === session.id) {
      selectedSessionId.value = sessions.value[0]?.id ?? null
      persistSelectedSessionId(selectedSessionId.value)
      if (selectedSessionId.value) {
        await loadSessionMessages(selectedSessionId.value)
      } else {
        chatHistory.value = []
        fullSearchResultsCache.clear()
        retrievalDetailsCache.clear()
      }
    }
    showDeleteDialog.value = false
    deleteSessionTarget.value = null
  } catch (error: any) {
    toast.error(error.message || '删除会话失败')
  } finally {
    deleteSessionLoading.value = false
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
  metadata: session.metadata || {},
  updated_at: formatSessionTime(session.updated_at)
})

const sortSessionsByIdDesc = (items: SessionItem[]) => [...items].sort((a, b) => b.id - a.id)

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
    sessions.value = sortSessionsByIdDesc(res.items.map(mapSession))
    // 始终进入最新会话，忽略 localStorage 里的旧会话
    const targetSessionId = res.items.length > 0 ? res.items[0].id : null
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
        searchResults: search,
        qaStats: stats,
        feedback: msg.rating === true ? 'up' : msg.rating === false ? 'down' : null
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

const INITIAL_MESSAGE_PAGE_SIZE = 5
const LOAD_MORE_MESSAGE_PAGE_SIZE = 20
const NAVIGATE_MESSAGE_PAGE_SIZE = 60

const loadQuestionIndex = async (sessionId: number) => {
  questionIndexSessionId.value = sessionId
  questionIndexLoading.value = true
  questionIndex.value = []
  questionIndexHasMore.value = false
  questionIndexNextBeforeId.value = null
  try {
    const pageSize = 200
    let beforeId: number | null | undefined = null
    let hasMore = true
    let merged: Array<{ id: number; content: string }> = []

    while (hasMore) {
      const res = await listQuestions(sessionId, pageSize, beforeId)
      if (questionIndexSessionId.value !== sessionId) return
      merged = mergeQuestionIndex([
        ...merged,
        ...res.items.map(item => ({ id: item.id, content: item.content }))
      ])
      hasMore = !!res.has_more
      beforeId = res.next_before_id ?? null
    }

    questionIndex.value = merged
    questionIndexHasMore.value = false
    questionIndexNextBeforeId.value = null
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

const loadSessionMessages = async (sessionId: number, scrollBehavior: 'last_question' | 'bottom' = 'last_question') => {
  // Clear stale state immediately so the previous session's data never flashes
  // while the API request is in flight.
  chatHistory.value = []
  fullSearchResultsCache.clear()
  retrievalDetailsCache.clear()
  hasMoreMessages.value = false
  nextBeforeId.value = null
  questionIndex.value = []
  questionIndexSessionId.value = sessionId
  questionIndexHasMore.value = false
  questionIndexNextBeforeId.value = null
  questionIndexLoaded.value = false

  try {
    const res = await listMessages(sessionId, 1, INITIAL_MESSAGE_PAGE_SIZE, null)
    chatHistory.value = mapMessagesToHistory(res.items)
    hasMoreMessages.value = !!res.has_more
    nextBeforeId.value = res.next_before_id ?? null
    void loadQuestionIndex(sessionId)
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
    if (scrollBehavior === 'last_question') {
      await scrollToLastQuestion()
    } else {
      await scrollToBottom()
    }
    // Check if there's a background task still running for this session
    // (e.g. the user refreshed the page mid-generation)
    void checkAndReconnectTask(sessionId)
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
    const res = await listMessages(selectedSessionId.value, 1, LOAD_MORE_MESSAGE_PAGE_SIZE, beforeId)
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

const AUTO_SCROLL_THRESHOLD = 120
const isUserNearBottom = ref(true)
let scrollThrottleTimer: ReturnType<typeof setTimeout> | null = null
let lastAutoScrollTop = 0

const handleChatScroll = () => {
  const scrollEl = getChatScrollEl()
  if (!scrollEl) return
  scrollTop.value = scrollEl.scrollTop
  const { scrollHeight, clientHeight } = scrollEl
  const distanceFromBottom = scrollHeight - (scrollTop.value + clientHeight)
  showScrollToBottom.value = distanceFromBottom > AUTO_SCROLL_THRESHOLD
  // Detect whether the scroll was initiated by user (not auto-scroll)
  const isAutoScroll = Math.abs(scrollTop.value - lastAutoScrollTop) < 5
  isUserNearBottom.value = distanceFromBottom <= AUTO_SCROLL_THRESHOLD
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
    lastAutoScrollTop = scrollEl.scrollTop
  }
  showScrollToBottom.value = false
  isUserNearBottom.value = true
}

const scrollToLastQuestion = async () => {
  await nextTick()
  await waitForScrollerPaint()
  const lastQuestionIndex = scrollerItems.value.reduce((idx, item, i) =>
    item.type === 'question' ? i : idx, -1)
  if (lastQuestionIndex < 0) return
  const scroller = chatContainer.value as any
  if (scroller && typeof scroller.scrollToItem === 'function') {
    scroller.scrollToItem(lastQuestionIndex)
  }
  const scrollEl = getChatScrollEl()
  if (scrollEl) {
    lastAutoScrollTop = scrollEl.scrollTop
  }
  showScrollToBottom.value = true
  isUserNearBottom.value = false
}


const ensureSessionId = async (questionText: string) => {
  if (selectedSessionId.value) return selectedSessionId.value
  const title = buildSessionTitleFromContext({ question: questionText })
  const created = await createSession({ title: title || '新对话' })
  selectedSessionId.value = created.id
  sessions.value = sortSessionsByIdDesc(
    [mapSession(created), ...sessions.value.filter(s => s.id !== created.id)]
  )
  return created.id
}

// 方法
const setDeploymentType = (type: 'local' | 'cloud') => {
  deploymentType.value = deploymentType.value === type ? null : type
  handleDeploymentTypeChange()
}

const handleDeploymentTypeChange = () => {
  markConfigAsManual()
  selectedVectorDbId.value = null
  selectedCollectionName.value = ''
  selectedEmbeddingModelId.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  question.value = ''
}

const handleVectorDbChange = async () => {
  markConfigAsManual()
  selectedCollectionName.value = ''
  selectedEmbeddingModelId.value = null
  selectedDimension.value = null
  collections.value = []
  searchResults.value = null
  await loadCollections()
}

const handleCollectionChange = () => {
  markConfigAsManual()
  searchResults.value = null

  if (!selectedCollection.value) {
    selectedEmbeddingModel.value = null
    selectedDimension.value = null
    return
  }

  const collectionDimension = selectedCollection.value.dimension
  selectedDimension.value = collectionDimension

  // 尝试自动匹配维度兼容的模型
  let matchedModel: EmbeddingModel | null = null
  
  if (collectionDimension) {
    // 优先寻找完全匹配的模型（包括提供商和名称）
    const storedModel = selectedCollection.value.embedding_models_used?.primary
    if (storedModel) {
      matchedModel = embeddingModels.value.find(model =>
        model.provider === storedModel.provider &&
        model.model_name === storedModel.model_name &&
        model.dimensions.includes(collectionDimension)
      ) || null
    }

    // 回退 1：任意维度匹配的已启用模型
    if (!matchedModel) {
      matchedModel = embeddingModels.value.find(model =>
        model.dimensions.includes(collectionDimension)
      ) || null
    }
  }

  // 回退 2：如果没有维度匹配的，选中第一个可用的（虽然可能失败，但提供了初始值）
  if (!matchedModel && embeddingModels.value.length > 0) {
    matchedModel = embeddingModels.value[0]
  }

  if (matchedModel) {
    selectedEmbeddingModelId.value = matchedModel.id
    if (!isApplyingAutoConfig.value) {
      if (collectionDimension && (!matchedModel.dimensions || !matchedModel.dimensions.includes(collectionDimension))) {
        toast.warning(`警告：模型维度与集合维度 (${collectionDimension}) 不匹配`)
      } else {
        toast.info(`已自动匹配嵌入模型: ${matchedModel.model_display_name}`)
      }
    }
  }
}

const handleEmbeddingModelChange = () => {
  markConfigAsManual()
  searchResults.value = null
  if (selectedEmbeddingModel.value && selectedCollection.value && selectedCollection.value.dimension) {
    if (!selectedEmbeddingModel.value.dimensions.includes(selectedCollection.value.dimension)) {
      toast.warning(`警告：模型维度与集合维度不匹配`)
    }
    selectedDimension.value = selectedCollection.value.dimension
  }
}

// 加载数据
const loadVectorDatabases = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success && res.data) {
      vectorDbs.value = res.data.items.filter((db: any) => db.enable)
    }
  } catch (error: any) {
    console.error('[DB加载失败]', error)
    toast.error('加载向量数据库失败')
  } finally {
    loadingVectorDbs.value = false
  }
}

const loadEmbeddingModels = async () => {
  loadingEmbeddingModels.value = true
  try {
    const res = await getEmbeddingModels(1, 100)
    if (res.success && res.data) {
      const all = Array.isArray(res.data) ? res.data : (res.data.items || [])
      embeddingModels.value = all.filter((model: any) => model.is_enabled)
      console.log(`[模型加载成功] 总数=${all.length} 已启用=${embeddingModels.value.length}`)
    }
  } catch (error: any) {
    console.error('[模型加载失败]', error)
    toast.error('加载嵌入模型失败')
  } finally {
    loadingEmbeddingModels.value = false
  }
}

const loadCollections = async () => {
  if (!selectedVectorDbId.value) return
  loadingCollections.value = true
  try {
    const db = vectorDbs.value.find(d => d.id === selectedVectorDbId.value)
    if (!db) return
    const res = await listCollections(db.provider, db.vector_db_name, 1, 100)
    if (res.success && res.data) {
      collections.value = res.data.items || []
      if (collections.value.length > 0) {
        if (!selectedCollectionName.value) {
          selectedCollectionName.value = collections.value[0].name
          handleCollectionChange()
        }
      }
    }
  } catch (error: any) {
    console.error('[集合加载失败]', error)
    toast.error('加载集合列表失败')
  } finally {
    loadingCollections.value = false
  }
}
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
      // 设置 LLM 配置（兼容旧格式）
      llmConfig.value = {
        llm_provider: res.data.llm_config?.provider,
        llm_model: res.data.llm_config?.model_name,
        llm_parameters: res.data.answer_llm_config?.llm_parameters || {}
      }
      // 加载 preset 列表
      const presets = res.data.answer_llm_config?.presets || []
      availablePresets.value = presets
      if (presets.length > 0) {
        const defaultPreset = presets.find((p: any) => p.is_default) ?? presets[0]
        selectedPresetId.value = defaultPreset.id
        thinkingEnabled.value = detectThinkingFromPreset(defaultPreset)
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
  router.push('/configuration/qa-defaults')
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
  // LLM 配置（preset 模式优先，无 presets 时回退到旧格式）
  ...(availablePresets.value.length > 0
    ? {
        preset_id: selectedPresetId.value,
        thinking_enabled: thinkingEnabled.value,
      }
    : llmConfig.value),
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
  selectedVectorDbId.value = matchedDb.id

  // 2. 加载集合并匹配
  await loadCollections()

  const matchedCollection = collections.value.find(c => c.name === config.collection_name)
  if (matchedCollection) {
    selectedCollectionName.value = matchedCollection.name
    handleCollectionChange()
  } else if (collections.value.length > 0) {
    selectedCollectionName.value = collections.value[0].name
    handleCollectionChange()
  } else {
    return false
  }

  // 3. 匹配嵌入模型
  const dimension = config.dimension || selectedCollection.value?.dimension
  if (dimension) {
    // 优先匹配上次使用的模型
    const matchedModel = embeddingModels.value.find(
      m => m.provider === config.embedding_provider &&
           m.model_name === config.embedding_model &&
           m.dimensions && m.dimensions.includes(dimension)
    )
    if (matchedModel) {
      selectedEmbeddingModelId.value = matchedModel.id
      selectedDimension.value = dimension
    }
  }

  return true
}

const applyDefaultKnowledgeBase = async (): Promise<boolean> => {
  clearKnowledgeBaseSelection()
  
  if (vectorDbs.value.length === 0) return false

  // 1. 尝试找到第一个有可用集合的已启用数据库
  const enabledDbs = vectorDbs.value.filter(db => db.enable)
  if (enabledDbs.length === 0) return false

  let firstEnabledDb: VectorDatabase | null = null
  
  for (const db of enabledDbs) {
    if (!firstEnabledDb) firstEnabledDb = db
    
    selectedVectorDbId.value = db.id
    deploymentType.value = db.is_local ? 'local' : 'cloud'
    
    await loadCollections()
    
    if (collections.value.length > 0) {
      // 成功自动选中：loadCollections 内部已自动选中第一个集合并触发联动
      return true
    }
  }

  // 所有已启用数据库均无 collection，无法自动配置完整检索条件
  return false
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
      rerank_score: item.rerank_score,
      custom_fields: item.custom_fields ? {
        grading_label: item.custom_fields.grading_label,
        grading_score: item.custom_fields.grading_score,
        parent_injected: item.custom_fields.parent_injected,
        child_content: item.custom_fields.child_content,
        chunk_level: item.custom_fields.chunk_level,
      } : undefined,
    }))
  }
}

const toggleAnswerFeedback = async (answerIndex: number | undefined, type: 'up' | 'down') => {
  if (typeof answerIndex !== 'number') return
  const msg = chatHistory.value[answerIndex]
  if (!msg || msg.type !== 'answer') return
  const current = msg.feedback
  const next = current === type ? null : type
  msg.feedback = next
  if (next) {
    toast.success(next === 'up' ? '已点赞' : '已点踩')
  }
  if (msg.id && selectedSessionId.value) {
    try {
      await updateMessageRating(
        selectedSessionId.value,
        msg.id,
        next === 'up' ? true : next === 'down' ? false : null
      )
    } catch {
      // 持久化失败不影响 UI，静默处理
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

const submitQuestion = async (request: any, userClientId: string, persistUser: boolean) => {
  return await submitQATask(request, userClientId, persistUser)
}

const onStreamDone = async (sessionId: number) => {
  await loadSessionMessages(sessionId, 'bottom')
}

const {
  isProcessing,
  currentStreamAnswer,
  currentStreamReasoning,
  currentStreamSearchResults,
  showCurrentStreamResults,
  currentStreamSteps,
  streamElapsedSeconds,
  pendingQuestion,
  interruptedDraft,
  lastAbortReason,
  currentStreamSessionId,
  toggleCurrentStreamResults,
  abortCurrentStream,
  handleAsk,
  stopGenerating,
  regenerateAnswer,
  resumePendingQuestion,
  regeneratePendingQuestion: regeneratePendingQuestionBase,
  checkAndReconnectTask,
} = useDocumentQAConversation({
  isAuthenticated,
  canSubmit,
  selectedSessionId,
  chatHistory,
  question,
  textareaRef,
  buildRequestPayload,
  ensureSessionId,
  submitQuestion,
  onStreamDone,
  persistUserMessage,
  persistAssistantMessage,
  saveSessionConfig,
  maybeRefreshSessionTitle,
  summarizeSearchResults,
  saveLastQuestionCache,
  savePendingQuestion,
  readPendingQuestion,
  clearPendingQuestion,
  generateClientMessageId,
  makeMessageKey,
  cloneIfDefined,
  isSameRequestConfig,
  fullSearchResultsCache,
  toast,
  onUnauthenticated: () => {
    router.push('/login')
  }
})

// Auto-scroll during streaming: follow new content unless user scrolled up
let autoScrollRAF: number | null = null
watch(
  () => currentStreamAnswer.value.length + currentStreamReasoning.value.length,
  () => {
    if (!isProcessing.value || !isUserNearBottom.value) return
    if (autoScrollRAF !== null) return
    autoScrollRAF = requestAnimationFrame(() => {
      autoScrollRAF = null
      if (!isProcessing.value || !isUserNearBottom.value) return
      const scrollEl = getChatScrollEl()
      if (scrollEl) {
        scrollEl.scrollTop = scrollEl.scrollHeight
        lastAutoScrollTop = scrollEl.scrollTop
      }
    })
  }
)

// Scroll to bottom when a new question starts streaming
watch(isProcessing, (val) => {
  if (val) {
    nextTick(() => scrollToBottom())
  }
})

// Scroll when search results appear (causes height jump)
watch(currentStreamSearchResults, (val) => {
  if (val && isProcessing.value && isUserNearBottom.value) {
    nextTick(() => scrollToBottom())
  }
})

const regeneratePendingQuestion = async () => {
  if (!pendingQuestion.value || !selectedSessionId.value) return
  if (!selectedVectorDb.value || !selectedCollection.value || !selectedEmbeddingModel.value) {
    toast.warning('请先完成知识库配置后再重新生成')
    return
  }
  await regeneratePendingQuestionBase()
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
const isQuestionNavOpen = ref(false)
let questionNavCloseTimer: ReturnType<typeof setTimeout> | null = null

// 高亮显示的文档索引
const highlightedDocIndex = ref<number | null>(null)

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

const clearQuestionNavCloseTimer = () => {
  if (questionNavCloseTimer) {
    clearTimeout(questionNavCloseTimer)
    questionNavCloseTimer = null
  }
}

const handleQuestionNavEnter = () => {
  clearQuestionNavCloseTimer()
  isQuestionNavOpen.value = true
  ensureQuestionIndexLoaded()
}

const handleQuestionNavLeave = () => {
  clearQuestionNavCloseTimer()
  questionNavCloseTimer = setTimeout(() => {
    isQuestionNavOpen.value = false
    questionNavCloseTimer = null
  }, 160)
}

const getItemSizeDependencies = (item: ChatMessage) => {
  if (item.type === 'stream') {
    return [
      currentStreamAnswer.value.length,
      currentStreamReasoning.value.length,
      currentStreamSearchResults.value?.results?.length || 0,
      showCurrentStreamResults.value
    ]
  }
  if (item.type === 'answer') {
    return [
      item.content.length,
      item.reasoningContent?.length || 0,
      item.searchResults?.results?.length || 0,
      item.showResults,
      item.loadingResults,
      item.showReasoning,
      !!item.html
    ]
  }
  if (item.type === 'question') {
    return [item.content.length]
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
    const res = await listMessages(selectedSessionId.value, 1, NAVIGATE_MESSAGE_PAGE_SIZE, nextBeforeId.value)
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
    score: item.score,
    custom_fields: {
      grading_label: item.grading_label ?? undefined,
      grading_score: item.grading_score ?? undefined,
      chunk_level: item.chunk_level ?? undefined,
      parent_id: item.parent_id ?? undefined,
      child_content: item.child_content ?? undefined,
    }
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

onMounted(async () => {
  refreshAuthState()
  restoreSelectedSessionId()
  await loadSessions()
  if (!isAuthenticated.value) return
  
  initializingKnowledgeConfig.value = true
  isApplyingAutoConfig.value = true
  
  try {
    // 并行加载核心资源
    await Promise.all([
      loadVectorDatabases(),
      loadEmbeddingModels(),
      loadQAConfigDefaults()
    ])

    const currentSession = selectedSessionId.value
      ? sessions.value.find(s => s.id === selectedSessionId.value) ?? null
      : null
    await syncKnowledgeConfigState(currentSession)
  } finally {
    isApplyingAutoConfig.value = false
    initializingKnowledgeConfig.value = false
  }
})
</script>

<style scoped>
/* 自定义滚动条样式 */
.flex-1.overflow-y-auto {
  scrollbar-width: thin;
  scrollbar-color: var(--ink-200) transparent;
}

.flex-1.overflow-y-auto::-webkit-scrollbar {
  width: 4px;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-track {
  background: transparent;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-thumb {
  background: var(--ink-200);
  border-radius: 2px;
}

.flex-1.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: var(--ink-300);
}

/* Shimmer 波浪动画 */
@keyframes shimmer {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}

@keyframes fadeUp {
  0% { opacity: 0; transform: translateY(6px); }
  100% { opacity: 1; transform: translateY(0); }
}

.page-fade-in {
  animation: fadeUp 360ms ease-out;
}

.session-skeleton {
  position: relative;
  overflow: hidden;
  border-radius: var(--radius-md);
  background: var(--ink-50);
}

.session-skeleton::after {
  content: "";
  position: absolute;
  top: 0;
  left: -100%;
  width: 140%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.4), transparent);
  animation: shimmer 1.4s infinite;
}

.session-menu {
  position: absolute;
  right: 8px;
  top: 42px;
  min-width: 120px;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
  padding: 4px;
  z-index: 1000;
}

.session-menu-fixed {
  position: fixed;
  width: max-content;
}

.session-menu-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: var(--fg-default);
  transition: background-color 0.12s;
  background: transparent;
}

.session-menu-item:hover {
  background: var(--ink-100);
}

.session-menu-item.danger:hover {
  background: var(--error-50);
  color: var(--error-600);
}

.scroll-to-bottom {
  position: absolute;
  right: 24px;
  bottom: 120px;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--ink-950);
  color: var(--ink-0);
  box-shadow: var(--shadow-md);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 20;
  transition: transform 0.2s;
}

.scroll-to-bottom:hover {
  transform: translateY(-2px);
}

/* Contextual sidebar navigation */
.context-nav {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  z-index: 18;
  padding-left: 16px;
}

.context-nav-tab {
  width: 32px;
  height: 72px;
  border-radius: 14px;
  background: var(--bg-surface);
  border: 1px solid var(--border-soft);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
}

.context-nav-bridge {
  position: absolute;
  top: 50%;
  right: 32px;
  transform: translateY(-50%);
  width: 20px;
  height: 160px;
  background: transparent;
}

.context-nav-tab-line {
  width: 12px;
  height: 2px;
  background: var(--ink-200);
  border-radius: 1px;
}

.context-nav-panel {
  position: absolute;
  right: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-right: 2px;
  width: 220px;
  max-height: 300px;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  padding: 8px;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.16s ease, transform 0.16s ease;
}

.context-nav-open .context-nav-panel {
  opacity: 1;
  pointer-events: auto;
  transform: translateY(-50%) translateX(-4px);
}

.context-nav-list {
  max-height: 280px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.context-nav-item {
  text-align: left;
  width: 100%;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: var(--fg-muted);
  line-height: 1.35;
  transition: background 0.1s, color 0.1s;
  background: transparent;
}

.context-nav-item:hover, .context-nav-item.active {
  background: var(--ink-50);
  color: var(--accent-700);
}

.context-nav-text {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-nav-loading {
  text-align: center;
  font-size: 11px;
  color: var(--fg-subtle);
  padding: 8px;
}
</style>
