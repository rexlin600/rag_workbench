<template>
  <main class="conversation-page" :style="{ '--composer-clearance': composerClearance }">
    <header class="conversation-header">
      <div class="conversation-title"><FileText :size="18" /><span>{{ knowledgeBaseName }}</span></div>
      <button class="workflow-action" type="button" @click="showWorkflow = true">流程编排</button>
    </header>
    <section v-if="error" class="error-banner" role="alert">{{ error }} <RouterLink to="/qa-config/chat">前往问答编排</RouterLink></section>

    <section ref="messagesEl" class="conversation-scroll" aria-live="polite" :aria-busy="streaming">
      <div class="conversation-column">
        <div v-if="messages.length === 0" class="welcome-state"><Sparkles :size="25" /><h1>有什么可以帮你的？</h1><p>{{ ready ? '我会基于「' + knowledgeBaseName + '」回答，并显示可追溯的原文证据。' : '正在加载知识空间配置…' }}</p></div>
        <template v-for="message in messages" :key="message.id">
          <article v-if="message.role === 'user'" class="user-turn">
            <p>{{ message.content }}</p>
            <div class="turn-actions user-actions"><time>{{ formatTime(message.createdAt) }}</time><button class="icon-button" title="复制问题" @click="copyText(message.content)"><Copy :size="16" /></button><button class="icon-button" title="重新编辑问题" @click="editQuestion(message)"><Pencil :size="16" /></button></div>
          </article>
          <article v-else class="assistant-turn">
            <section v-if="shouldShowReasoning(message)" class="reasoning-card" :class="{ streaming: isProcessingMessage(message) }" role="status" aria-atomic="true">
              <button class="reasoning-toggle" type="button" :aria-expanded="message.reasoningExpanded ?? false" @click="message.reasoningExpanded = !message.reasoningExpanded">
                <span class="reasoning-mark" aria-hidden="true"><Sparkles :size="16" /><span v-if="isProcessingMessage(message)" /></span>
                <span class="reasoning-heading">{{ reasoningLabel(message) }}</span>
                <span v-if="showProcessSteps(message)" class="process-steps" aria-hidden="true">
                  <span v-for="event in message.processEvents" :key="event.id" class="process-step" :class="event.status"><i />{{ event.label }}</span>
                </span>
                <span v-else-if="isWaitingForThought(message)" class="thinking-dots" aria-label="正在思考中"><i /><i /><i /></span>
                <span v-if="message.reasoningContent && !isProcessingMessage(message)" class="reasoning-duration">（用时 {{ reasoningDuration(message) }}）</span>
                <ChevronRight :size="15" :class="{ rotated: message.reasoningExpanded }" />
              </button>
              <div v-if="message.reasoningExpanded && message.reasoningContent" class="reasoning-body">
                <MarkdownPreview :content="message.reasoningContent" :streaming="isProcessingMessage(message)" @citation-click="openReference(message, $event - 1)" />
              </div>
            </section>
            <div v-if="message.content" class="assistant-content">
              <MarkdownPreview :content="message.content" :streaming="isProcessingMessage(message)" @citation-click="openReference(message, $event - 1)" />
            </div>
            <div v-if="message.content" class="turn-actions assistant-actions">
              <button class="icon-button" title="复制回答" @click="copyText(message.content)"><Copy :size="16" /></button>
              <button class="icon-button" :class="{ active: message.feedback === 'up' }" title="赞同回答" @click="setFeedback(message, 'up')"><ThumbsUp :size="16" /></button>
              <button class="icon-button" :class="{ active: message.feedback === 'down' }" title="不满意回答" @click="setFeedback(message, 'down')"><ThumbsDown :size="16" /></button>
              <span v-if="message.usage?.total_tokens" class="usage">{{ message.usage.total_tokens.toLocaleString() }} tokens</span>
            </div>
          </article>
        </template>
      </div>
    </section>

    <div ref="composerDockEl" class="composer-dock">
      <ChatComposer v-model="question" :disabled="!ready" :is-processing="streaming" :models="availableLLMs"
        :selected-model-id="selectedModelId" :thinking-enabled="thinkingEnabled" :chips="[]"
        placeholder="询问知识库中的任何内容" @send="send" @stop="stop"
        @update:selected-model-id="selectAnswerModel" @update:thinking-enabled="thinkingEnabled = $event" />
    </div>

    <Transition name="panel">
      <aside
        v-if="activeReference"
        class="evidence-panel"
        role="dialog"
        aria-modal="true"
        aria-label="原文证据"
      >
        <div class="evidence-head">
          <div class="evidence-title-area">
            <div class="evidence-badge-tag">
              <BookOpen :size="14" />
              <span>原文证据</span>
            </div>
            <span v-if="activeRefCitationNum" class="citation-index-badge">
              [{{ activeRefCitationNum }}]
            </span>
            <div v-if="activeRefList.length > 1" class="ref-pagination">
              <button
                class="ref-page-btn"
                :disabled="activeRefIndex <= 0"
                title="查看上一条证据"
                @click="prevRef"
              >
                <ChevronLeft :size="14" />
              </button>
              <span class="ref-page-info">{{ activeRefIndex + 1 }} / {{ activeRefList.length }}</span>
              <button
                class="ref-page-btn"
                :disabled="activeRefIndex >= activeRefList.length - 1"
                title="查看下一条证据"
                @click="nextRef"
              >
                <ChevronRight :size="14" />
              </button>
            </div>
          </div>
          <div class="evidence-actions">
            <button
              class="icon-action-btn"
              :class="{ copied: isRefCopied }"
              :title="isRefCopied ? '已复制原文' : '复制原文'"
              @click="copyReferenceText"
            >
              <Check v-if="isRefCopied" :size="14" class="success-icon" />
              <Copy v-else :size="14" />
              <span>{{ isRefCopied ? '已复制' : '复制' }}</span>
            </button>
            <button
              class="icon-close-btn"
              title="关闭 (Esc)"
              @click="closeReference"
            >
              <X :size="16" />
            </button>
          </div>
        </div>

        <div class="evidence-meta">
          <div class="evidence-meta-left">
            <div class="meta-pill doc-pill" :title="activeReference.document_id || activeReference.reference_id">
              <FileText :size="13" />
              <span class="meta-doc-name">{{ formatDocLabel(activeReference) }}</span>
            </div>
            <div
              v-if="activeReference.score != null"
              class="meta-pill score-pill"
              :class="scoreLevelClass(activeReference.score)"
            >
              <Sparkles :size="12" />
              <span>相关度 {{ Number(activeReference.score).toFixed(3) }}</span>
            </div>
          </div>
          <span v-if="refContentText" class="meta-word-count">
            共 {{ refContentText.length }} 字
          </span>
        </div>

        <div class="evidence-body">
          <div v-if="refContentText" class="evidence-content-card">
            <p
              v-for="(paragraph, pIdx) in formattedParagraphs"
              :key="pIdx"
              class="evidence-paragraph"
            >
              {{ paragraph }}
            </p>
          </div>
          <div v-else class="evidence-empty">
            该引用未返回可展示的原文内容。
          </div>
        </div>
      </aside>
    </Transition>
    <Dialog v-model:visible="showWorkflow" title="当前问答流程编排" width="max-w-6xl" :close-on-click-outside="true">
      <div class="workflow-dialog-chart"><RagFlowChart :config-id="config?.id ? Number(config.id) : null" /></div>
    </Dialog>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { BookOpen, Check, ChevronLeft, ChevronRight, Copy, FileText, Pencil, Sparkles, ThumbsDown, ThumbsUp, X } from 'lucide-vue-next'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import Dialog from '@/components/ui/Dialog.vue'
