/**
 * @rag-workbench/lite-studio — public API
 *
 * Call `configureStudio({ baseURL })` before using any service or composable.
 */

// ── Configuration ──────────────────────────────────────────────────────────────
export { configureStudio, getBaseURL } from './config'

// ── Composables ────────────────────────────────────────────────────────────────
export { useDocumentQAConversation } from './composables/useDocumentQAConversation'
export { useIncrementalMarkdown } from './composables/useIncrementalMarkdown'
export { useToast } from './composables/useToast'
export type { Toast, ToastType } from './composables/useToast'

// ── Services ───────────────────────────────────────────────────────────────────
export * from './services/chat/chatApi'
export * from './services/chat/documentQAApi'

// ── Stores ─────────────────────────────────────────────────────────────────────
export { useQASessionStore } from './stores/qaSessionStore'
export type { SessionItem } from './stores/qaSessionStore'
export { useUserStore } from './stores/user'
export type { User } from './stores/user'

// ── Components ─────────────────────────────────────────────────────────────────
export { default as ChatMessage } from './components/chat/ChatMessage.vue'
export { default as AnswerRenderer } from './components/chat/AnswerRenderer.vue'
export { default as MarkdownPreview } from './components/chat/MarkdownPreview.vue'
export { default as CitationCard } from './components/chat/CitationCard.vue'
export { default as CitationsList } from './components/chat/CitationsList.vue'
export { default as ReasoningBlock } from './components/chat/ReasoningBlock.vue'
export { default as AnswerPrelude } from './components/chat/AnswerPrelude.vue'
export { default as ChatComposer } from './components/chat/ChatComposer.vue'
export { default as DocumentRetrievalAnswerItem } from './components/chat/DocumentRetrievalAnswerItem.vue'
export { default as DocumentRetrievalLoadingItem } from './components/chat/DocumentRetrievalLoadingItem.vue'
export { default as DocumentRetrievalQuestionItem } from './components/chat/DocumentRetrievalQuestionItem.vue'
export { default as DocumentRetrievalStreamItem } from './components/chat/DocumentRetrievalStreamItem.vue'
export { default as ToastContainer } from './components/ui/Toast.vue'
