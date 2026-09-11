import { ref, type Ref } from 'vue'
import {
  cancelQATask,
  documentQASearch,
  documentQAStream,
  getSessionQAStatus,
  subscribeTaskStream,
} from '@/services/chat/documentQAApi'
import { appStorage, STORAGE_KEYS } from '@/utils/storage'

type ActiveTaskEntry = { taskId: string; question: string; ts: number }
type StreamOutcome = 'done' | 'cancelled' | 'error' | 'detached' | 'dropped'

const TERMINAL_TASK_STATUSES = new Set(['done', 'error', 'cancelled'])
const GENERATION_FAILED_ANSWER = '本次回答生成失败，请重试。'

function formatSubmitError(err: any): string {
  const detail = err?.response?.data?.detail
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item: any) => {
      const loc = Array.isArray(item.loc)
        ? item.loc.filter((part: unknown) => part !== 'body').join('.')
        : ''
      const msg = item.msg || '参数校验失败'
      return loc ? `${loc}: ${msg}` : msg
    }).join('；')
  }
  if (typeof detail === 'string' && detail) return detail
  return err?.message || '提交问答失败'
}

function readActiveTasks(): Record<string, ActiveTaskEntry> {
  try {
    return JSON.parse(appStorage.getItem(STORAGE_KEYS.ACTIVE_TASKS) || '{}')
  } catch {
    return {}
  }
}

function writeActiveTasks(data: Record<string, ActiveTaskEntry>) {
  appStorage.setItem(STORAGE_KEYS.ACTIVE_TASKS, JSON.stringify(data))
}

function saveActiveTask(sessionId: number, taskId: string, question: string) {
  const all = readActiveTasks()
  all[String(sessionId)] = { taskId, question, ts: Date.now() }
  writeActiveTasks(all)
}

function clearActiveTask(sessionId: number) {
  const all = readActiveTasks()
  delete all[String(sessionId)]
  writeActiveTasks(all)
}

function getStoredActiveTask(sessionId: number): ActiveTaskEntry | null {
  const all = readActiveTasks()
  const entry = all[String(sessionId)]
  if (!entry) return null
  if (Date.now() - entry.ts > 7_200_000) {
    clearActiveTask(sessionId)
    return null
  }
  return entry
}

type ConversationMessage = {
  type: 'question' | 'answer' | 'reasoning' | 'loading' | 'stream'
  content: string
  id?: number
  client_message_id?: string
  _key: string
  _listIndex?: number
  status?: 'ok' | 'failed'
  generationOutcome?: 'error' | 'cancelled'
  feedback?: 'up' | 'down' | null
  question?: string
  showReasoning?: boolean
  showResults?: boolean
  metaTab?: 'sources' | 'memory' | 'metrics'
  showMemorySummary?: boolean
  showProcessDetails?: boolean
  showThinking?: boolean
  reasoningContent?: string
  html?: string
  searchResults?: any
  qaStats?: any
}

type ToastLike = {
  success: (message: string) => void
  error: (message: string) => void
  warning: (message: string) => void
}

type StartAskOptions = {
  persistUser: boolean
  pushUser: boolean
}

type UseDocumentQAConversationOptions = {
  isAuthenticated: Ref<boolean>
  canSubmit: Ref<boolean>
  selectedSessionId: Ref<number | null>
  chatHistory: Ref<ConversationMessage[]>
  question: Ref<string>
  textareaRef: Ref<HTMLTextAreaElement | undefined>
  buildRequestPayload: (questionText: string) => any
  ensureSessionId: (questionText: string) => Promise<number>
  onStreamDone?: (sessionId: number) => Promise<void>
  submitQuestion?: (
    request: any,
    userClientId: string,
    persistUser: boolean
  ) => Promise<{ task_id: string; status: string }>
  persistUserMessage: (sessionId: number, questionText: string, clientMessageId?: string) => Promise<boolean>
  persistAssistantMessage: (
    sessionId: number,
    answerText: string,
    reasoningText: string,
    searchResultData: any,
    statsData: any,
    clientMessageId?: string
  ) => Promise<boolean>
  saveSessionConfig: (sessionId: number) => Promise<void>
  maybeRefreshSessionTitle: (
    sessionId: number,
    questionText: string,
    answerText: string,
    searchResultData: any
  ) => Promise<void>
  summarizeSearchResults: (results: any) => any
  saveLastQuestionCache: (sessionId: number, content: string) => void
  generateClientMessageId: () => string
  makeMessageKey: (payload: { id?: number; client_message_id?: string; type?: string }) => string
  cloneIfDefined: <T>(value: T) => T | null
  fullSearchResultsCache: Map<string, any>
  toast: ToastLike
  onUnauthenticated: () => void
}