import MarkdownPreview from '@/components/chat/MarkdownPreview.vue'
import RagFlowChart from '@/components/workflow/RagFlowChart.vue'
import { getEmbeddingModels, type EmbeddingModel } from '@/services/ai-config/embeddingModelApi'
import { getLLMConfigs, type LLMConfig } from '@/services/ai-config/llmConfigApi'
import { documentQAStream, type DocumentQAReference, type DocumentQAResponseData } from '@/services/chat/documentQAApi'
import { getQAConfigDefaults, type QAConfigDefaults } from '@/services/qa-config/chatConfigApi'
import { isContextRefuseAnswer, repairAnswerCitations } from '@/utils/citationRepair'

type Trace = { retrieval_query?: string; stages?: Record<string, unknown> }
type ProcessEvent = { id: string; label: string; detail?: string; status: 'active' | 'complete' }
type ProgressPayload = { phase?: string; status?: 'start' | 'end'; detail?: string }
type ChatMessage = { id: string; role: 'user' | 'assistant'; content: string; createdAt: number; references?: DocumentQAReference[]; trace?: Trace; usage?: Record<string, number>; latencyMs?: number; reasoningContent?: string; processEvents?: ProcessEvent[]; processExpanded?: boolean; reasoningExpanded?: boolean; reasoningStartedAt?: number; reasoningEndedAt?: number; awaitingReasoning?: boolean; feedback?: 'up' | 'down' }
const config = ref<QAConfigDefaults | null>(null)
const embedding = ref<EmbeddingModel | null>(null)
const messages = ref<ChatMessage[]>([])
const question = ref('')
const error = ref('')
const streaming = ref(false)
const availableLLMs = ref<LLMConfig[]>([])
const selectedModelId = ref<number | null>(null)
const thinkingEnabled = ref(false)
const showWorkflow = ref(false)
const messagesEl = ref<HTMLElement | null>(null)
const activeReference = ref<DocumentQAReference | null>(null)
const activeRefCitationNum = ref<string>('')
const activeRefList = ref<DocumentQAReference[]>([])
const activeRefIndex = ref<number>(0)
const isRefCopied = ref(false)
let copyTimer: ReturnType<typeof setTimeout> | null = null
let controller: AbortController | null = null
const ready = computed(() => Boolean(config.value?.knowledge_base && embedding.value))
const knowledgeBaseName = computed(() => config.value?.knowledge_base?.collection_name || '知识问答')

function defaultThinkingEnabled(model?: LLMConfig | null) {
  if (!model?.supports_reasoning) return false
  const extra = model.provider_extra || {}
  if (typeof extra.enable_thinking === 'boolean') return extra.enable_thinking
  return Boolean(extra.thinking && typeof extra.thinking === 'object' && (extra.thinking as Record<string, unknown>).type === 'enabled')
}

function selectAnswerModel(id: number | null) {
  selectedModelId.value = id
  thinkingEnabled.value = defaultThinkingEnabled(availableLLMs.value.find(item => item.id === id))
}

