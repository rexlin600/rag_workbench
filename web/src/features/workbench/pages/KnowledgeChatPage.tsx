import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { useQueries, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { Citation, LibraryRef, Preset, Session } from '@/api/generated/model'
import {
  getGetSessionQueryKey,
  getListSessionsQueryKey,
  getSubmitQaAnswerUrl,
  useCreateSession,
  useDeleteSession,
  useGetSession,
  useListPresets,
  useListSessions,
  useUpdateSession,
} from '@/api/generated/qa/qa'
import { getListVectorCollectionsQueryOptions } from '@/api/generated/pipeline/pipeline'
import { useListLlmConfigs, useListVectorStores } from '@/api/generated/model-management/model-management'
import { useSSE } from '@/api/sse'
import { ChatComposer, effortLabel as effortText, type ReasoningEffort } from '../components/ChatComposer'
import { ChatStream, type DisplayMessage } from '../components/ChatStream'
import { ChunkViewerDialog } from '../components/ChunkViewerDialog'
import { CitationDialog } from '../components/CitationPanel'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { SessionSidebar } from '../components/SessionSidebar'
import { buildSessionMarkdown, downloadTextFile, findCitation } from '../lib/markdown'

const SESSIONS_PARAMS = { page: 1, size: 100 } as const

interface LiveState {
  question: string
  text: string
  reasoning: string
  stage: string
  percent?: number
  tokens: number
  citations: Citation[]
  startedAt: number
  modelLabel: string
  effortLabel: string
  settled: boolean
  error?: string
}

/**
 * 知识问答（/workbench/chat 与 /workbench/chat/s/:sessionId）：
 * 三栏 = 会话列表 · 消息流 + Composer · 引用面板（角标联动 + 分块查看 + 图谱缩略）。
 * 流式走 useSSE() POST /api/v1/qa/answers；发送前无会话则先 createSession；断线不自动重发。
 */
export function Component() {
  const { sessionId: sessionIdParam } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { stream, stop } = useSSE()

  // ── 会话与选中态（activeId 本地维护：发送时建会话仅 replaceState，避免路由切换打断流式） ──
  const [activeId, setActiveId] = useState<number | null>(sessionIdParam ? Number(sessionIdParam) : null)
  const activeIdRef = useRef<number | null>(activeId)
  activeIdRef.current = activeId
  useEffect(() => {
    if (sessionIdParam != null) setActiveId(Number(sessionIdParam))
  }, [sessionIdParam])

  const [search, setSearch] = useState('')
  const [paneOpen, setPaneOpen] = useState(false)
  const [input, setInput] = useState('')

  // ── 数据（全部来自 generated hooks） ──
  const sessionsQuery = useListSessions({ ...SESSIONS_PARAMS })
  const sessions = sessionsQuery.data?.data.items ?? []
  const sessionQuery = useGetSession(activeId ?? 0, { query: { enabled: activeId != null } })
  const detail = sessionQuery.data?.data
  const messages = useMemo(() => detail?.messages ?? [], [detail])

  const presetsQuery = useListPresets()
  const presets = useMemo(() => presetsQuery.data?.data ?? [], [presetsQuery.data])
  const enabledPresets = useMemo(() => presets.filter((p) => p.enabled), [presets])

  const llmQuery = useListLlmConfigs({ page: 1, size: 100 })
  const models = useMemo(
    () =>
      (llmQuery.data?.data.items ?? [])
        .filter((c) => c.is_enabled !== false)
        .map((c) => ({
          key: `${c.provider}/${c.model_name}`,
          label: c.model_display_name || c.model_name,
          provider: c.provider,
        })),
    [llmQuery.data],
  )

  // ── Composer 运行时选择（默认取当前预设 / 第一个可用模型） ──
  const [presetId, setPresetId] = useState<number | undefined>(undefined)
  const [modelKey, setModelKey] = useState<string | undefined>(undefined)
  const [effort, setEffort] = useState<ReasoningEffort>('off')

  // ── 知识库选择（契约 R2：QaAnswerRequest.libraries = LibraryRef[]，三元组匹配 studio_collection_metadata） ──
  const [libraryRefs, setLibraryRefs] = useState<LibraryRef[]>([])
  const storesQuery = useListVectorStores({ page: 1, size: 50 })
  const stores = useMemo(() => storesQuery.data?.data.items ?? [], [storesQuery.data])
  const collectionQueries = useQueries({
    queries: stores
      .filter((st) => st.provider && st.vector_db_name)
      .map((st) => getListVectorCollectionsQueryOptions(st.provider, st.vector_db_name, { page: 1, size: 100 })),
  })
  const kbOptions = useMemo(
    () =>
      collectionQueries.flatMap((q, i) => {
        const items = (q.data?.data?.items ?? []) as unknown as Array<Record<string, unknown>>
        const store = stores[i]
        return items
          .map((c) => ({
            ref: {
              provider: store?.provider ?? '',
              db: store?.vector_db_name ?? '',
              collection: String(c.name ?? ''),
            } satisfies LibraryRef,
            name: String(c.name ?? ''),
            hybrid: Boolean(c.enable_hybrid_search),
            graph: Boolean(c.graph_built),
          }))
          .filter((c) => c.name !== '')
      }),
    [collectionQueries, stores],
  )

  useEffect(() => {
    if (presetId == null) {
      const current = presets.find((p) => p.is_current && p.enabled) ?? enabledPresets[0]
      if (current) setPresetId(current.id)
    }
  }, [presets, enabledPresets, presetId])

  useEffect(() => {
    if (modelKey == null && models.length > 0) setModelKey(models[0].key)
  }, [models, modelKey])

  const currentPreset: Preset | undefined = presets.find((p) => p.id === presetId)
  // 预设 kb_filter 能力约束：过滤可选知识库（请求侧后端仍权威校验）
  const filter = currentPreset?.kb_filter ?? null
  const selectableKbs = useMemo(() => {
    const anyOf = filter?.any_of ?? []
    const allOf = filter?.all_of ?? []
    const noneOf = filter?.none_of ?? []
    return kbOptions.filter((kb) => {
      if (anyOf.length && !anyOf.some((cap) => (cap === 'hybrid' ? kb.hybrid : kb.graph))) return false
      if (allOf.length && !allOf.every((cap) => (cap === 'hybrid' ? kb.hybrid : kb.graph))) return false
      if (noneOf.length && noneOf.some((cap) => (cap === 'hybrid' ? kb.hybrid : kb.graph))) return false
      return true
    })
  }, [kbOptions, filter])

  // ── Mutations ──
  const createSession = useCreateSession()
  const updateSession = useUpdateSession()
  const deleteSession = useDeleteSession()

  const invalidateSessions = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: getListSessionsQueryKey({ ...SESSIONS_PARAMS }) })
  }, [queryClient])

  const invalidateDetail = useCallback(
    (id: number) => {
      void queryClient.invalidateQueries({ queryKey: getGetSessionQueryKey(id) })
    },
    [queryClient],
  )

  // ── 流式直播态 ──
  const [live, setLive] = useState<LiveState | null>(null)
  const liveRef = useRef<LiveState | null>(null)
  const [, setTick] = useState(0)
  const ticking = Boolean(live && !live.settled && !live.error)

  useEffect(() => {
    if (!ticking) return
    const timer = setInterval(() => setTick((x) => x + 1), 100)
    return () => clearInterval(timer)
  }, [ticking])

  // 服务端已持久化该条回答（done/stop/断线后回查成功）→ 撤下直播态，改由历史渲染
  useEffect(() => {
    if (!liveRef.current) return
    const startedAt = liveRef.current.startedAt - 2000
    const persisted = messages.some((m) => m.role === 'assistant' && Date.parse(m.created_at) >= startedAt)
    if (persisted) {
      liveRef.current = null
      setLive(null)
    }
  }, [messages])

  const patchLive = (patch: Partial<LiveState>) => {
    if (!liveRef.current) return
    liveRef.current = { ...liveRef.current, ...patch }
    setLive(liveRef.current)
  }

  const doSend = async (question: string) => {
    const text = question.trim()
    if (!text) {
      toast.error('请输入问题后再发送')
      return
    }
    if (liveRef.current) return
    if (libraryRefs.length === 0) {
      toast.error('请先在底部工具栏选择要检索的知识库')
      return
    }

    let sid = activeIdRef.current
    if (sid == null) {
      try {
        const res = await createSession.mutateAsync({ data: { title: text.slice(0, 24) } })
        sid = res.data.id
      } catch {
        return
      }
      activeIdRef.current = sid
      setActiveId(sid)
      // 深链 URL 同步但不走路由导航：避免路由分支切换重挂组件、丢失流式态
      window.history.replaceState(null, '', `/workbench/chat/s/${sid}`)
      invalidateSessions()
    }

    const state: LiveState = {
      question: text,
      text: '',
      reasoning: '',
      stage: '准备检索',
      tokens: 0,
      citations: [],
      startedAt: Date.now(),
      modelLabel: models.find((m) => m.key === modelKey)?.label ?? modelKey ?? '默认模型',
      effortLabel: `思考${effortText(effort)}`,
      settled: false,
    }
    liveRef.current = state
    setLive(state)
    setInput('')

    await stream(
      getSubmitQaAnswerUrl(),
      {
        question: text,
        session_id: sid,
        libraries: libraryRefs,
        ...(presetId != null ? { preset_id: presetId } : {}),
        ...(modelKey != null ? { model_key: modelKey } : {}),
        ...(effort !== 'off' ? { runtime_overrides: { reasoning_effort: effort } } : {}),
      },
      {
        onProgress: (d) => patchLive({ stage: d.stage, percent: d.percent }),
        onDelta: (d) =>
          patchLive({
            text: (liveRef.current?.text ?? '') + (d.text ?? ''),
            reasoning: (liveRef.current?.reasoning ?? '') + (d.reasoning ?? ''),
          }),
        onUsage: (d) => patchLive({ tokens: d.total_tokens ?? d.completion_tokens ?? 0 }),
        onDone: (d) => {
          patchLive({ citations: (d.citations as Citation[]) ?? [] })
          invalidateDetail(sid as number)
          invalidateSessions()
        },
        onError: (d) => {
          patchLive({ error: d.message || '生成失败' })
          if (d.code === 'network_error' || d.code === 'stream_interrupted') {
            toast.error(d.message, {
              description: '连接已中断，不会自动重发；已生成内容可回查会话获取',
            })
            invalidateDetail(sid as number)
          } else {
            toast.error(d.message)
          }
        },
      },
    )
  }

  const stopGen = () => {
    stop()
    if (liveRef.current) patchLive({ settled: true })
    toast('已停止生成')
    if (activeIdRef.current != null) invalidateDetail(activeIdRef.current)
  }

  // ── 引用联动（角标 → 右栏高亮 → 点击分块查看） ──
  const [citeFocus, setCiteFocus] = useState<{ key: string; no: number } | null>(null)
  const [citationOpen, setCitationOpen] = useState(false)
  const [chunkView, setChunkView] = useState<{ citation: Citation; order: number } | null>(null)

  const elapsedMs = live ? Date.now() - live.startedAt : 0

  const displayMessages: DisplayMessage[] = useMemo(() => {
    const history: DisplayMessage[] = messages.map((m) => ({
      key: `h${m.id}`,
      role: m.role,
      content: m.content,
      citations: m.citations ?? [],
      reasoning: m.reasoning,
      totalTokens: m.usage?.total_tokens,
      latencyMs: m.usage?.latency_ms,
      status: m.status,
      createdAt: m.created_at,
    }))
    if (!live) return history
    return [
      ...history,
      {
        key: 'live-user',
        role: 'user' as const,
        content: live.question,
        citations: [],
        createdAt: new Date(live.startedAt).toISOString(),
      },
      {
        key: 'live',
        role: 'assistant' as const,
        content: live.text,
        citations: live.citations,
        reasoning: live.reasoning || null,
        totalTokens: live.tokens || undefined,
        createdAt: new Date(live.startedAt).toISOString(),
        live: {
          modelLabel: live.modelLabel,
          effortLabel: live.effortLabel,
          stage: live.stage,
          percent: live.percent,
          elapsedMs,
          streaming: !live.settled && !live.error,
          error: live.error,
        },
      },
    ]
  }, [messages, live, elapsedMs])

  const panelSource = useMemo(() => {
    const focus = displayMessages.find((m) => m.key === citeFocus?.key)
    if (focus && focus.citations.length > 0) return focus
    return [...displayMessages].reverse().find((m) => m.role === 'assistant' && m.citations.length > 0)
  }, [displayMessages, citeFocus])
  const panelCitations = panelSource?.citations ?? []

  const onCite = (key: string, no: number) => {
    setCiteFocus({ key, no })
    setCitationOpen(true)
  }

  // ── 会话操作 ──
  const [deleting, setDeleting] = useState<Session | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const guardStreaming = () => {
    if (liveRef.current) {
      toast.info('回答生成中，请先停止或等待完成')
      return true
    }
    return false
  }

  const selectSession = (s: Session) => {
    if (guardStreaming()) return
    setPaneOpen(false)
    navigate(`/workbench/chat/s/${s.id}`)
  }

  const newSession = () => {
    if (guardStreaming()) return
    navigate('/workbench/chat')
  }

  const renameSession = (id: number, title: string) => {
    updateSession.mutate(
      { id, data: { title } },
      {
        onSuccess: () => {
          toast.success(`会话已重命名：${title}`)
          invalidateSessions()
          if (id === activeIdRef.current) invalidateDetail(id)
        },
      },
    )
  }

  const togglePin = (s: Session) => {
    updateSession.mutate(
      { id: s.id, data: { pinned: !s.pinned } },
      {
        onSuccess: () => {
          toast.success(s.pinned ? '已取消置顶' : '已置顶')
          invalidateSessions()
        },
      },
    )
  }

  const exportSession = (s: Session) => {
    if (s.id === activeIdRef.current && messages.length > 0) {
      const filename = sanitizeFilename(s.title)
      downloadTextFile(filename, buildSessionMarkdown(s.title, messages))
      toast.success(`已导出会话 Markdown：${filename}.md`)
      return
    }
    const target = sessions.find((x: { id: number; message_count?: number }) => x.id === s.id)
    if (!target || (target.message_count ?? 0) === 0) {
      toast.info('该会话暂无消息，无法导出')
      return
    }
    toast.info('已切换到该会话，可再次点击导出完整历史')
    navigate(`/workbench/chat/s/${s.id}`)
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    try {
      await deleteSession.mutateAsync({ id: deleting.id })
      toast.success(`已删除会话：${deleting.title}`)
      invalidateSessions()
      if (deleting.id === activeIdRef.current) navigate('/workbench/chat')
      setDeleting(null)
    } catch {
      /* 全局 onError toast 兜底 */
    } finally {
      setDeleteBusy(false)
    }
  }

  // 移动端会话栏：Esc 关闭
  useEffect(() => {
    if (!paneOpen) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setPaneOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [paneOpen])

  return (
    <div className="app-page chat-page" style={{ height: '100%', overflow: 'hidden' }}>
      <div className="content flush" style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
        <div className="tri chat-layout" style={{ height: '100%' }}>
          <SessionSidebar
            sessions={sessions}
            activeId={activeId}
            loading={sessionsQuery.isLoading}
            search={search}
            paneOpen={paneOpen}
            onSearchChange={setSearch}
            onClosePane={() => setPaneOpen(false)}
            onSelect={selectSession}
            onNew={newSession}
            onRename={(s, title) => renameSession(s.id, title)}
            onTogglePin={togglePin}
            onExport={exportSession}
            onDelete={(s) => setDeleting(s)}
          />

          <section
            className="pane mid chat-main"
            style={{
              position: 'relative',
              display: 'flex',
              flexDirection: 'column',
              overflow: 'hidden',
              background: 'var(--background)',
              borderRight: 0,
              borderLeft: 0,
            }}
          >
            <ChatStream
              messages={displayMessages}
              hasSession={activeId != null}
              onPickSuggestion={(t) => {
                setInput(t)
                document.getElementById('q-input')?.focus()
              }}
              onCite={onCite}
              onCopy={(text) => {
                void navigator.clipboard?.writeText(text)
                toast.success('已复制回答内容')
              }}
              onRegenerate={(m) => {
                const idx = displayMessages.indexOf(m)
                for (let i = idx - 1; i >= 0; i -= 1) {
                  if (displayMessages[i].role === 'user') {
                    void doSend(displayMessages[i].content)
                    return
                  }
                }
                toast.info('未找到对应的提问，无法重新生成')
              }}
              onStop={stopGen}
            />
            <ChatComposer
              value={input}
              onChange={setInput}
              onSend={() => void doSend(input)}
              streaming={Boolean(live && !live.settled && !live.error)}
              onStop={stopGen}
              presets={enabledPresets.map((p) => ({ id: p.id, name: p.name }))}
              presetId={presetId}
              onPresetChange={setPresetId}
              models={models}
              modelKey={modelKey}
              onModelChange={setModelKey}
              effort={effort}
              onEffortChange={setEffort}
              kbOptions={selectableKbs}
              libraryRefs={libraryRefs}
              onLibraryRefsChange={setLibraryRefs}
            />
          </section>

          <CitationDialog
            open={citationOpen}
            onOpenChange={setCitationOpen}
            citations={panelCitations}
            activeNo={citeFocus && citeFocus.key === panelSource?.key ? citeFocus.no : null}
            onSelect={(no) => {
              setCiteFocus({ key: panelSource?.key ?? '', no })
              const hit = findCitation(panelCitations, no)
              if (hit) {
                setCitationOpen(false)
                setChunkView(hit)
              }
            }}
          />
        </div>
      </div>

      <ChunkViewerDialog citation={chunkView} onClose={() => setChunkView(null)} />
      <ConfirmDialog
        open={deleting != null}
        title="删除会话"
        message={`将删除会话「${deleting?.title ?? ''}」及其全部消息与引用，此操作不可撤销。`}
        confirmLabel="删除会话"
        busy={deleteBusy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}

function sanitizeFilename(name: string): string {
  return (name || '会话').replace(/[\\/:*?"<>|]/g, '_')
}
