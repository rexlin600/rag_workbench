import { ref, type Ref } from 'vue'
import { documentQASearch, documentQAStream } from '@/services/documentQAApi'

const STREAM_UPDATE_INTERVAL = 260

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
  const pendingQuestion = ref<PendingQuestion | null>(null)
  const interruptedDraft = ref<InterruptedDraft | null>(null)
  const lastAbortReason = ref<string | null>(null)
  const currentStreamSessionId = ref<number | null>(null)
  const currentStreamController = ref<AbortController | null>(null)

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

  const finalizeAnswer = async (
    sessionId: number,
    questionText: string,
    answerText: string,
    reasoningText: string,
    searchResults: any,
    stats: any
  ) => {
    const assistantClientId = options.generateClientMessageId()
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
        qaStats: options.cloneIfDefined(stats)
      })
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
    if (!askOptions.resumeDraft) {
      interruptedDraft.value = null
    }

    let userClientId: string | undefined
    if (askOptions.persistUser) {
      userClientId = options.generateClientMessageId()
    }
    if (askOptions.pushUser) {
      options.chatHistory.value.push({
        type: 'question',
        content: questionText,
        client_message_id: userClientId,
        status: 'ok',
        _key: options.makeMessageKey({ client_message_id: userClientId, type: 'question' })
      })
    }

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

    try {
      const resumeDraft = askOptions.resumeDraft
      const isContinuation = Boolean(resumeDraft)
      let answerText = resumeDraft?.answer || ''
      let reasoningText = resumeDraft?.reasoning || ''
      let finalSearchResults: any = options.cloneIfDefined(resumeDraft?.searchResults) || null
      let finalStats: any = null

      if (isContinuation) {
        currentStreamAnswer.value = answerText
        currentStreamReasoning.value = reasoningText
        currentStreamSearchResults.value = finalSearchResults
      }

      if (enableStream) {
        const controller = new AbortController()
        currentStreamController.value = controller
        const streamSessionId = sessionId
        let streamUpdateTimer: ReturnType<typeof setTimeout> | null = null
        let pendingAnswerUpdate = Boolean(answerText)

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

        let finished = false
        for await (const chunk of documentQAStream(request, controller.signal)) {
          if (
            currentStreamSessionId.value !== streamSessionId ||
            options.selectedSessionId.value !== streamSessionId
          ) {
            break
          }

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
          } else if (chunk.type === 'done') {
            finished = true
            if (chunk.stats) {
              finalStats = chunk.stats
            }
            flushStreamUpdates()
            const effectiveSearchResults = finalSearchResults || currentStreamSearchResults.value
            options.toast.success('知识问答完成！')
            // 不 await：finalizeAnswer 开头的 chatHistory.push 是同步的，
            // 后续 DB 持久化在背景中运行，不阻塞 for-await 循环退出
            if (sessionId) {
              void finalizeAnswer(
                sessionId,
                questionText,
                answerText,
                reasoningText,
                effectiveSearchResults,
                finalStats
              )
            }
            if (options.selectedSessionId.value === streamSessionId) {
              clearStreamState()
              options.clearPendingQuestion()
              pendingQuestion.value = null
              interruptedDraft.value = null
            }
          } else if (chunk.type === 'error') {
            flushStreamUpdates()
            snapshotInterruptedDraft(sessionId, questionText, request)
            options.toast.error(chunk.error || '知识问答失败')
            pendingQuestion.value = options.readPendingQuestion()
          }
        }

        if (!finished && options.selectedSessionId.value === streamSessionId) {
          flushStreamUpdates()
          snapshotInterruptedDraft(sessionId, questionText, request)
          options.toast.error('生成中断，请重试')
          pendingQuestion.value = options.readPendingQuestion()
        }
      } else {
        const response = await documentQASearch(request)

        if (response.success && response.data) {
          if (options.selectedSessionId.value !== sessionId) {
            return
          }
          finalSearchResults = response.data.search_results
          answerText = isContinuation
            ? `${answerText}${response.data.answer || ''}`
            : response.data.answer
          reasoningText = isContinuation
            ? `${reasoningText}${response.data.reasoning_content || ''}`
            : (response.data.reasoning_content || '')
          finalStats = response.data.stats

          currentStreamAnswer.value = answerText
          currentStreamReasoning.value = reasoningText
          currentStreamSearchResults.value = finalSearchResults

          options.toast.success('知识问答完成！')
          if (sessionId) {
            await finalizeAnswer(
              sessionId,
              questionText,
              answerText,
              reasoningText,
              finalSearchResults,
              finalStats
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
    showCurrentStreamResults,
    pendingQuestion,
    interruptedDraft,
    lastAbortReason,
    currentStreamSessionId,
    toggleCurrentStreamResults,
    abortCurrentStream,
    handleAsk,
    handlePrimaryAction,
    stopGenerating,
    regenerateAnswer,
    resumePendingQuestion,
    regeneratePendingQuestion
  }
}
