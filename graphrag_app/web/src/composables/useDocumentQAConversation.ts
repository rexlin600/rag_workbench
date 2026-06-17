import { ref, type Ref } from 'vue'
import { documentQASearch, documentQAStream, subscribeTaskStream, getSessionQAStatus } from '@/services/chat/documentQAApi'
import { appStorage, STORAGE_KEYS } from '@/utils/storage'

type ActiveTaskEntry = { taskId: string; question: string; ts: number }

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
  // Discard stale entries older than 2 hours (matches Redis TTL)
  if (Date.now() - entry.ts > 7_200_000) {
    clearActiveTask(sessionId)
    return null
  }
  return entry
}

// ── Types ─────────────────────────────────────────────────────────────────────

type ConversationMessage = {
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

type PendingQuestion = {
  sessionId: number
  content: string
  createdAt: number
}

type InterruptedDraft = {
  sessionId: number
  question: string
  answer: string
  reasoning: string
  searchResults: any
  requestPayload: any
  createdAt: number
}

type ToastLike = {
  success: (message: string) => void
  error: (message: string) => void
  warning: (message: string) => void
}

type StartAskOptions = {
  persistUser: boolean
  pushUser: boolean
  resumeDraft?: InterruptedDraft | null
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
  /** Called after a task-based stream completes so the caller can reload DB messages. */
  onStreamDone?: (sessionId: number) => Promise<void>
  /**
   * Submit question via the task-based API. When provided, streaming uses
   * the background-task flow (generation survives page refresh).
   * Signature: (request, userClientId, persistUser) => Promise<{task_id, status}>
   */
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
  savePendingQuestion: (sessionId: number, content: string) => void
  readPendingQuestion: () => PendingQuestion | null
  clearPendingQuestion: () => void
  generateClientMessageId: () => string
  makeMessageKey: (payload: { id?: number; client_message_id?: string; type?: string }) => string
  cloneIfDefined: <T>(value: T) => T | null
  isSameRequestConfig: (a: any, b: any) => boolean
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
  const currentStreamSteps = ref<string[]>([])
  const streamElapsedSeconds = ref(0)
  const pendingQuestion = ref<PendingQuestion | null>(null)
  const interruptedDraft = ref<InterruptedDraft | null>(null)
  const lastAbortReason = ref<string | null>(null)
  const currentStreamSessionId = ref<number | null>(null)
  const currentStreamController = ref<AbortController | null>(null)
  /** Tracks whether we're in task-based mode for the current stream. */
  const currentTaskId = ref<string | null>(null)

  let lastQuestionText: string | null = null
  let lastRequestPayload: any = null

  const toggleCurrentStreamResults = () => {
    showCurrentStreamResults.value = !showCurrentStreamResults.value
  }

  const clearStreamState = () => {
    currentStreamAnswer.value = ''
    currentStreamReasoning.value = ''
    currentStreamSearchResults.value = null
    showCurrentStreamResults.value = false
    currentStreamSteps.value = []
    streamElapsedSeconds.value = 0
  }

  const buildContinuationPrompt = (questionText: string, partialAnswer: string) => {
    return [
      `原始问题：${questionText}`,
      '你上一轮回答在中途被停止，下面是已经输出的答案片段。',
      '请基于该片段继续补全，不要重复已输出内容，只输出续写部分。',
      '【已输出答案】',
      partialAnswer || '（暂无已输出答案）'
    ].join('\n')
  }

  const snapshotInterruptedDraft = (
    sessionId: number | null,
    questionText: string | null,
    requestPayload: any
  ) => {
    if (!sessionId || !questionText) return
    if (!currentStreamAnswer.value && !currentStreamReasoning.value) return
    interruptedDraft.value = {
      sessionId,
      question: questionText,
      answer: currentStreamAnswer.value,
      reasoning: currentStreamReasoning.value,
      searchResults: options.cloneIfDefined(currentStreamSearchResults.value),
      requestPayload: options.cloneIfDefined(requestPayload),
      createdAt: Date.now()
    }
  }

  const abortCurrentStream = (reason?: string) => {
    lastAbortReason.value = reason || null
    if (currentStreamController.value) {
      try {
        currentStreamController.value.abort(reason)
      } catch (_error) {
        // ignore abort errors
      }
    }
    currentStreamController.value = null
    currentStreamSessionId.value = null
    currentTaskId.value = null
    clearStreamState()
    isProcessing.value = false
  }

  const ensureQuestionInHistory = (questionText: string) => {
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

  /** Push completed answer to chatHistory. In task mode the backend already
   *  persisted the final DB state for this turn, so we skip frontend DB persistence
   *  and the chatHistory push (the reload will pick up the DB version). */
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
      // Task mode: backend persisted messages to DB. Skip the chatHistory push
      // to avoid duplicates — the DB reload below will include the new answer.
      if (options.onStreamDone) {
        await options.onStreamDone(sessionId)
      }
      await options.saveSessionConfig(sessionId)
      await options.maybeRefreshSessionTitle(sessionId, questionText, answerText, searchResults)
      return
    }

    // Legacy (direct-stream) flow: push to chatHistory and persist to DB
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
        showReasoning: false,
        reasoningContent: reasoningText || undefined,
        searchResults: options.summarizeSearchResults(searchResults) || null,
        qaStats: options.cloneIfDefined(stats),
        pipelineSteps: pipelineSteps?.length ? [...pipelineSteps] : undefined,
        pipelineElapsedSeconds: pipelineElapsedSeconds || undefined,
      })
    }

    // Legacy flow: frontend persists the assistant message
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

  /** Core streaming loop shared by both task-based and direct-stream flows.
   *  Returns the last seen stats (or null on abort/error). */
  const runStream = async (
    generator: AsyncGenerator<any, void>,
    sessionId: number,
    questionText: string,
    request: any,
    isTaskMode: boolean,
    resumeDraft?: InterruptedDraft | null
  ) => {
    let answerText = resumeDraft?.answer || ''
    let reasoningText = resumeDraft?.reasoning || ''
    let finalSearchResults: any = options.cloneIfDefined(resumeDraft?.searchResults) || null
    let finalStats: any = null

    if (resumeDraft) {
      currentStreamAnswer.value = answerText
      currentStreamReasoning.value = reasoningText
      currentStreamSearchResults.value = finalSearchResults
    }

    const streamSessionId = sessionId
    let animFrameId: number | null = null
    let pendingAnswerUpdate = Boolean(answerText)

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

    let finished = false
    let streamStartTime: number | null = null
    try {
      for await (const chunk of generator) {
        if (
          currentStreamSessionId.value !== streamSessionId ||
          options.selectedSessionId.value !== streamSessionId
        ) break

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
          scheduleStreamUpdate()
        } else if (chunk.type === 'node_progress') {
          const data = chunk.data as any
          if (data?.status === 'end' && data?.label) {
            currentStreamSteps.value = [...currentStreamSteps.value, data.label]
          }
        } else if (chunk.type === 'done') {
          finished = true
          if (chunk.stats) finalStats = chunk.stats
          if (streamStartTime) {
            streamElapsedSeconds.value = Math.round((Date.now() - streamStartTime) / 1000)
          }
          flushStreamUpdates()
          const effectiveSearchResults = finalSearchResults || currentStreamSearchResults.value
          options.toast.success('知识问答完成！')
          if (sessionId) {
            await finalizeAnswer(
              sessionId,
              questionText,
              answerText,
              reasoningText,
              effectiveSearchResults,
              finalStats,
              isTaskMode,
              currentStreamSteps.value,
              streamElapsedSeconds.value
            )
          }
          if (options.selectedSessionId.value === streamSessionId) {
            clearStreamState()
            options.clearPendingQuestion()
            pendingQuestion.value = null
            interruptedDraft.value = null
            if (isTaskMode) clearActiveTask(sessionId)
          }
        } else if (chunk.type === 'error') {
          flushStreamUpdates()
          if (!isTaskMode) snapshotInterruptedDraft(sessionId, questionText, request)
          if (isTaskMode) clearActiveTask(sessionId)
          options.toast.error(chunk.error || '知识问答失败')
          pendingQuestion.value = options.readPendingQuestion()
        } else {
          // 未知类型：静默忽略，保持向后兼容
          console.log('[未知chunk类型]', chunk.type, chunk)
        }
      }
    } catch (err: any) {
      flushStreamUpdates()
      if (err?.name !== 'AbortError') {
        if (!isTaskMode) snapshotInterruptedDraft(sessionId, questionText, request)
        // Do NOT clearActiveTask in task mode: a network drop doesn't mean the
        // backend task terminated. Let checkAndReconnectTask clean it up when
        // it detects done/error status on the next check.
        options.toast.error(err.message || '知识问答失败')
      }
      pendingQuestion.value = options.readPendingQuestion()
      return
    }

    if (!finished && options.selectedSessionId.value === streamSessionId) {
      flushStreamUpdates()
      if (!isTaskMode) snapshotInterruptedDraft(sessionId, questionText, request)
      // Same reasoning: ambiguous stream termination ≠ backend task failure.
      options.toast.error('生成中断，请重试')
      pendingQuestion.value = options.readPendingQuestion()
    }
  }

  const startAsk = async (
    questionText: string,
    askOptions: StartAskOptions,
    requestOverride?: any
  ) => {
    let sessionId: number | null = null
    abortCurrentStream('new_request')
    lastAbortReason.value = null
    isProcessing.value = true

    try {
      sessionId = await options.ensureSessionId(questionText)
    } catch (error: any) {
      options.toast.error(error.message || '创建会话失败')
      isProcessing.value = false
      return
    }

    lastQuestionText = questionText
    currentStreamSessionId.value = sessionId
    if (!askOptions.resumeDraft) interruptedDraft.value = null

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

    const request = requestOverride ?? options.buildRequestPayload(questionText)
    lastRequestPayload = request

    const llmParameters = request?.llm_parameters || {}
    const enableStream = llmParameters.stream !== false
    // Only use task mode when persistUser=true; regenerate/resume flows pass
    // persistUser:false and must NOT hit /submit (which unconditionally writes a user message).
    const isTaskMode = enableStream && Boolean(options.submitQuestion) && askOptions.persistUser

    try {
      if (enableStream) {
        const controller = new AbortController()
        currentStreamController.value = controller

        if (isTaskMode && options.submitQuestion && sessionId) {
          // ── Task-based flow ──────────────────────────────────────────────
          const cid = userClientId || options.generateClientMessageId()

          if (askOptions.persistUser) {
            options.saveLastQuestionCache(sessionId, questionText)
            options.savePendingQuestion(sessionId, questionText)
            pendingQuestion.value = options.readPendingQuestion()
          }

          let submitResult: { task_id: string; status: string }
          try {
            submitResult = await options.submitQuestion(request, cid, askOptions.persistUser)
          } catch (err: any) {
            options.toast.error(err.message || '提交问答失败')
            isProcessing.value = false
            return
          }

          const taskId = submitResult.task_id
          currentTaskId.value = taskId
          saveActiveTask(sessionId, taskId, questionText)

          if (submitResult.status === 'queued') {
            options.toast.warning('当前有问答正在生成，已进入排队（队列 1/1）')
          }

          const gen = subscribeTaskStream(taskId, 0, controller.signal)
          await runStream(gen, sessionId, questionText, request, true, askOptions.resumeDraft)
        } else {
          // ── Legacy direct-stream flow ────────────────────────────────────
          if (sessionId && askOptions.persistUser) {
            options.saveLastQuestionCache(sessionId, questionText)
            options.savePendingQuestion(sessionId, questionText)
            pendingQuestion.value = options.readPendingQuestion()
            const saved = await options.persistUserMessage(sessionId, questionText, userClientId)
            if (!saved) {
              const lastMessage = options.chatHistory.value.findLast(
                message => message.type === 'question' && message.content === questionText
              )
              if (lastMessage) lastMessage.status = 'failed'
            }
          }
          const gen = documentQAStream(request, controller.signal)
          await runStream(gen, sessionId, questionText, request, false, askOptions.resumeDraft)
        }
      } else {
        // ── Non-streaming fallback ───────────────────────────────────────
        if (sessionId && askOptions.persistUser) {
          options.saveLastQuestionCache(sessionId, questionText)
          options.savePendingQuestion(sessionId, questionText)
          pendingQuestion.value = options.readPendingQuestion()
          await options.persistUserMessage(sessionId, questionText, userClientId)
        }

        const response = await documentQASearch(request)
        if (response.success && response.data) {
          if (options.selectedSessionId.value !== sessionId) return

          const isContinuation = Boolean(askOptions.resumeDraft)
          const answerText = isContinuation
            ? `${askOptions.resumeDraft!.answer}${response.data.answer || ''}`
            : response.data.answer
          const reasoningText = isContinuation
            ? `${askOptions.resumeDraft!.reasoning}${response.data.reasoning_content || ''}`
            : (response.data.reasoning_content || '')

          currentStreamAnswer.value = answerText
          currentStreamReasoning.value = reasoningText
          currentStreamSearchResults.value = response.data.search_results

          options.toast.success('知识问答完成！')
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
          if (options.selectedSessionId.value === sessionId) {
            clearStreamState()
            options.clearPendingQuestion()
            pendingQuestion.value = null
            interruptedDraft.value = null
          }
        } else {
          snapshotInterruptedDraft(sessionId, questionText, request)
          options.toast.error(response.message || '知识问答失败')
          pendingQuestion.value = options.readPendingQuestion()
        }
      }
    } catch (error: any) {
      if (error?.name !== 'AbortError') {
        snapshotInterruptedDraft(sessionId, questionText, request)
        options.toast.error(error.message || '知识问答失败')
      }
      pendingQuestion.value = options.readPendingQuestion()
    } finally {
      if (currentStreamSessionId.value === sessionId) {
        currentStreamController.value = null
        currentStreamSessionId.value = null
        currentTaskId.value = null
        isProcessing.value = false
      }
    }
  }

  /**
   * Check localStorage for an active task on the given session and reconnect.
   * Should be called by the parent component after loading session messages.
   */
  const checkAndReconnectTask = async (sessionId: number) => {
    if (!options.submitQuestion) return  // only in task mode
    const stored = getStoredActiveTask(sessionId)
    if (!stored) return

    let alive = false
    let status: Awaited<ReturnType<typeof getSessionQAStatus>> | null = null
    try {
      status = await getSessionQAStatus(sessionId)
      alive = Boolean(
        status.active_task_id === stored.taskId &&
        status.active_task_status &&
        !['done', 'error'].includes(status.active_task_status)
      )
    } catch {
      // Transient failure (network hiccup, 5xx) — keep cached task alive
      // so refresh-resume can still reconnect. Only definitive responses
      // (done / error status) clear the task above.
      return
    }

    if (!alive) {
      // If the server still has a queued task and the stored entry is recent,
      // preserve it so a later reconnect attempt can pick it up once it goes active.
      if (!status?.has_queued || Date.now() - stored.ts >= 300_000) {
        clearActiveTask(sessionId)
      }
      return
    }

    // Task is still generating — reconnect
    if (isProcessing.value) return  // another stream already running

    const question = stored.question
    const taskId = stored.taskId

    isProcessing.value = true
    currentStreamSessionId.value = sessionId
    currentTaskId.value = taskId
    clearStreamState()

    ensureQuestionInHistory(question)
    options.toast.warning('正在恢复上次未完成的生成…')

    try {
      const controller = new AbortController()
      currentStreamController.value = controller
      const gen = subscribeTaskStream(taskId, 0, controller.signal)
      await runStream(gen, sessionId, question, null, true, null)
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
    if (!options.canSubmit.value || isProcessing.value) return

    const questionText = options.question.value.trim()
    await startAsk(questionText, { persistUser: true, pushUser: true })
  }

  const stopGenerating = () => {
    if (!isProcessing.value) return
    snapshotInterruptedDraft(currentStreamSessionId.value, lastQuestionText, lastRequestPayload)
    abortCurrentStream('manual_stop')
    pendingQuestion.value = options.readPendingQuestion()
    options.toast.warning('已停止当前生成')
  }

  const handlePrimaryAction = async () => {
    if (isProcessing.value) {
      stopGenerating()
      return
    }
    await handleAsk()
  }

  const regenerateAnswer = async (answerIndex?: number) => {
    if (typeof answerIndex !== 'number') return
    if (isProcessing.value) return
    const questionText = findQuestionForAnswer(answerIndex)
    if (!questionText) {
      options.toast.warning('未找到对应的提问，无法重新生成')
      return
    }
    options.clearPendingQuestion()
    pendingQuestion.value = null
    interruptedDraft.value = null
    await startAsk(questionText, { persistUser: false, pushUser: false })
  }

  const resumePendingQuestion = async () => {
    if (!pendingQuestion.value || !options.selectedSessionId.value) return
    const draft =
      interruptedDraft.value &&
      interruptedDraft.value.sessionId === pendingQuestion.value.sessionId &&
      interruptedDraft.value.question === pendingQuestion.value.content
        ? interruptedDraft.value
        : null

    if (lastRequestPayload && lastQuestionText === pendingQuestion.value.content) {
      const currentPayload = options.buildRequestPayload(pendingQuestion.value.content)
      if (options.isSameRequestConfig(lastRequestPayload, currentPayload)) {
        const nextRequest = draft
          ? { ...lastRequestPayload, question: buildContinuationPrompt(pendingQuestion.value.content, draft.answer) }
          : lastRequestPayload
        await startAsk(
          pendingQuestion.value.content,
          { persistUser: false, pushUser: false, resumeDraft: draft },
          nextRequest
        )
      } else {
        options.toast.warning('配置已变化，继续生成将使用当前配置')
        const nextRequest = draft
          ? { ...currentPayload, question: buildContinuationPrompt(pendingQuestion.value.content, draft.answer) }
          : currentPayload
        await startAsk(
          pendingQuestion.value.content,
          { persistUser: false, pushUser: false, resumeDraft: draft },
          nextRequest
        )
      }
      return
    }
    ensureQuestionInHistory(pendingQuestion.value.content)
    const fallbackRequest = draft
      ? {
          ...options.buildRequestPayload(pendingQuestion.value.content),
          question: buildContinuationPrompt(pendingQuestion.value.content, draft.answer)
        }
      : undefined
    await startAsk(
      pendingQuestion.value.content,
      { persistUser: false, pushUser: false, resumeDraft: draft },
      fallbackRequest
    )
  }

  const regeneratePendingQuestion = async () => {
    if (!pendingQuestion.value || !options.selectedSessionId.value) return
    const text = pendingQuestion.value.content
    options.clearPendingQuestion()
    pendingQuestion.value = null
    interruptedDraft.value = null
    ensureQuestionInHistory(text)
    await startAsk(text, { persistUser: false, pushUser: false })
  }

  return {
    isProcessing,
    currentStreamAnswer,
    currentStreamReasoning,
    currentStreamSearchResults,
    currentStreamSteps,
    streamElapsedSeconds,
    showCurrentStreamResults,
    pendingQuestion,
    interruptedDraft,
    lastAbortReason,
    currentStreamSessionId,
    currentTaskId,
    toggleCurrentStreamResults,
    abortCurrentStream,
    handleAsk,
    handlePrimaryAction,
    stopGenerating,
    regenerateAnswer,
    resumePendingQuestion,
    regeneratePendingQuestion,
    checkAndReconnectTask,
  }
}