async function loadConfig() {
  try {
    const [configResponse, embeddingResponse, llmResponse] = await Promise.all([getQAConfigDefaults(), getEmbeddingModels(), getLLMConfigs()])
    config.value = configResponse.data
    embedding.value = embeddingResponse.data.items.find(item => item.id === config.value?.knowledge_base?.embedding_config_id) || null
    availableLLMs.value = llmResponse.data.items.filter(item => item.is_enabled)
    selectedModelId.value = availableLLMs.value.some(item => item.id === config.value?.answer_llm_config?.llm_config_id)
      ? config.value?.answer_llm_config?.llm_config_id || null
      : availableLLMs.value[0]?.id || null
    thinkingEnabled.value = defaultThinkingEnabled(availableLLMs.value.find(item => item.id === selectedModelId.value))
    if (!config.value?.knowledge_base || !embedding.value) error.value = '默认知识空间或其嵌入模型尚未配置完成。'
  } catch (cause: any) { error.value = cause?.message || '无法加载问答默认配置。' }
}
function scrollToBottom(behavior: ScrollBehavior = 'smooth') { void nextTick().then(() => messagesEl.value?.scrollTo({ top: messagesEl.value.scrollHeight, behavior })) }
function formatDuration(ms: number) { return ms < 1000 ? Math.max(1, Math.round(ms)) + ' ms' : (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + ' 秒' }
function formatTime(time: number) { return new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit' }).format(time) }
function isProcessingMessage(message: ChatMessage) { return streaming.value && messages.value.at(-1)?.id === message.id }
function showProcessSteps(message: ChatMessage) { return isProcessingMessage(message) && !message.awaitingReasoning && !message.reasoningContent && !message.content && Boolean(message.processEvents?.length) }
function isWaitingForThought(message: ChatMessage) { return isProcessingMessage(message) && (message.awaitingReasoning || Boolean(message.reasoningContent)) && !message.content }
function shouldShowReasoning(message: ChatMessage) { return isProcessingMessage(message) || Boolean(message.reasoningContent) || showProcessSteps(message) || isWaitingForThought(message) }
function reasoningLabel(message: ChatMessage) {
  if (!isProcessingMessage(message)) return '已思考'
  if (isWaitingForThought(message)) return '正在思考中'
  return message.processEvents?.[0]?.id === 'preparing' ? '正在准备' : '正在思考'
}
function reasoningDuration(message: ChatMessage) { return formatDuration((message.reasoningEndedAt || Date.now()) - (message.reasoningStartedAt || message.createdAt)) }
function addProcessEvent(message: ChatMessage, event: ProcessEvent) {
  const existing = message.processEvents?.find(item => item.id === event.id)
  if (existing) Object.assign(existing, event)
  else message.processEvents?.push(event)
}
const PROCESS_LABELS: Record<string, string> = {
  intent: '意图识别', query_plan: '检索规划', graph_retrieval: '图检索', dense_retrieval: '向量检索',
  sparse_retrieval: '稀疏检索', rrf_fusion: 'RRF 融合', rerank: '精排', top_k: '证据筛选',
}
function applyProcessProgress(message: ChatMessage, payload: ProgressPayload) {
  const id = payload.phase
  if (!id) return
  const label = PROCESS_LABELS[id] || id
  message.processEvents = message.processEvents?.filter(event => event.id !== 'preparing')
  if (payload.status === 'start') {
    addProcessEvent(message, { id, label, detail: payload.detail, status: 'active' })
    return
  }
  const event = message.processEvents?.find(item => item.id === id)
  if (event) Object.assign(event, { detail: payload.detail || event.detail, status: 'complete' })
  else addProcessEvent(message, { id, label, detail: payload.detail, status: 'complete' })
}
function appendReasoning(message: ChatMessage, content: unknown) {
  if (typeof content !== 'string' || !content) return
  message.reasoningContent = (message.reasoningContent || '') + content
}
function chunkReasoningContent(chunk: { content?: string; data?: unknown }, includeContent = false) {
  if (chunk.data && typeof chunk.data === 'object') {
    const data = chunk.data as Record<string, unknown>
    const embedded = data.reasoning_content || data.thought_content || data.reasoning || data.thought || data.delta
    if (typeof embedded === 'string') return embedded
  }
  return includeContent && typeof chunk.content === 'string' ? chunk.content : ''
}
function attachInlineCitations(content: string, references?: DocumentQAReference[]) {
  const repaired = repairAnswerCitations(content)
  if (!repaired || isContextRefuseAnswer(repaired) || !references?.length || /\[doc:\d+\]/i.test(repaired)) return repaired
  // Fallback only for models that ignored the citation instruction. The markers remain
  // part of the answer (rather than a detached source list) and open the same evidence drawer.
  return `${repaired}\n\n${references.map((_, index) => `[doc:${index + 1}]`).join(' ')}`
}

async function send() {
  const content = question.value.trim()
  if (!content || streaming.value || !ready.value || !config.value?.knowledge_base || !embedding.value) return
  error.value = ''; question.value = ''
  const now = Date.now()
  messages.value.push({ id: crypto.randomUUID(), role: 'user', content, createdAt: now })
  let answer: ChatMessage = {
    id: crypto.randomUUID(), role: 'assistant', content: '', createdAt: now, processExpanded: false, reasoningExpanded: true,
    // Render synchronously with the user action. Real backend stages replace
    // this optimistic item as soon as the first SSE progress event arrives.
    processEvents: [{ id: 'preparing', label: '正在准备', status: 'active' }],
  }
  messages.value.push(answer)
  // Array insertion wraps objects in Vue's Proxy. Continue from that proxied
  // instance; mutating the pre-insertion object only becomes visible on an
  // unrelated render (for example when streaming flips to false).
  answer = messages.value[messages.value.length - 1]!
  streaming.value = true; controller = new AbortController(); scrollToBottom('auto')

  let pendingReasoning = ''
  let pendingAnswer = ''
  let flushFrame: number | undefined
  let flushRunning = false
  const flushDeltas = async () => {
    if (flushRunning || (!pendingReasoning && !pendingAnswer)) return
    flushRunning = true
    const reasoning = pendingReasoning; const answerDelta = pendingAnswer
    pendingReasoning = ''; pendingAnswer = ''
    if (reasoning) appendReasoning(answer, reasoning)
    if (answerDelta) answer.content += answerDelta
    await nextTick()
    messagesEl.value?.scrollTo({ top: messagesEl.value.scrollHeight, behavior: 'auto' })
    flushRunning = false
    if (pendingReasoning || pendingAnswer) scheduleDeltaFlush()
  }
  const scheduleDeltaFlush = () => {
    if (flushFrame !== undefined) return
    flushFrame = requestAnimationFrame(() => {
      flushFrame = undefined
      void flushDeltas()
    })
  }
  const flushPendingDeltas = async () => {
    if (flushFrame !== undefined) cancelAnimationFrame(flushFrame)
    flushFrame = undefined
    await flushDeltas()
  }
  try {
    const kb = config.value.knowledge_base; const retrieval = config.value.retrieval_config || {}; const answerConfig = config.value.answer_llm_config || {}
    // A ReadableStream may already contain many network-delivered SSE frames.
    // Without yielding to a *later task*, the async iterator can drain those
    // frames in one turn and the browser paints only after the final event.
    // Eight events keeps the display continuous without throttling generation.
    let eventsSinceBrowserPaint = 7
    const yieldForBrowserPaint = () => new Promise<void>(resolve => {
      requestAnimationFrame(() => setTimeout(resolve, 0))
    })
    for await (const chunk of documentQAStream({ provider: kb.provider, vector_db_name: kb.vector_db_name, collection_name: kb.collection_name, embedding_provider: embedding.value.provider, embedding_model: embedding.value.model_name, dimension: kb.dimension, question: content, top_k: retrieval.top_k || 10, threshold: retrieval.similarity_threshold, conversation_history: messages.value.slice(0, -1).filter(item => item.content.trim()).map(item => ({ role: item.role, content: item.content })), response_instructions: '仅依据检索上下文回答。每个由文档支持的事实或结论后都要紧跟对应引用标记，格式为 [doc:N]；N 与上下文中的文档编号一致。若上下文不足，请直接说明无法回答，且不要输出任何引用标记。', include_references: true, include_chunk_content: true, trace_level: 'summary', answer_llm_config_id: selectedModelId.value || answerConfig.llm_config_id, thinking_enabled: thinkingEnabled.value, prompt_template_id: answerConfig.prompt_template_id, prompt_template_mode: 'system' }, controller.signal)) {
      if (chunk.type === 'progress') applyProcessProgress(answer, chunk.data as ProgressPayload)
      if (chunk.type === 'search_result') {
        // Retrieval is complete: keep the status in the same "thinking" row
        // while the LLM begins, rather than leaving a detached progress area.
        answer.awaitingReasoning = true
        answer.processEvents = []
      }
      if ((chunk.type === 'reasoning_chunk' || chunk.type === 'reasoning' || chunk.type === 'thought_chunk')) {
        const reasoning = chunkReasoningContent(chunk, true)
        if (!reasoning) continue
        ;(answer.processEvents || []).forEach(event => { event.status = 'complete' })
        answer.awaitingReasoning = true
        if (!answer.reasoningStartedAt) answer.reasoningStartedAt = Date.now()
        pendingReasoning += reasoning
        scheduleDeltaFlush()
      }
      if (chunk.type === 'answer_chunk') {
        const embeddedReasoning = chunkReasoningContent(chunk)
        if (embeddedReasoning) {
          if (!answer.reasoningStartedAt) answer.reasoningStartedAt = Date.now()
          pendingReasoning += embeddedReasoning
          scheduleDeltaFlush()
        }
        if (chunk.content) {
          if (answer.reasoningStartedAt && !answer.reasoningEndedAt) answer.reasoningEndedAt = Date.now()
          answer.processEvents = []
          answer.awaitingReasoning = false
          pendingAnswer += chunk.content
          scheduleDeltaFlush()
        }
      }
      if (chunk.type === 'done' && chunk.data && 'answer' in chunk.data) {
        await flushPendingDeltas()
        const data = chunk.data as DocumentQAResponseData
        answer.content = attachInlineCitations(String(data.answer || answer.content), data.references)
        const finalData = data as DocumentQAResponseData & { reasoning_content?: string; reasoning?: string; thought_content?: string }
        appendReasoning(answer, finalData.reasoning_content || finalData.reasoning || finalData.thought_content)
        if (answer.reasoningContent && !answer.reasoningEndedAt) answer.reasoningEndedAt = Date.now()
        if (answer.reasoningContent) answer.reasoningExpanded = false
        answer.references = isContextRefuseAnswer(answer.content) ? undefined : data.references
        answer.trace = data.trace as Trace | undefined; answer.usage = data.usage; answer.latencyMs = data.latency_ms
        answer.processEvents = []
      }
      if (chunk.type === 'error') throw new Error(chunk.error || '问答生成失败。')
      if (++eventsSinceBrowserPaint >= 8) {
        eventsSinceBrowserPaint = 0
        await yieldForBrowserPaint()
      }
    }
    await flushPendingDeltas()
  } catch (cause: any) { await flushPendingDeltas(); if (cause?.name !== 'AbortError') error.value = cause?.message || '问答生成失败。'; if (!answer.content) answer.content = cause?.name === 'AbortError' ? '已停止生成。' : '未能生成回答。' }
  finally { controller = null; streaming.value = false; scrollToBottom('auto') }
}
function openReference(message: ChatMessage, index: number) {
  const marker = String(index + 1)
  const normalizeMarker = (value?: string) => {
    const source = value || ''
    const bracketed = source.match(/\[\s*doc:(\d+)\s*\]/i)
    return bracketed?.[1] || source.match(/(?:doc[:_-])?(\d+)$/i)?.[1] || ''
  }
  const refs = message.references || []
  activeRefList.value = refs
  const matchedIdx = refs.findIndex(item => normalizeMarker(item.reference_id) === marker || normalizeMarker(item.document_id) === marker)
  if (matchedIdx >= 0) {
    activeReference.value = refs[matchedIdx]
    activeRefIndex.value = matchedIdx
  } else if (refs[index]) {
    activeReference.value = refs[index]
    activeRefIndex.value = index
  } else if (refs.length > 0) {
    activeReference.value = refs[0]
    activeRefIndex.value = 0
  }
  activeRefCitationNum.value = String(activeRefIndex.value + 1)
  isRefCopied.value = false
}

function closeReference() {
  activeReference.value = null
  isRefCopied.value = false
}

function prevRef() {
  if (activeRefIndex.value > 0) {
    activeRefIndex.value--
    activeReference.value = activeRefList.value[activeRefIndex.value]
    activeRefCitationNum.value = String(activeRefIndex.value + 1)
    isRefCopied.value = false
  }
}

function nextRef() {
  if (activeRefIndex.value < activeRefList.value.length - 1) {
    activeRefIndex.value++
    activeReference.value = activeRefList.value[activeRefIndex.value]
    activeRefCitationNum.value = String(activeRefIndex.value + 1)
    isRefCopied.value = false
  }
}

const refContentText = computed(() => {
  return activeReference.value?.content || activeReference.value?.excerpt || ''
})

const formattedParagraphs = computed(() => {
  const text = refContentText.value.trim()
  if (!text) return []
  return text.split(/\r?\n+/).filter(line => line.trim().length > 0)
})

function formatDocLabel(ref?: DocumentQAReference | null) {
  if (!ref) return '文档片段'
  if (ref.document_id && isNaN(Number(ref.document_id))) {
    return ref.document_id
  }
  const id = ref.document_id || ref.reference_id
  return id ? `片段 #${id}` : '文档片段'
}

function scoreLevelClass(score?: number) {
  if (score == null) return ''
  if (score >= 0.7) return 'score-high'
  if (score >= 0.4) return 'score-medium'
  return 'score-normal'
}

async function copyReferenceText() {
  const text = refContentText.value
  if (!text) return
  await navigator.clipboard?.writeText(text)
  isRefCopied.value = true
  if (copyTimer) clearTimeout(copyTimer)
  copyTimer = setTimeout(() => {
    isRefCopied.value = false
  }, 1800)
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && activeReference.value) {
    closeReference()
  }
}

async function copyText(content: string) { await navigator.clipboard?.writeText(content) }
function editQuestion(message: ChatMessage) { if (!streaming.value) question.value = message.content }
function setFeedback(message: ChatMessage, feedback: 'up' | 'down') { message.feedback = message.feedback === feedback ? undefined : feedback }
function stop() { controller?.abort() }

// 输入区为浮动定位（bottom:6px），滚动区底部留白需跟随其实际高度，
// 否则 textarea 多行增长后会遮挡最后一条消息的操作条
const composerDockEl = ref<HTMLElement | null>(null)
const composerClearance = ref('158px')
let dockResizeObserver: ResizeObserver | null = null

onMounted(() => {
  loadConfig()
  window.addEventListener('keydown', handleKeydown)
  if (composerDockEl.value && typeof ResizeObserver !== 'undefined') {
    dockResizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const height = entry.borderBoxSize?.[0]?.blockSize ?? entry.contentRect.height
        // 46px = 输入框自身 bottom:6px 偏移 + 40px 呼吸间距
        composerClearance.value = `${Math.ceil(height) + 46}px`
      }
    })
    dockResizeObserver.observe(composerDockEl.value)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
  if (copyTimer) clearTimeout(copyTimer)
  dockResizeObserver?.disconnect()
})
</script>

