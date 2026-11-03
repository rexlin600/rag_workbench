import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { useQueries, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { Citation, LibraryRef, Session } from '@/api/generated/model'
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
 * Nebula 减法：用户侧只感知「模型 + 思考强度」——问答预设自动采用「问答预设」页启用的
 * 默认预设（is_current + enabled）且不在此页暴露；知识库范围界面零选择，
 * 发送时自动携带全部满足预设 kb_filter 的库（契约 R2：libraries 必传）。
 * 流式走 useSSE() POST /api/v1/qa/answers；发送前无会话则先 createSession；断线不自动重发。
 */
export function Component() {
  const { sessionId: sessionIdParam } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { stream, stop } = useSSE()

  // ── 会话与选中态（activeId 本地维护：发送时建会话仅 replaceState，避免路由切换打断流式） ──
  // 路由是选中会话的唯一事实源：深链进入选中该会话，回到 /workbench/chat 则清空选中（新会话态）
  const [activeId, setActiveId] = useState<number | null>(sessionIdParam ? Number(sessionIdParam) : null)
  const activeIdRef = useRef<number | null>(activeId)
  activeIdRef.current = activeId
  useEffect(() => {
    setActiveId(sessionIdParam != null ? Number(sessionIdParam) : null)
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
  // 默认预设：问答预设页启用的当前预设（is_current + enabled）；本页不可切换，仅展示与随请求下发
  const defaultPreset = useMemo(() => presets.find((p) => p.is_current && p.enabled), [presets])

  const llmQuery = useListLlmConfigs({ page: 1, size: 100 })
  const models = useMemo(
    () =>
      (llmQuery.data?.data.items ?? [])
        .filter((c) => c.is_enabled !== false)
        .map((c) => ({
          key: `${c.provider}/${c.model_name}`,
          label: c.model_display_name || c.model_name,
          provider: c.provider,
          // 与后端 D4 校验同标准：仅显式 true 视为支持思考（缺省/false 均视为不支持）
          supportsReasoning: c.supports_reasoning === true,
        })),
    [llmQuery.data],
  )

  // ── Composer 运行时选择（模型与思考强度可调；预设不可选，跟随默认预设） ──
  const [modelKey, setModelKey] = useState<string | undefined>(undefined)
  const [effort, setEffort] = useState<ReasoningEffort>('off')

  // ── 知识库范围（Nebula 减法）：界面零选择，发送时自动携带全部满足默认预设
  //    kb_filter 能力约束的库（契约 R2：libraries 必传；范围 = 预设约束 ∩ 实际可选） ──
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
    if (modelKey == null && models.length > 0) setModelKey(models[0].key)
  }, [models, modelKey])

  // 切到不支持思考的模型时，档位复位为关（D4：后端会 422，前端不产生必失败的选择）
  useEffect(() => {
    if (modelKey != null && !models.find((m) => m.key === modelKey)?.supportsReasoning) setEffort('off')
  }, [models, modelKey])

  // 预设 kb_filter 能力约束：请求侧后端仍权威校验
  const filter = defaultPreset?.kb_filter ?? null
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

  // ── 直播态是否仍在推流；已停止/已失败视为残留态（不拦截操作，下次发送/新会话时清掉），
  //    否则一次失败的生成会永久卡死发送与新会话（仅剩一条自动消失的 toast，看起来像点击无反应） ──
  const streamingNow = () =>
    Boolean(liveRef.current && !liveRef.current.settled && !liveRef.current.error)

  const clearLive = () => {
    liveRef.current = null
    setLive(null)
  }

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
    if (streamingNow()) return
    if (liveRef.current) clearLive()
    if (selectableKbs.length === 0) {
      toast.error('暂无可用知识库：请先在知识库工作台完成文档检索索引')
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
        libraries: selectableKbs.map((kb) => kb.ref),
        ...(defaultPreset ? { preset_id: defaultPreset.id } : {}),
        ...(modelKey != null ? { model_key: modelKey } : {}),
        // D4 双保险：模型不支持思考时永不下发 reasoning_effort（正常情况下档位已被重置为关）
        ...(effort !== 'off' && models.find((m) => m.key === modelKey)?.supportsReasoning
          ? { runtime_overrides: { reasoning_effort: effort } }
          : {}),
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
    if (streamingNow()) {
      toast.info('回答生成中，请先停止或等待完成')
      return true
    }
    return false
  }

  const selectSession = (s: Session) => {
    if (guardStreaming()) return
    if (liveRef.current) clearLive()
    setPaneOpen(false)
    navigate(`/workbench/chat/s/${s.id}`)
  }

  const newSession = () => {
    if (guardStreaming()) return
    if (liveRef.current) clearLive()
    setPaneOpen(false)
    // 显式重置选中态（不能只靠导航：发送首条消息后路由与真实 URL 已不同步，
    // navigate('/workbench/chat') 可能与当前路由位置相同而不触发任何状态变化）
    window.history.replaceState(null, '', '/workbench/chat')
    setActiveId(null)
    setSearch('')
    if (sessionIdParam != null) navigate('/workbench/chat', { replace: true })
    // 空态下点击也有可感知反馈：聚焦输入框准备提问
    document.getElementById('q-input')?.focus()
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
    if (liveRef.current) clearLive()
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
              models={models}
              modelKey={modelKey}
              onModelChange={setModelKey}
              effort={effort}
              onEffortChange={setEffort}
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
