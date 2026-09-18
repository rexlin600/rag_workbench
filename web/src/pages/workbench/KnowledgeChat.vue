<template>
  <main class="conversation-page">
    <header class="conversation-header">
      <div class="conversation-title"><FileText :size="18" /><span>{{ knowledgeBaseName }}</span></div>
      <button class="workflow-action" type="button" @click="showWorkflow = true">流程编排</button>
    </header>
    <section v-if="error" class="error-banner" role="alert">{{ error }} <RouterLink to="/qa-config/chat">前往问答编排</RouterLink></section>

    <section ref="messagesEl" class="conversation-scroll" aria-live="polite">
      <div class="conversation-column">
        <div v-if="messages.length === 0" class="welcome-state"><Sparkles :size="25" /><h1>有什么可以帮你的？</h1><p>{{ ready ? '我会基于「' + knowledgeBaseName + '」回答，并显示可追溯的原文证据。' : '正在加载知识空间配置…' }}</p></div>
        <template v-for="message in messages" :key="message.id">
          <article v-if="message.role === 'user'" class="user-turn">
            <p>{{ message.content }}</p>
            <div class="turn-actions user-actions"><time>{{ formatTime(message.createdAt) }}</time><button class="icon-button" title="复制问题" @click="copyText(message.content)"><Copy :size="16" /></button><button class="icon-button" title="重新编辑问题" @click="editQuestion(message)"><Pencil :size="16" /></button></div>
          </article>
          <article v-else class="assistant-turn">
            <button class="process-row" type="button" :aria-expanded="message.processExpanded ?? false" @click="message.processExpanded = !message.processExpanded"><span>{{ processLabel(message) }}</span><ChevronRight :size="17" :class="{ rotated: message.processExpanded }" /></button>
            <div v-if="message.processExpanded" class="process-detail">
              <div v-if="message.trace?.retrieval_query" class="trace-line"><span>检索查询</span><code>{{ message.trace.retrieval_query }}</code></div>
              <div v-if="message.trace?.stages" class="trace-line"><span>检索结果</span><strong>{{ traceStagesLabel(message.trace.stages) }}</strong></div>
              <div v-if="message.reasoningSummary" class="trace-line"><span>推理摘要</span><strong>{{ message.reasoningSummary }}</strong></div>
              <div v-if="message.latencyMs" class="trace-line"><span>生成耗时</span><strong>{{ formatDuration(message.latencyMs) }}</strong></div>
              <p v-if="!message.trace && !message.reasoningSummary" class="trace-empty">正在等待检索和生成结果…</p>
            </div>
            <div class="assistant-content" @click="handleAnswerClick($event, message)"><MarkdownPreview :content="message.content || (streaming ? '正在生成…' : '')" /></div>
            <div class="turn-actions assistant-actions">
              <button class="icon-button" title="复制回答" @click="copyText(message.content)"><Copy :size="16" /></button>
              <button class="icon-button" :class="{ active: message.feedback === 'up' }" title="赞同回答" @click="setFeedback(message, 'up')"><ThumbsUp :size="16" /></button>
              <button class="icon-button" :class="{ active: message.feedback === 'down' }" title="不满意回答" @click="setFeedback(message, 'down')"><ThumbsDown :size="16" /></button>
              <span v-if="message.usage?.total_tokens" class="usage">{{ message.usage.total_tokens.toLocaleString() }} tokens</span>
            </div>
          </article>
        </template>
      </div>
    </section>

    <div class="composer-dock">
      <ChatComposer v-model="question" :disabled="!ready" :is-processing="streaming" :models="availableLLMs"
        :selected-model-id="selectedModelId" :thinking-enabled="thinkingEnabled" :chips="[]"
        placeholder="询问知识库中的任何内容" @send="send" @stop="stop"
        @update:selected-model-id="selectedModelId = $event" @update:thinking-enabled="thinkingEnabled = $event" />
    </div>

    <Transition name="panel"><aside v-if="activeReference" class="evidence-panel" role="dialog" aria-modal="true" aria-label="原文证据"><div class="evidence-head"><div><span>原文证据</span><h2>{{ activeReference.document_id || activeReference.reference_id || '文档片段' }}</h2></div><button class="icon-button" title="关闭原文" @click="activeReference = null"><X :size="18" /></button></div><p v-if="activeReference.score != null">相关度 {{ Number(activeReference.score).toFixed(3) }}</p><blockquote>{{ activeReference.content || activeReference.excerpt || '该引用未返回可展示的原文内容。' }}</blockquote></aside></Transition>
    <Dialog v-model:visible="showWorkflow" title="当前问答流程编排" width="max-w-6xl" :close-on-click-outside="true">
      <div class="workflow-dialog-chart"><RagFlowChart :config-id="config?.id ? Number(config.id) : null" /></div>
    </Dialog>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ChevronRight, Copy, FileText, Pencil, Sparkles, ThumbsDown, ThumbsUp, X } from 'lucide-vue-next'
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
type ChatMessage = { id: string; role: 'user' | 'assistant'; content: string; createdAt: number; references?: DocumentQAReference[]; trace?: Trace; usage?: Record<string, number>; latencyMs?: number; reasoningSummary?: string; processExpanded?: boolean; feedback?: 'up' | 'down' }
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
let controller: AbortController | null = null
const ready = computed(() => Boolean(config.value?.knowledge_base && embedding.value))
const knowledgeBaseName = computed(() => config.value?.knowledge_base?.collection_name || '知识问答')