export const useDocumentQAConversation = (options: UseDocumentQAConversationOptions) => {
  const isProcessing = ref(false)
  const currentStreamAnswer = ref('')
  const currentStreamReasoning = ref('')
  const currentStreamSearchResults = ref<any>(null)
  const showCurrentStreamResults = ref(false)
  const streamThinkingCollapsed = ref(false)
  const currentStreamSteps = ref<string[]>([])
  const streamElapsedSeconds = ref(0)
  const lastAbortReason = ref<string | null>(null)
  const currentStreamSessionId = ref<number | null>(null)
  const currentStreamController = ref<AbortController | null>(null)
  const currentTaskId = ref<string | null>(null)

  const toggleCurrentStreamResults = () => {
    showCurrentStreamResults.value = !showCurrentStreamResults.value
  }

  const clearStreamState = () => {
    currentStreamAnswer.value = ''
    currentStreamReasoning.value = ''
    currentStreamSearchResults.value = null
    showCurrentStreamResults.value = false
    streamThinkingCollapsed.value = false
    currentStreamSteps.value = []
    streamElapsedSeconds.value = 0
  }

  const isViewingSession = (sessionId: number | null) =>
    sessionId != null && options.selectedSessionId.value === sessionId

  const ensureQuestionInHistory = (questionText: string) => {
    if (!questionText) return
    const existing = options.chatHistory.value.findLast(
      message => message.type === 'question' && message.content === questionText
    )
    if (existing) return
    options.chatHistory.value.push({
      type: 'question',
      content: questionText,
      status: 'ok',
      _key: options.makeMessageKey({ type: 'question' })
    })
  }

  const findQuestionForAnswer = (answerIndex: number) => {
    for (let i = answerIndex - 1; i >= 0; i -= 1) {
      const message = options.chatHistory.value[i]
      if (message.type === 'question') return message.content
    }
    return ''
  }

  const pushIncompleteAnswer = (
    sessionId: number,
    answerText: string,
    reasoningText: string,
    searchResults: any,
    fallbackText: string,
    outcome: 'error' | 'cancelled' = 'error'
  ) => {
    if (!isViewingSession(sessionId)) return
    const last = options.chatHistory.value[options.chatHistory.value.length - 1]
    if (last?.type === 'answer' && last.generationOutcome) return
    const clientId = options.generateClientMessageId()
    options.chatHistory.value.push({
      type: 'answer',
      content: answerText || fallbackText,
      client_message_id: clientId,
      _key: options.makeMessageKey({ client_message_id: clientId, type: 'answer' }),
      question: options.chatHistory.value.findLast(message => message.type === 'question')?.content,
      showResults: false,
      showReasoning: Boolean(reasoningText),
      reasoningContent: reasoningText || undefined,
      searchResults: options.summarizeSearchResults(searchResults) || null,
      generationOutcome: outcome,
      qaStats: outcome === 'error' ? { generation_failed: true } : undefined,
    } as ConversationMessage)
  }

  const recordGenerationFailure = async (
    sessionId: number,
    reasoningText = '',
    searchResults: any = null,
    errorDetail = ''
  ) => {
    pushIncompleteAnswer(
      sessionId,
      GENERATION_FAILED_ANSWER,
      reasoningText,
      searchResults,
      GENERATION_FAILED_ANSWER,
      'error'
    )
    await options.persistAssistantMessage(
      sessionId,
      GENERATION_FAILED_ANSWER,
      reasoningText,
      searchResults,
      { generation_failed: true, error: errorDetail },
      options.generateClientMessageId()
    )
    clearActiveTask(sessionId)
  }

  /** 只断开当前 SSE，后台任务继续。 */
  const detachCurrentStream = (reason = 'session_switch') => {
    lastAbortReason.value = reason
    if (currentStreamController.value) {
      try {
        currentStreamController.value.abort(reason)
      } catch {
        // ignore
      }
    }
    currentStreamController.value = null
    currentStreamSessionId.value = null
    currentTaskId.value = null
    clearStreamState()
    isProcessing.value = false
  }

  const finalizeAnswer = async (
    sessionId: number,
    questionText: string,
    answerText: string,
    reasoningText: string,
    searchResults: any,
    stats: any,
    isTaskMode: boolean,
    pipelineSteps?: string[],
    pipelineElapsedSeconds?: number
  ) => {
    const assistantClientId = options.generateClientMessageId()

    if (isTaskMode) {
      if (options.onStreamDone) {
        await options.onStreamDone(sessionId)
      }
      await options.saveSessionConfig(sessionId)
      await options.maybeRefreshSessionTitle(sessionId, questionText, answerText, searchResults)
      return
    }

    if (assistantClientId && searchResults) {
      options.fullSearchResultsCache.set(assistantClientId, options.cloneIfDefined(searchResults))
    }

    const currentQuestion = options.chatHistory.value.findLast(message => message.type === 'question')
    if (currentQuestion && options.selectedSessionId.value === sessionId) {
      options.chatHistory.value.push({
        type: 'answer',
        content: answerText,
        client_message_id: assistantClientId,
        _key: options.makeMessageKey({ client_message_id: assistantClientId, type: 'answer' }),
        question: currentQuestion.content,
        showResults: false,
        showReasoning: true,
        showMemorySummary: false,
        showProcessDetails: false,
        showThinking: false,
        reasoningContent: reasoningText || undefined,
        searchResults: options.summarizeSearchResults(searchResults) || null,
        qaStats: options.cloneIfDefined(stats),
        pipelineSteps: pipelineSteps?.length ? [...pipelineSteps] : undefined,
        pipelineElapsedSeconds: pipelineElapsedSeconds || undefined,
      } as ConversationMessage)
    }

    const saved = await options.persistAssistantMessage(
      sessionId,
      answerText,
      reasoningText,
      searchResults,
      stats,
      assistantClientId
    )

    if (!saved) {
      const lastAnswer = options.chatHistory.value.findLast(message => message.type === 'answer')
      if (lastAnswer) lastAnswer.status = 'failed'
    } else if (assistantClientId) {
      options.fullSearchResultsCache.delete(assistantClientId)
    }

    await options.saveSessionConfig(sessionId)
    await options.maybeRefreshSessionTitle(sessionId, questionText, answerText, searchResults)
  }

  const runStream = async (
    generator: AsyncGenerator<any, void>,
    sessionId: number,
    questionText: string,
    isTaskMode: boolean
  ): Promise<StreamOutcome> => {
    let answerText = ''
    let reasoningText = ''
    let finalSearchResults: any = null
    let finalStats: any = null
    const streamSessionId = sessionId
    let animFrameId: number | null = null
    let pendingAnswerUpdate = false
    let finished: StreamOutcome | null = null

    const scheduleStreamUpdate = () => {
      if (animFrameId !== null) return
      animFrameId = requestAnimationFrame(() => {
        animFrameId = null
        if (pendingAnswerUpdate) {
          currentStreamAnswer.value = answerText
          pendingAnswerUpdate = false
        }
      })
    }

    const flushStreamUpdates = () => {
      if (animFrameId !== null) {
        cancelAnimationFrame(animFrameId)
        animFrameId = null
      }
      if (pendingAnswerUpdate) {
        currentStreamAnswer.value = answerText
        pendingAnswerUpdate = false
      }
    }

    let streamStartTime: number | null = null
    try {
      for await (const chunk of generator) {
        if (currentStreamSessionId.value !== streamSessionId) {
          flushStreamUpdates()
          return 'detached'
        }

        if (!streamStartTime) streamStartTime = Date.now()

        if (chunk.type === 'search_result') {
          finalSearchResults = chunk.data
          currentStreamSearchResults.value = chunk.data
        } else if (chunk.type === 'reasoning_chunk') {
          reasoningText += chunk.content || ''
          currentStreamReasoning.value = reasoningText
        } else if (chunk.type === 'answer_chunk') {
          answerText += chunk.content || ''
          pendingAnswerUpdate = true
          if (!currentStreamAnswer.value) {
            currentStreamAnswer.value = answerText
            pendingAnswerUpdate = false
          } else {
            scheduleStreamUpdate()
          }
        } else if (chunk.type === 'done' || chunk.type === 'cancelled') {
          finished = chunk.type
          if (chunk.stats) finalStats = chunk.stats
          const memoryContextUsed = (chunk.data as any)?.memory_context_used
          if (memoryContextUsed && finalStats) {
            finalStats = { ...finalStats, memory_context_used: memoryContextUsed }
          }
          if (streamStartTime) {
            streamElapsedSeconds.value = Math.round((Date.now() - streamStartTime) / 1000)
          }
          flushStreamUpdates()
          const effectiveSearchResults = finalSearchResults || currentStreamSearchResults.value
          if (sessionId) {
            await finalizeAnswer(
              sessionId,
              questionText,
              answerText,
              reasoningText,
              effectiveSearchResults,
              finalStats,
              isTaskMode,
              undefined,
              streamElapsedSeconds.value
            )
          }
          clearActiveTask(sessionId)
          if (currentStreamSessionId.value === streamSessionId) {
            clearStreamState()
          }
        } else if (chunk.type === 'error') {
          flushStreamUpdates()
          finished = 'error'
          clearActiveTask(sessionId)
          if (isTaskMode) {
            pushIncompleteAnswer(
              sessionId,
              GENERATION_FAILED_ANSWER,
              reasoningText,
              currentStreamSearchResults.value,
              GENERATION_FAILED_ANSWER,
              'error'
            )
            if (options.onStreamDone) {
              await options.onStreamDone(sessionId)
            }
          } else {
            pushIncompleteAnswer(
              sessionId,
              GENERATION_FAILED_ANSWER,
              reasoningText,
              currentStreamSearchResults.value,
              GENERATION_FAILED_ANSWER,
              'error'
            )
            if (sessionId) {
              await options.persistAssistantMessage(
                sessionId,
                GENERATION_FAILED_ANSWER,
                reasoningText,
                currentStreamSearchResults.value,
                { generation_failed: true, error: chunk.error || '' },
                options.generateClientMessageId()
              )
            }
          }
          if (currentStreamSessionId.value === streamSessionId) {
            clearStreamState()
          }
        }
      }
    } catch (err: any) {
      flushStreamUpdates()
      const aborted = err?.name === 'AbortError'
      const abortReason = err?.cause ?? lastAbortReason.value
      if (aborted || abortReason === 'session_switch' || abortReason === 'page_leave') {
        return 'detached'
      }
      if (!finished) return 'dropped'
      return finished
    }

    if (finished) return finished
    if (currentStreamSessionId.value !== streamSessionId || lastAbortReason.value === 'session_switch' || lastAbortReason.value === 'page_leave') {
      return 'detached'
    }
    return 'dropped'
  }

  const subscribeTask = async (
    sessionId: number,
    taskId: string,
    questionText: string
  ) => {
    isProcessing.value = true
    currentStreamSessionId.value = sessionId
    currentTaskId.value = taskId
    lastAbortReason.value = null

    const controller = new AbortController()
    currentStreamController.value = controller
    const gen = subscribeTaskStream(taskId, 0, controller.signal)
    const outcome = await runStream(gen, sessionId, questionText, true)

    if (currentStreamSessionId.value === sessionId) {
      currentStreamController.value = null
    }

    if (outcome === 'dropped' && options.selectedSessionId.value === sessionId) {
      let status: Awaited<ReturnType<typeof getSessionQAStatus>> | null = null
      try {
        status = await getSessionQAStatus(sessionId)
      } catch {
        status = null
      }
      const terminal = Boolean(
        status?.active_task_status && TERMINAL_TASK_STATUSES.has(status.active_task_status)
      )
      clearActiveTask(sessionId)
      if (terminal && options.onStreamDone) {
        await options.onStreamDone(sessionId)
      } else {
        await recordGenerationFailure(sessionId)
      }
    }

    if (currentStreamSessionId.value === sessionId) {
      currentStreamSessionId.value = null
      currentTaskId.value = null
      isProcessing.value = false
    }
  }

  const attachSession = async (sessionId: number) => {
    if (!options.submitQuestion) return
    if (isProcessing.value && currentStreamSessionId.value === sessionId) return
    if (currentStreamSessionId.value != null && currentStreamSessionId.value !== sessionId) {
      detachCurrentStream('session_switch')
    }

    let status: Awaited<ReturnType<typeof getSessionQAStatus>>
    try {
      status = await getSessionQAStatus(sessionId)
    } catch {
      return
    }

    const alive = Boolean(
      status.active_task_id &&
      status.active_task_status &&
      !TERMINAL_TASK_STATUSES.has(status.active_task_status)
    )
    if (!alive) {
      clearActiveTask(sessionId)
      return
    }

    const stored = getStoredActiveTask(sessionId)
    const questionText = stored?.question || ''
    saveActiveTask(sessionId, status.active_task_id as string, questionText)
    ensureQuestionInHistory(questionText)
    clearStreamState()
    await subscribeTask(sessionId, status.active_task_id as string, questionText)
  }

  const startAsk = async (
    questionText: string,
    askOptions: StartAskOptions,
    requestOverride?: any
  ) => {
    let sessionId: number | null = null

    try {
      sessionId = await options.ensureSessionId(questionText)
    } catch (error: any) {
      options.toast.error(error.message || '创建会话失败')
      return
    }

    if (currentStreamSessionId.value && currentStreamSessionId.value !== sessionId) {
      detachCurrentStream('session_switch')
    } else if (currentStreamSessionId.value === sessionId) {
      detachCurrentStream('new_request')
    }

    lastAbortReason.value = null
    currentStreamSessionId.value = sessionId
    isProcessing.value = true

    let userClientId: string | undefined
    if (askOptions.persistUser) userClientId = options.generateClientMessageId()

    if (askOptions.pushUser) {
      options.chatHistory.value.push({
        type: 'question',
        content: questionText,
        client_message_id: userClientId,
        status: 'ok',
        _key: options.makeMessageKey({ client_message_id: userClientId, type: 'question' })
      })
    }

    clearStreamState()

    if (askOptions.pushUser) {
      options.question.value = ''
      if (options.textareaRef.value) {
        options.textareaRef.value.style.height = 'auto'
      }
    }

    const request = {
      ...(requestOverride ?? options.buildRequestPayload(questionText)),
      session_id: sessionId,
    }
    const llmParameters = request?.llm_parameters || {}
    const enableStream = llmParameters.stream !== false
    const isTaskMode = enableStream && Boolean(options.submitQuestion)

    try {
      if (enableStream) {
        const controller = new AbortController()
        currentStreamController.value = controller

        if (isTaskMode && options.submitQuestion && sessionId) {
          const cid = userClientId || options.generateClientMessageId()
          if (askOptions.persistUser) {
            options.saveLastQuestionCache(sessionId, questionText)
          }

          let submitResult: { task_id: string; status: string }
          try {
            submitResult = await options.submitQuestion(request, cid, askOptions.persistUser)
          } catch (err: any) {
            options.toast.error(formatSubmitError(err))
            isProcessing.value = false
            currentStreamSessionId.value = null
            return
          }

          currentTaskId.value = submitResult.task_id
          saveActiveTask(sessionId, submitResult.task_id, questionText)

          if (submitResult.status === 'queued') {
            options.toast.warning('当前有问答正在生成，已进入排队（队列 1/1）')
          }

          await subscribeTask(sessionId, submitResult.task_id, questionText)
        } else {
          if (sessionId && askOptions.persistUser) {
            options.saveLastQuestionCache(sessionId, questionText)
            const saved = await options.persistUserMessage(sessionId, questionText, userClientId)
            if (!saved) {
              const lastMessage = options.chatHistory.value.findLast(
                message => message.type === 'question' && message.content === questionText
              )
              if (lastMessage) lastMessage.status = 'failed'
            }
          }
          const gen = documentQAStream(request, controller.signal)
          const outcome = await runStream(gen, sessionId, questionText, false)
          if (outcome === 'dropped' && sessionId && isViewingSession(sessionId)) {
            await recordGenerationFailure(sessionId)
          }
        }
      } else {
        if (sessionId && askOptions.persistUser) {
          options.saveLastQuestionCache(sessionId, questionText)
          await options.persistUserMessage(sessionId, questionText, userClientId)
        }

        const response = await documentQASearch(request)
        if (response.success && response.data) {
          const answerText = response.data.answer
          const reasoningText = response.data.reasoning_content || ''
          currentStreamAnswer.value = answerText
          currentStreamReasoning.value = reasoningText
          currentStreamSearchResults.value = response.data.search_results

          if (sessionId) {
            await finalizeAnswer(
              sessionId,
              questionText,
              answerText,
              reasoningText,
              response.data.search_results,
              response.data.stats,
              false
            )
          }
          if (currentStreamSessionId.value === sessionId) {
            clearStreamState()
          }
        } else if (sessionId) {
          pushIncompleteAnswer(
            sessionId,
            GENERATION_FAILED_ANSWER,
            '',
            null,
            GENERATION_FAILED_ANSWER,
            'error'
          )
          await options.persistAssistantMessage(
            sessionId,
            GENERATION_FAILED_ANSWER,
            '',
            null,
            { generation_failed: true, error: response.message || '知识问答失败' },
            options.generateClientMessageId()
          )
        }
      }
    } catch (error: any) {
      if (error?.name !== 'AbortError' && sessionId) {
        pushIncompleteAnswer(
          sessionId,
          GENERATION_FAILED_ANSWER,
          '',
          null,
          GENERATION_FAILED_ANSWER,
          'error'
        )
        await options.persistAssistantMessage(
          sessionId,
          GENERATION_FAILED_ANSWER,
          '',
          null,
          { generation_failed: true, error: error.message || '知识问答失败' },
          options.generateClientMessageId()
        )
      }
    } finally {
      if (currentStreamSessionId.value === sessionId) {
        currentStreamController.value = null
        currentStreamSessionId.value = null
        currentTaskId.value = null
        isProcessing.value = false
      }
    }
  }

  const handleAsk = async () => {
    if (!options.isAuthenticated.value) {
      options.toast.error('请先登录后再使用知识问答')
      options.onUnauthenticated()
      return
    }
    if (!options.canSubmit.value) return
    if (isProcessing.value && currentStreamSessionId.value === options.selectedSessionId.value) return

    const questionText = options.question.value.trim()
    await startAsk(questionText, { persistUser: true, pushUser: true })
  }

  const stopGenerating = async () => {
    if (!isProcessing.value) return
    const taskId = currentTaskId.value
    const sessionId = currentStreamSessionId.value
    const snapshotAnswer = currentStreamAnswer.value
    const snapshotReasoning = currentStreamReasoning.value
    const snapshotSearch = currentStreamSearchResults.value
    if (taskId) {
      try {
        await cancelQATask(taskId)
        for (let i = 0; i < 20; i += 1) {
          const status = await getSessionQAStatus(sessionId as number)
          if (!status.active_task_id || TERMINAL_TASK_STATUSES.has(status.active_task_status || '')) break
          await new Promise(resolve => setTimeout(resolve, 100))
        }
      } catch (error: any) {
        options.toast.error(error.message || '停止失败')
      }
      if (sessionId != null) clearActiveTask(sessionId)
    }
    detachCurrentStream('manual_stop')
    if (sessionId && options.onStreamDone) {
      await options.onStreamDone(sessionId)
    }
    const last = options.chatHistory.value[options.chatHistory.value.length - 1]
    if (sessionId && last?.type === 'question' && (snapshotAnswer || snapshotReasoning)) {
      pushIncompleteAnswer(
        sessionId,
        snapshotAnswer,
        snapshotReasoning,
        snapshotSearch,
        '（已停止生成）',
        'cancelled'
      )
    }
    options.toast.warning('已停止当前生成')
  }

  const handlePrimaryAction = async () => {
    if (isProcessing.value) {
      await stopGenerating()
      return
    }
    await handleAsk()
  }

  const regenerateAnswer = async (answerIndex?: number) => {
    if (typeof answerIndex !== 'number') return
    if (isProcessing.value && currentStreamSessionId.value === options.selectedSessionId.value) return
    const current = options.chatHistory.value[answerIndex]
    const questionText = current?.type === 'question'
      ? (current.content || '')
      : findQuestionForAnswer(answerIndex)
    if (!questionText) {
      options.toast.warning('未找到对应的提问，无法重新生成')
      return
    }
    // 作为新一轮提问展示并落库，避免新回答出现在底部却对不上问题
    await startAsk(questionText, { persistUser: true, pushUser: true })
  }

  return {
    isProcessing,
    currentStreamAnswer,
    currentStreamReasoning,
    currentStreamSearchResults,
    currentStreamSteps,
    streamElapsedSeconds,
    showCurrentStreamResults,
    streamThinkingCollapsed,
    lastAbortReason,
    currentStreamSessionId,
    currentTaskId,
    toggleCurrentStreamResults,
    detachCurrentStream,
    attachSession,
    handleAsk,
    handlePrimaryAction,
    stopGenerating,
    regenerateAnswer,
    checkAndReconnectTask: attachSession,
  }
}