<style scoped>
.conversation-page{position:relative;height:100%;min-width:0;overflow:hidden;color:#242428;background:#fff}.conversation-header{height:56px;box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 24px;border-bottom:1px solid #ececee}.conversation-title{min-width:0;display:flex;align-items:center;gap:10px;font-size:15px;font-weight:650;white-space:nowrap;overflow:hidden}.conversation-title svg,.header-action svg,.icon-button svg{flex:0 0 auto}.conversation-title>span:first-of-type{overflow:hidden;text-overflow:ellipsis}.title-more{color:#909098;letter-spacing:2px;font-size:14px;flex:0 0 auto}.header-action{height:32px;display:inline-flex;align-items:center;justify-content:center;gap:6px;flex:0 0 auto;padding:0 10px;border:0;border-radius:8px;color:#fff;background:#202124;font-size:12px;font-weight:650;white-space:nowrap;cursor:pointer}.header-action:disabled{opacity:.45;cursor:not-allowed}.error-banner{position:absolute;z-index:2;top:68px;left:50%;transform:translateX(-50%);width:min(640px,calc(100% - 36px));box-sizing:border-box;padding:10px 13px;border:1px solid #fecdd3;border-radius:10px;color:#9f1239;background:#fff1f2;font-size:13px}.error-banner a{color:inherit;font-weight:700}.conversation-scroll{height:calc(100% - 56px);overflow-y:auto;box-sizing:border-box;padding:60px 24px var(--composer-clearance,158px);scroll-behavior:smooth}.conversation-column{max-width:700px;margin:0 auto}.welcome-state{min-height:min(460px,calc(100vh - 300px));display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#74747c}.welcome-state svg{color:#5585df}.welcome-state h1{margin:14px 0 7px;color:#27272b;font-size:24px;letter-spacing:-.025em}.welcome-state p{max-width:450px;margin:0;font-size:14px;line-height:1.6}.user-turn{display:flex;flex-direction:column;align-items:flex-end;margin:0 0 30px}.user-turn>p{max-width:min(84%,550px);margin:0;padding:13px 17px;border-radius:20px 20px 5px 20px;color:#20375b;background:#e8f2ff;font-size:15px;font-weight:600;line-height:1.55;white-space:pre-wrap}.turn-actions{display:flex;align-items:center;gap:5px;margin-top:7px;color:#999aa1}.user-actions{font-size:11px}.icon-button{width:28px;height:28px;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;padding:0;border:0;border-radius:7px;color:#85868e;background:transparent;cursor:pointer}.icon-button:hover,.icon-button.active{color:#2c5fac;background:#f0f5ff}.assistant-turn{margin:0 0 38px}.process-row{width:100%;display:flex;align-items:center;gap:4px;padding:0 0 11px;border:0;border-bottom:1px solid #ededee;background:transparent;color:#797a82;font:inherit;font-size:13px;text-align:left;cursor:pointer}.process-row svg{flex:0 0 auto;transition:transform .18s}.process-row svg.rotated{transform:rotate(90deg)}.process-detail{display:grid;gap:8px;margin:10px 0 16px;padding:11px 13px;border:1px solid #e9e9eb;border-radius:9px;background:#fafafa;font-size:12px;color:#666770}.trace-line{display:grid;grid-template-columns:88px minmax(0,1fr);gap:10px;align-items:start}.trace-line>span{color:#8a8b93}.trace-line strong,.trace-line code{color:#42434a;font:inherit;overflow-wrap:anywhere}.trace-line code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}.trace-empty{margin:0}.assistant-content{min-width:0;font-size:15px;line-height:1.75}.assistant-content :deep(.citation-anchor){vertical-align:baseline;margin-left:3px}.assistant-actions{gap:4px}.usage{margin-left:4px;color:#a1a1a7;font-size:11px}.composer-dock{position:absolute;z-index:3;bottom:6px;left:50%;width:min(820px,calc(100% - 32px));transform:translateX(-50%)}.composer-dock :deep(textarea){border:0!important;box-shadow:none!important}.composer-dock :deep(.btn),.composer-dock :deep(button){white-space:nowrap}

/* Evidence Floating Card */
.evidence-panel{position:absolute;z-index:30;top:72px;right:24px;width:min(520px,calc(100vw - 36px));max-height:min(580px,calc(100% - 148px));display:flex;flex-direction:column;box-sizing:border-box;background:#ffffff;border:1px solid rgba(203,213,225,0.85);border-radius:16px;box-shadow:0 20px 48px -12px rgba(15,23,42,0.16),0 8px 24px -4px rgba(15,23,42,0.08),0 0 0 1px rgba(15,23,42,0.03);overflow:hidden}
.evidence-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 18px;border-bottom:1px solid #f1f5f9;background:#fafbfc;flex:0 0 auto;min-width:0}
.evidence-title-area{display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 auto;overflow:hidden}
.evidence-badge-tag{display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border-radius:6px;font-size:12px;font-weight:650;color:#1e40af;background:#eff6ff;border:1px solid #dbeafe;white-space:nowrap;flex-shrink:0}
.citation-index-badge{display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;color:#2563eb;background:#f0fdf4;padding:2px 6px;border-radius:4px;border:1px solid #bbf7d0;white-space:nowrap;flex-shrink:0;max-width:64px;overflow:hidden;text-overflow:ellipsis}
.ref-pagination{display:inline-flex;align-items:center;gap:2px;margin-left:2px;padding:2px 4px;border-radius:6px;background:#f1f5f9;font-size:11px;color:#64748b;white-space:nowrap;flex-shrink:0}
.ref-page-btn{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;padding:0;border:0;border-radius:4px;background:transparent;color:#475569;cursor:pointer;transition:all .15s;flex-shrink:0}
.ref-page-btn:hover:not(:disabled){background:#e2e8f0;color:#0f172a}
.ref-page-btn:disabled{opacity:.35;cursor:not-allowed}
.ref-page-info{padding:0 4px;font-weight:600;user-select:none;white-space:nowrap}
.evidence-actions{display:flex;align-items:center;gap:6px;flex:0 0 auto;flex-shrink:0;white-space:nowrap}
.icon-action-btn{display:inline-flex;align-items:center;gap:5px;height:28px;padding:0 9px;border:1px solid #e2e8f0;border-radius:7px;background:#ffffff;color:#475569;font-size:12px;font-weight:500;cursor:pointer;transition:all .15s;white-space:nowrap;flex-shrink:0}
.icon-action-btn:hover{background:#f8fafc;color:#1e293b;border-color:#cbd5e1}
.icon-action-btn.copied{color:#16a34a;border-color:#bbf7d0;background:#f0fdf4}
.icon-action-btn .success-icon{color:#16a34a}
.icon-close-btn{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;padding:0;border:0;border-radius:7px;background:transparent;color:#64748b;cursor:pointer;transition:all .15s;flex-shrink:0}
.icon-close-btn:hover{background:#f1f5f9;color:#0f172a}
.evidence-meta{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 18px;background:#f8fafc;border-bottom:1px solid #f1f5f9;font-size:12px;flex:0 0 auto}
.evidence-meta-left{display:flex;align-items:center;gap:8px;min-width:0;flex:1;overflow:hidden}
.meta-pill{display:inline-flex;align-items:center;gap:5px;padding:2px 7px;border-radius:5px;font-size:11.5px;font-weight:500;white-space:nowrap}
.doc-pill{color:#475569;background:#ffffff;border:1px solid #e2e8f0;max-width:240px}
.meta-doc-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.score-pill{border:1px solid transparent}
.score-high{color:#047857;background:#ecfdf5;border-color:#a7f3d0}
.score-medium{color:#1d4ed8;background:#eff6ff;border-color:#bfdbfe}
.score-normal{color:#b45309;background:#fffbeb;border-color:#fde68a}
.meta-word-count{color:#94a3b8;font-size:11.5px;white-space:nowrap;flex:0 0 auto}
.evidence-body{flex:1 1 auto;overflow-y:auto;padding:16px 20px 20px;overscroll-behavior:contain}
.evidence-content-card{color:#334155;font-size:14px;line-height:1.85;letter-spacing:.015em;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;user-select:text}
.evidence-paragraph{margin:0 0 12px 0;text-align:justify;text-justify:inter-ideograph;word-break:break-word}
.evidence-paragraph:last-child{margin-bottom:0}
.evidence-empty{padding:36px 0;text-align:center;color:#94a3b8;font-size:13px}
.evidence-body::-webkit-scrollbar{width:6px}
.evidence-body::-webkit-scrollbar-track{background:transparent}
.evidence-body::-webkit-scrollbar-thumb{background:#cbd5e1;border-radius:4px}
.evidence-body::-webkit-scrollbar-thumb:hover{background:#94a3b8}

/* Animation */
.panel-enter-active,.panel-leave-active{transition:opacity .22s cubic-bezier(.16,1,.3,1),transform .22s cubic-bezier(.16,1,.3,1)}
.panel-enter-from,.panel-leave-to{opacity:0;transform:translateY(12px) scale(.97)}

@media(max-width:640px){
  .conversation-header{padding:0 14px}
  .header-action span{display:none}
  .header-action{padding:0;width:32px}
  .conversation-scroll{padding:38px 18px var(--composer-clearance,150px)}
  .user-turn>p{max-width:89%;font-size:14px}
  .assistant-content{font-size:14px}
  .trace-line{grid-template-columns:1fr;gap:3px}
  .composer-dock{width:calc(100% - 12px);bottom:0}
  .evidence-panel{top:60px;right:12px;left:12px;bottom:84px;width:auto;max-height:none;border-radius:14px}
}
.process-label{display:inline-flex;align-items:center;gap:8px;min-width:0}.process-spinner{width:12px;height:12px;box-sizing:border-box;flex:0 0 auto;border:2px solid #c9d8f6;border-top-color:#4c7fd5;border-radius:50%;animation:process-spin .8s linear infinite}.process-detail{gap:10px}.process-event{display:grid;grid-template-columns:12px minmax(0,1fr);gap:8px;align-items:start}.process-event-dot{width:7px;height:7px;margin-top:5px;border-radius:50%;background:#a5a6ad}.process-event.active .process-event-dot{background:#4c7fd5;box-shadow:0 0 0 4px rgba(76,127,213,.13);animation:process-pulse 1.35s ease-in-out infinite}.process-event strong{display:block;color:#45464d;font-size:12px;font-weight:650;line-height:1.45}.process-event p{margin:2px 0 0;color:#85868e;line-height:1.5}.reasoning-content{margin-top:2px;padding:10px 11px;border:1px solid #e5e9f2;border-radius:8px;background:#f6f8fc}.reasoning-content>span{display:block;margin-bottom:6px;color:#65718b;font-size:11px;font-weight:700}.reasoning-content pre{max-height:240px;margin:0;overflow:auto;color:#4a4d55;font:12px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere}@keyframes process-spin{to{transform:rotate(360deg)}}@keyframes process-pulse{50%{transform:scale(1.25);opacity:.58}}@media(prefers-reduced-motion:reduce){.process-spinner,.process-event.active .process-event-dot{animation:none}}
.process-steps{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.process-step{display:inline-flex;align-items:center;gap:5px;padding:3px 7px;border-radius:999px;color:#85868e;background:#f1f1f3;font-size:11px;line-height:1.4}.process-step i{width:5px;height:5px;border-radius:50%;background:#afb0b7}.process-step.active{color:#3d6fbf;background:#edf4ff}.process-step.active i{background:#4c7fd5;animation:process-pulse 1.35s ease-in-out infinite}.reasoning-card{margin:12px 0 14px;border:1px solid #e4e7ee;border-radius:12px;background:#fafbfe;overflow:hidden}.reasoning-card.streaming{border-color:#d6e3fa;background:#f8fbff}.reasoning-toggle{width:100%;display:flex;align-items:center;gap:8px;min-height:42px;padding:0 12px;border:0;color:#555f72;background:transparent;font:inherit;font-size:13px;text-align:left;cursor:pointer}.reasoning-toggle>svg{margin-left:auto;transition:transform .18s}.reasoning-toggle>svg.rotated{transform:rotate(90deg)}.reasoning-mark{width:18px;height:18px;display:grid;place-items:center;border-radius:50%;background:#e8eef9;color:#4d7ed0}.reasoning-mark:before{content:'✦';font-size:10px}.reasoning-mark span{position:absolute;width:9px;height:9px;border:2px solid #bcd0f1;border-top-color:#4d7ed0;border-radius:50%;animation:process-spin .8s linear infinite}.reasoning-heading{font-weight:650}.reasoning-duration{color:#9a9da6;font-size:11px}.reasoning-body{max-height:360px;overflow:auto;padding:0 14px 13px;border-top:1px solid #edf0f5;color:#626873;font-size:13px;line-height:1.7}.reasoning-body :deep(.md-editor-preview){font-size:13px!important;color:#626873!important}.reasoning-body :deep(.md-editor-preview p){margin:8px 0!important}.reasoning-body :deep(.md-editor-preview ul),.reasoning-body :deep(.md-editor-preview ol){padding-left:1.25rem!important}.reasoning-body :deep(.citation-anchor){font-size:11px!important}.reasoning-card:not(.streaming) .reasoning-mark span{display:none}
.reasoning-card{border:0;border-radius:0;background:transparent;overflow:visible;margin:14px 0 18px}.reasoning-card.streaming{border:0;background:transparent}.reasoning-toggle{min-height:34px;padding:0;color:#626a78}.reasoning-mark{position:relative;width:20px;height:20px;background:transparent;color:#4e79ff}.reasoning-mark:before{display:none}.reasoning-mark svg{stroke-width:2.2}.reasoning-body{max-height:420px;margin-left:10px;padding:3px 0 5px 20px;border-top:0;border-left:2px solid #edf0f6;color:#69717d;font-size:14px;line-height:1.8}.reasoning-stream-content{white-space:pre-wrap;overflow-wrap:anywhere}.reasoning-duration{color:#9097a3;font-size:12px}
.reasoning-cursor{display:inline-block;width:2px;height:1em;margin-left:3px;vertical-align:-2px;border-radius:2px;background:#4e79ff;animation:reasoning-blink 1s steps(2,end) infinite}@keyframes reasoning-blink{50%{opacity:0}}
.execution-progress{display:flex;align-items:center;gap:8px;min-height:32px;margin:0 0 12px;color:#69717d;font-size:12px}.execution-current{font-weight:650;white-space:nowrap}.execution-progress .process-steps{min-width:0;overflow:hidden;flex-wrap:nowrap}.execution-progress .process-step{max-width:132px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.execution-progress .process-step.complete{color:#777983;background:#f4f4f5}.execution-progress .process-step.complete i{background:#8f9199}.execution-progress .process-step.active{color:#3d6fbf;background:#edf4ff}.assistant-content :deep(.citation-anchor:focus-visible),.reasoning-body :deep(.citation-anchor:focus-visible){outline:2px solid #4f7fd5;outline-offset:2px}@media(max-width:640px){.execution-progress{align-items:flex-start;flex-wrap:wrap}.execution-progress .process-steps{width:100%;overflow-x:auto;padding-bottom:2px}}
.reasoning-toggle .process-steps{min-width:0;overflow:hidden;flex:1;flex-wrap:nowrap}.reasoning-toggle .process-step{max-width:132px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.reasoning-toggle .process-step.complete{color:#777983;background:#f4f4f5}.reasoning-toggle .process-step.complete i{background:#8f9199}.thinking-dots{display:inline-flex;align-items:center;gap:3px;height:16px}.thinking-dots i{width:4px;height:4px;border-radius:50%;background:#5c84d8;animation:thinking-dot 1.05s ease-in-out infinite}.thinking-dots i:nth-child(2){animation-delay:.15s}.thinking-dots i:nth-child(3){animation-delay:.3s}.answer-stream-content,.reasoning-stream-content{white-space:pre-wrap;overflow-wrap:anywhere}.answer-stream-content{min-height:1.75em}@keyframes thinking-dot{0%,60%,100%{transform:translateY(0);opacity:.35}30%{transform:translateY(-3px);opacity:1}}@media(prefers-reduced-motion:reduce){.thinking-dots i{animation:none}}@media(max-width:640px){.reasoning-toggle .process-steps{overflow-x:auto;padding:2px 0}.reasoning-toggle .process-step{max-width:112px}}
.workflow-action{height:32px;display:inline-flex;align-items:center;justify-content:center;padding:0 10px;border:1px solid #dedee2;border-radius:8px;color:#4e5058;background:#fff;font-size:12px;font-weight:650;white-space:nowrap;cursor:pointer}.workflow-action:hover{border-color:#b8c8e4;color:#2c5fac;background:#f7faff}.workflow-dialog-chart{height:min(68vh,680px);min-height:440px;overflow:hidden;border:1px solid #e5e7eb;border-radius:10px}@media(max-width:640px){.workflow-action{padding:0 8px;font-size:11px}.workflow-dialog-chart{height:62vh;min-height:360px}}
</style>