async function loadConfig() {
  try {
    const [configResponse, embeddingResponse, llmResponse] = await Promise.all([getQAConfigDefaults(), getEmbeddingModels(), getLLMConfigs()])
    config.value = configResponse.data
    embedding.value = embeddingResponse.data.items.find(item => item.id === config.value?.knowledge_base?.embedding_config_id) || null
    availableLLMs.value = llmResponse.data.items.filter(item => item.is_enabled)
    selectedModelId.value = availableLLMs.value.some(item => item.id === config.value?.answer_llm_config?.llm_config_id)
      ? config.value?.answer_llm_config?.llm_config_id || null
      : availableLLMs.value[0]?.id || null
    if (!config.value?.knowledge_base || !embedding.value) error.value = '默认知识空间或其嵌入模型尚未配置完成。'
  } catch (cause: any) { error.value = cause?.message || '无法加载问答默认配置。' }
}
function scrollToBottom() { nextTick(() => messagesEl.value?.scrollTo({ top: messagesEl.value.scrollHeight, behavior: 'smooth' })) }
function formatDuration(ms: number) { return ms < 1000 ? Math.max(1, Math.round(ms)) + ' ms' : (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + ' 秒' }
function formatTime(time: number) { return new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit' }).format(time) }
function processLabel(message: ChatMessage) { return streaming.value && messages.value.at(-1)?.id === message.id ? '正在处理…' : '已处理 ' + formatDuration(message.latencyMs ?? Math.max(0, Date.now() - message.createdAt)) }
function traceStagesLabel(stages: Record<string, unknown>) { const recalled = Number(stages.retrieved || 0); const reranked = Number(stages.reranked || 0); return '召回 ' + recalled + ' 个片段' + (reranked ? '，精排后采用 ' + reranked + ' 个' : '') }
function buildReasoningSummary(trace?: Trace) { const recalled = Number(trace?.stages?.retrieved || 0); return recalled ? '已依据 ' + recalled + ' 个候选片段完成证据筛选。' : '' }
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
  const answer: ChatMessage = { id: crypto.randomUUID(), role: 'assistant', content: '', createdAt: now }
  messages.value.push(answer); streaming.value = true; controller = new AbortController(); scrollToBottom()
  try {
    const kb = config.value.knowledge_base; const retrieval = config.value.retrieval_config || {}; const answerConfig = config.value.answer_llm_config || {}
    for await (const chunk of documentQAStream({ provider: kb.provider, vector_db_name: kb.vector_db_name, collection_name: kb.collection_name, embedding_provider: embedding.value.provider, embedding_model: embedding.value.model_name, dimension: kb.dimension, question: content, top_k: retrieval.top_k || 10, threshold: retrieval.similarity_threshold, conversation_history: messages.value.slice(0, -1).map(item => ({ role: item.role, content: item.content })), response_instructions: '仅依据检索上下文回答。每个由文档支持的事实或结论后都要紧跟对应引用标记，格式为 [doc:N]；N 与上下文中的文档编号一致。若上下文不足，请直接说明无法回答，且不要输出任何引用标记。', include_references: true, include_chunk_content: true, trace_level: 'summary', answer_llm_config_id: selectedModelId.value || answerConfig.llm_config_id, thinking_enabled: thinkingEnabled.value, prompt_template_id: answerConfig.prompt_template_id, prompt_template_mode: 'system' }, controller.signal)) {
      if (chunk.type === 'answer_chunk' && chunk.content) answer.content += chunk.content
      if (chunk.type === 'done' && chunk.data && 'answer' in chunk.data) { const data = chunk.data as DocumentQAResponseData; answer.content = attachInlineCitations(String(data.answer || answer.content), data.references); answer.references = isContextRefuseAnswer(answer.content) ? undefined : data.references; answer.trace = data.trace as Trace | undefined; answer.usage = data.usage; answer.latencyMs = data.latency_ms; answer.reasoningSummary = buildReasoningSummary(answer.trace) }
      if (chunk.type === 'error') throw new Error(chunk.error || '问答生成失败。')
      scrollToBottom()
    }
  } catch (cause: any) { if (cause?.name !== 'AbortError') error.value = cause?.message || '问答生成失败。'; if (!answer.content) answer.content = cause?.name === 'AbortError' ? '已停止生成。' : '未能生成回答。' }
  finally { controller = null; streaming.value = false; scrollToBottom() }
}
function handleAnswerClick(event: MouseEvent, message: ChatMessage) { const target = event.target as HTMLElement; const citation = target.closest<HTMLElement>('.citation-anchor'); const index = Number(citation?.dataset.index || 0) - 1; if (index >= 0) openReference(message, index) }
function openReference(message: ChatMessage, index: number) { const reference = message.references?.[index]; if (reference) activeReference.value = reference }
async function copyText(content: string) { await navigator.clipboard?.writeText(content) }
function editQuestion(message: ChatMessage) { if (!streaming.value) question.value = message.content }
function setFeedback(message: ChatMessage, feedback: 'up' | 'down') { message.feedback = message.feedback === feedback ? undefined : feedback }
function stop() { controller?.abort() }
function clearConversation() { if (!streaming.value) { messages.value = []; activeReference.value = null; question.value = '' } }
onMounted(loadConfig)
</script>

<style scoped>
.conversation-page{position:relative;height:100%;min-width:0;overflow:hidden;color:#242428;background:#fff}.conversation-header{height:56px;box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 24px;border-bottom:1px solid #ececee}.conversation-title{min-width:0;display:flex;align-items:center;gap:10px;font-size:15px;font-weight:650;white-space:nowrap;overflow:hidden}.conversation-title svg,.header-action svg,.icon-button svg,.send-button svg{flex:0 0 auto}.conversation-title>span:first-of-type{overflow:hidden;text-overflow:ellipsis}.header-action{height:32px;display:inline-flex;align-items:center;justify-content:center;gap:6px;flex:0 0 auto;padding:0 10px;border:0;border-radius:8px;color:#fff;background:#202124;font-size:12px;font-weight:650;white-space:nowrap;cursor:pointer}.header-action:disabled{opacity:.45;cursor:not-allowed}.error-banner{position:absolute;z-index:2;top:68px;left:50%;transform:translateX(-50%);width:min(640px,calc(100% - 36px));box-sizing:border-box;padding:10px 13px;border:1px solid #fecdd3;border-radius:10px;color:#9f1239;background:#fff1f2;font-size:13px}.error-banner a{color:inherit;font-weight:700}.conversation-scroll{height:calc(100% - 56px);overflow-y:auto;box-sizing:border-box;padding:60px 24px 150px;scroll-behavior:smooth}.conversation-column{max-width:700px;margin:0 auto}.welcome-state{min-height:min(460px,calc(100vh - 300px));display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#74747c}.welcome-state svg{color:#5585df}.welcome-state h1{margin:14px 0 7px;color:#27272b;font-size:24px;letter-spacing:-.025em}.welcome-state p{max-width:450px;margin:0;font-size:14px;line-height:1.6}.user-turn{display:flex;flex-direction:column;align-items:flex-end;margin:0 0 30px}.user-turn>p{max-width:min(84%,550px);margin:0;padding:13px 17px;border-radius:20px 20px 5px 20px;color:#20375b;background:#e8f2ff;font-size:15px;font-weight:600;line-height:1.55;white-space:pre-wrap}.turn-actions{display:flex;align-items:center;gap:5px;margin-top:7px;color:#999aa1}.user-actions{font-size:11px}.icon-button{width:28px;height:28px;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;padding:0;border:0;border-radius:7px;color:#85868e;background:transparent;cursor:pointer}.icon-button:hover,.icon-button.active{color:#2c5fac;background:#f0f5ff}.assistant-turn{margin:0 0 38px}.process-row{width:100%;display:flex;align-items:center;gap:4px;padding:0 0 11px;border:0;border-bottom:1px solid #ededee;background:transparent;color:#797a82;font:inherit;font-size:13px;text-align:left;cursor:pointer}.process-row svg{flex:0 0 auto;transition:transform .18s}.process-row svg.rotated{transform:rotate(90deg)}.process-detail{display:grid;gap:8px;margin:10px 0 16px;padding:11px 13px;border:1px solid #e9e9eb;border-radius:9px;background:#fafafa;font-size:12px;color:#666770}.trace-line{display:grid;grid-template-columns:88px minmax(0,1fr);gap:10px;align-items:start}.trace-line>span{color:#8a8b93}.trace-line strong,.trace-line code{color:#42434a;font:inherit;overflow-wrap:anywhere}.trace-line code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}.trace-empty{margin:0}.assistant-content{min-width:0;font-size:15px;line-height:1.75}.assistant-content :deep(.citation-anchor){vertical-align:baseline;margin-left:3px}.inline-sources{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:13px;color:#8b8c93;font-size:12px}.inline-source{min-width:0;max-width:100%;display:inline-flex;align-items:center;gap:4px;padding:2px 5px;border:0;border-radius:4px;color:#3268bb;background:transparent;font:inherit;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.inline-source:hover{background:#f1f6ff;text-decoration:underline}.inline-source b{flex:0 0 auto}.assistant-actions{gap:4px}.usage{margin-left:4px;color:#a1a1a7;font-size:11px}.floating-composer{position:absolute;z-index:3;bottom:18px;left:50%;width:min(700px,calc(100% - 48px));min-height:80px;transform:translateX(-50%);box-sizing:border-box;padding:13px 15px 37px;border:1px solid #dedee2;border-radius:22px;background:#fff;box-shadow:0 7px 28px rgba(0,0,0,.1)}.floating-composer textarea{display:block;width:100%;min-height:23px;max-height:132px;box-sizing:border-box;resize:none;border:0;outline:0;padding:0;color:#2c2c31;background:transparent;font:inherit;font-size:14px;line-height:1.55}.floating-composer textarea::placeholder{color:#aaabb2}.composer-toolbar{position:absolute;right:12px;bottom:9px;left:15px;display:flex;align-items:center;justify-content:space-between;gap:12px;color:#85868d;font-size:11px}.composer-toolbar>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.send-button{width:29px;height:29px;display:grid;place-items:center;flex:0 0 auto;padding:0;border:0;border-radius:50%;color:#fff;background:#3674df;cursor:pointer}.send-button:disabled{color:#b7b8bf;background:#ededee;cursor:not-allowed}.stop-button{background:#303137}.evidence-panel{position:absolute;z-index:5;top:56px;right:0;bottom:0;width:min(390px,90vw);box-sizing:border-box;padding:20px;overflow-y:auto;border-left:1px solid #e5e5e7;background:#fff;box-shadow:-10px 0 30px rgba(0,0,0,.09)}.evidence-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}.evidence-head span,.evidence-panel>p{color:#85868d;font-size:11px}.evidence-head h2{margin:5px 0 0;font-size:15px;overflow-wrap:anywhere}.evidence-panel blockquote{margin:18px 0;padding:13px;border-left:3px solid #78a2e9;border-radius:0 8px 8px 0;background:#f8fbff;color:#3c414a;font-size:13px;line-height:1.75;white-space:pre-wrap;overflow-wrap:anywhere}.panel-enter-active,.panel-leave-active{transition:transform .2s}.panel-enter-from,.panel-leave-to{transform:translateX(100%)}@media(max-width:640px){.conversation-header{padding:0 14px}.header-action span{display:none}.header-action{padding:0;width:32px}.conversation-scroll{padding:38px 18px 134px}.user-turn>p{max-width:89%;font-size:14px}.assistant-content{font-size:14px}.trace-line{grid-template-columns:1fr;gap:3px}.floating-composer{width:calc(100% - 26px);bottom:12px;border-radius:18px}.evidence-panel{top:0;width:100%;max-width:none}.inline-source{max-width:calc(100vw - 84px)}}
.conversation-page{position:relative;height:100%;min-width:0;overflow:hidden;color:#242428;background:#fff}.conversation-header{height:56px;box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 24px;border-bottom:1px solid #ececee}.conversation-title{min-width:0;display:flex;align-items:center;gap:10px;font-size:15px;font-weight:650;white-space:nowrap;overflow:hidden}.conversation-title svg,.header-action svg,.icon-button svg{flex:0 0 auto}.conversation-title>span:first-of-type{overflow:hidden;text-overflow:ellipsis}.title-more{color:#909098;letter-spacing:2px;font-size:14px;flex:0 0 auto}.header-action{height:32px;display:inline-flex;align-items:center;justify-content:center;gap:6px;flex:0 0 auto;padding:0 10px;border:0;border-radius:8px;color:#fff;background:#202124;font-size:12px;font-weight:650;white-space:nowrap;cursor:pointer}.header-action:disabled{opacity:.45;cursor:not-allowed}.error-banner{position:absolute;z-index:2;top:68px;left:50%;transform:translateX(-50%);width:min(640px,calc(100% - 36px));box-sizing:border-box;padding:10px 13px;border:1px solid #fecdd3;border-radius:10px;color:#9f1239;background:#fff1f2;font-size:13px}.error-banner a{color:inherit;font-weight:700}.conversation-scroll{height:calc(100% - 56px);overflow-y:auto;box-sizing:border-box;padding:60px 24px 158px;scroll-behavior:smooth}.conversation-column{max-width:700px;margin:0 auto}.welcome-state{min-height:min(460px,calc(100vh - 300px));display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#74747c}.welcome-state svg{color:#5585df}.welcome-state h1{margin:14px 0 7px;color:#27272b;font-size:24px;letter-spacing:-.025em}.welcome-state p{max-width:450px;margin:0;font-size:14px;line-height:1.6}.user-turn{display:flex;flex-direction:column;align-items:flex-end;margin:0 0 30px}.user-turn>p{max-width:min(84%,550px);margin:0;padding:13px 17px;border-radius:20px 20px 5px 20px;color:#20375b;background:#e8f2ff;font-size:15px;font-weight:600;line-height:1.55;white-space:pre-wrap}.turn-actions{display:flex;align-items:center;gap:5px;margin-top:7px;color:#999aa1}.user-actions{font-size:11px}.icon-button{width:28px;height:28px;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;padding:0;border:0;border-radius:7px;color:#85868e;background:transparent;cursor:pointer}.icon-button:hover,.icon-button.active{color:#2c5fac;background:#f0f5ff}.assistant-turn{margin:0 0 38px}.process-row{width:100%;display:flex;align-items:center;gap:4px;padding:0 0 11px;border:0;border-bottom:1px solid #ededee;background:transparent;color:#797a82;font:inherit;font-size:13px;text-align:left;cursor:pointer}.process-row svg{flex:0 0 auto;transition:transform .18s}.process-row svg.rotated{transform:rotate(90deg)}.process-detail{display:grid;gap:8px;margin:10px 0 16px;padding:11px 13px;border:1px solid #e9e9eb;border-radius:9px;background:#fafafa;font-size:12px;color:#666770}.trace-line{display:grid;grid-template-columns:88px minmax(0,1fr);gap:10px;align-items:start}.trace-line>span{color:#8a8b93}.trace-line strong,.trace-line code{color:#42434a;font:inherit;overflow-wrap:anywhere}.trace-line code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}.trace-empty{margin:0}.assistant-content{min-width:0;font-size:15px;line-height:1.75}.assistant-content :deep(.citation-anchor){vertical-align:baseline;margin-left:3px}.inline-sources{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:13px;color:#8b8c93;font-size:12px}.inline-source{min-width:0;max-width:100%;display:inline-flex;align-items:center;gap:4px;padding:2px 5px;border:0;border-radius:4px;color:#3268bb;background:transparent;font:inherit;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.inline-source:hover{background:#f1f6ff;text-decoration:underline}.inline-source b{flex:0 0 auto}.assistant-actions{gap:4px}.usage{margin-left:4px;color:#a1a1a7;font-size:11px}.composer-dock{position:absolute;z-index:3;bottom:6px;left:50%;width:min(820px,calc(100% - 32px));transform:translateX(-50%)}.composer-dock :deep(textarea){border:0!important;box-shadow:none!important}.composer-dock :deep(.btn),.composer-dock :deep(button){white-space:nowrap}.evidence-panel{position:absolute;z-index:5;top:56px;right:0;bottom:0;width:min(390px,90vw);box-sizing:border-box;padding:20px;overflow-y:auto;border-left:1px solid #e5e5e7;background:#fff;box-shadow:-10px 0 30px rgba(0,0,0,.09)}.evidence-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}.evidence-head span,.evidence-panel>p{color:#85868d;font-size:11px}.evidence-head h2{margin:5px 0 0;font-size:15px;overflow-wrap:anywhere}.evidence-panel blockquote{margin:18px 0;padding:13px;border-left:3px solid #78a2e9;border-radius:0 8px 8px 0;background:#f8fbff;color:#3c414a;font-size:13px;line-height:1.75;white-space:pre-wrap;overflow-wrap:anywhere}.panel-enter-active,.panel-leave-active{transition:transform .2s}.panel-enter-from,.panel-leave-to{transform:translateX(100%)}@media(max-width:640px){.conversation-header{padding:0 14px}.header-action span{display:none}.header-action{padding:0;width:32px}.conversation-scroll{padding:38px 18px 150px}.user-turn>p{max-width:89%;font-size:14px}.assistant-content{font-size:14px}.trace-line{grid-template-columns:1fr;gap:3px}.composer-dock{width:calc(100% - 12px);bottom:0}.evidence-panel{top:0;width:100%;max-width:none}.inline-source{max-width:calc(100vw - 84px)}}
.workflow-action{height:32px;display:inline-flex;align-items:center;justify-content:center;padding:0 10px;border:1px solid #dedee2;border-radius:8px;color:#4e5058;background:#fff;font-size:12px;font-weight:650;white-space:nowrap;cursor:pointer}.workflow-action:hover{border-color:#b8c8e4;color:#2c5fac;background:#f7faff}.workflow-dialog-chart{height:min(68vh,680px);min-height:440px;overflow:hidden;border:1px solid #e5e7eb;border-radius:10px}@media(max-width:640px){.workflow-action{padding:0 8px;font-size:11px}.workflow-dialog-chart{height:62vh;min-height:360px}}
</style>
