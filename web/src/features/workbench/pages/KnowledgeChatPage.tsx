import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { TriangleAlert } from 'lucide-react'
import type { Citation, Session } from '@/api/generated/model'
import {
  getGetSessionQueryKey,
  getListSessionsQueryKey,
  getSubmitQaAnswerUrl,
  useCreateSession,
  useDeleteSession,
  useDeleteSessionMessage,
  useGetSession,
  useListPresets,
  useListSessions,
  useUpdateSession,
} from '@/api/generated/qa/qa'
import { useListKnowledgeBases } from '@/api/generated/pipeline/pipeline'
import { useListLlmConfigs } from '@/api/generated/model-management/model-management'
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
  /** done 正常完成（区别于用户停止：已完成不显示「已停止」） */
  completed: boolean
  error?: string
  errorCode?: string
}

/**
 * 知识问答（/workbench/chat 与 /workbench/chat/s/:sessionId）：
 * 三栏 = 会话列表 · 消息流 + Composer · 引用面板（角标联动 + 分块查看 + 图谱缩略）。
 * Nebula 减法：用户侧只感知「模型 + 思考强度」——问答预设自动采用「问答预设」页启用的
 * 默认预设（is_current + enabled）且不在此页暴露；知识库范围界面零选择，
 * 发送时自动携带全部可用知识库（资源绑定改造：请求 knowledge_base_ids，
 * 每个知识库按自身绑定运行时独立解析向量存储/图存储；不再按物理集合直指，
 * 避免误检索未归属知识库的遗留/评测集合）。
 * 流式走 useSSE() POST /api/v1/qa/answers；发送前无会话则先 createSession；断线不自动重发。
 * 直播态按会话各一份（lives）：生成中可自由切换/新建会话甚至并行提问，后台流继续推、
 * 切回即见（进行中或已完成的答案）；切换绝不 abort 流（后端断连会取消生成并按 canceled 落库）。
 */
export function Component() {
  const { sessionId: sessionIdParam } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { stream } = useSSE()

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
  // 默认档位「中等」（UI 低/中/高/极高 ↔ 后端 minimal/low/medium/high；off 仅前端本地态）
  const [effort, setEffort] = useState<ReasoningEffort>('low')

  // ── 知识库范围（Nebula 减法）：界面零选择，发送时自动携带全部可用知识库。
  //    资源绑定改造：请求按逻辑知识库 ID（knowledge_base_ids）指定检索范围，
  //    后端按各库自身绑定运行时独立解析向量存储/图存储；不再按物理集合直指，
  //    避免误检索未归属任何知识库的遗留/评测集合（如 fanren_story）。
  //    客户端仅做可用性预筛（后端权威校验）：未归档 + 已激活索引修订 + 嵌入模型就绪。 ──
  const kbsQuery = useListKnowledgeBases({ page: 1, size: 100 })
  const knowledgeBases = useMemo(() => kbsQuery.data?.data.items ?? [], [kbsQuery.data])
  const selectableKbs = useMemo(
    () =>
      knowledgeBases.filter(
        (kb) =>
          kb.status !== 'archived' && kb.active_index_revision_id != null && !!kb.embedding_model,
      ),
    [knowledgeBases],
  )

  useEffect(() => {
    if (modelKey == null && models.length > 0) setModelKey(models[0].key)
  }, [models, modelKey])

  // 切到不支持思考的模型时，档位复位为关（D4：后端会 422，前端不产生必失败的选择）；
  // 切回支持思考的模型时若仍处于关，恢复默认档「中等」
  useEffect(() => {
    const current = models.find((m) => m.key === modelKey)
    if (modelKey == null) return
    if (!current?.supportsReasoning) setEffort('off')
    else setEffort((prev) => (prev === 'off' ? 'low' : prev))
  }, [models, modelKey])

  // 预设 kb_filter 能力约束：请求侧后端权威校验（kb_filter 作用于解析出的主检索单元）

  // ── Mutations ──
  const createSession = useCreateSession()
  const updateSession = useUpdateSession()
  const deleteSession = useDeleteSession()
  const deleteMessage = useDeleteSessionMessage()

  const invalidateSessions = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: getListSessionsQueryKey({ ...SESSIONS_PARAMS }) })
  }, [queryClient])

  const invalidateDetail = useCallback(
    (id: number) => {
      void queryClient.invalidateQueries({ queryKey: getGetSessionQueryKey(id) })
    },
    [queryClient],
  )

  // ── 流式直播态（按会话各一份）：live 取当前选中会话的一份用于渲染 ──
  const [lives, setLives] = useState<Record<number, LiveState>>({})
  const livesRef = useRef<Record<number, LiveState>>({})
  // 每会话当前流的停止句柄：切走不 abort，仅停止/删除该会话时使用
  const controllersRef = useRef<Record<number, AbortController>>({})
  const [, setTick] = useState(0)
  const live = activeId != null ? lives[activeId] ?? null : null
  const ticking = Object.values(lives).some((l) => !l.settled && !l.error)

  useEffect(() => {
    if (!ticking) return
    const timer = setInterval(() => setTick((x) => x + 1), 100)
    return () => clearInterval(timer)
  }, [ticking])

  // 服务端已持久化该条回答（done/stop/断线后回查成功）→ 撤下该会话直播态，改由历史渲染
  useEffect(() => {
    if (activeId == null) return
    const current = livesRef.current[activeId]
    if (!current) return
    const startedAt = current.startedAt - 2000
    const persisted = messages.some((m) => m.role === 'assistant' && Date.parse(m.created_at) >= startedAt)
    if (persisted) {
      const map = { ...livesRef.current }
      delete map[activeId]
      livesRef.current = map
      setLives(map)
    }
  }, [messages, activeId])

  // ── 该会话直播态是否仍在推流；已停止/已失败视为残留态（不拦截任何导航，重发时被新直播态覆盖），
  //    否则一次失败的生成会永久卡死该会话的发送（仅剩一条自动消失的 toast，看起来像点击无反应） ──
  const streamingNow = (sid: number | null) => {
    if (sid == null) return false
    const current = livesRef.current[sid]
    return Boolean(current && !current.settled && !current.error)
  }

  const setLiveFor = (sid: number, next: LiveState | null) => {
    const map = { ...livesRef.current }
    if (next == null) delete map[sid]
    else map[sid] = next
    livesRef.current = map
    setLives(map)
  }

  const clearLive = (sid: number) => setLiveFor(sid, null)

  const patchLive = (sid: number, patch: Partial<LiveState>) => {
    const current = livesRef.current[sid]
    if (!current) return
    setLiveFor(sid, { ...current, ...patch })
  }

  // 侧栏「生成中」指示：任一会话仍在推流即转圈（done/停止/失败立即熄灭）
  const streamingIds = useMemo(
    () =>
      Object.entries(lives)
        .filter(([, l]) => !l.settled && !l.error)
        .map(([sid]) => Number(sid)),
    [lives],
  )

  const doSend = async (question: string) => {
    const text = question.trim()
    if (!text) {
      toast.error('请输入问题后再发送')
      return
    }
    // 只拦目标会话自身的重复发送；其他会话生成中不碍事（可并行提问）
    const target = activeIdRef.current
    if (streamingNow(target)) return
    if (selectableKbs.length === 0) {
      toast.error('暂无可用知识库：请先在知识库工作台完成文档检索索引')
      return
    }

    let sid = target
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
    const answerSid = sid as number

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
      completed: false,
    }
    // 按会话写入直播态并登记本流停止句柄：切走不 abort，后台继续生成；残留旧态直接被覆盖
    const controller = new AbortController()
    controllersRef.current = { ...controllersRef.current, [answerSid]: controller }
    setLiveFor(answerSid, state)
    setInput('')

    try {
      await stream(
        getSubmitQaAnswerUrl(),
        {
          question: text,
          session_id: answerSid,
          // 资源绑定改造：按逻辑知识库 ID 指定检索范围（后端逐库独立解析资源后并行召回）
          knowledge_base_ids: selectableKbs.map((kb) => kb.id),
          ...(defaultPreset ? { preset_id: defaultPreset.id } : {}),
          ...(modelKey != null ? { model_key: modelKey } : {}),
          // D4 双保险：模型不支持思考时永不下发 reasoning_effort（正常情况下档位已被重置为关）
          ...(effort !== 'off' && models.find((m) => m.key === modelKey)?.supportsReasoning
            ? { runtime_overrides: { reasoning_effort: effort } }
            : {}),
        },
        {
          onProgress: (d) => patchLive(answerSid, { stage: d.stage, percent: d.percent }),
          onDelta: (d) =>
            patchLive(answerSid, {
              text: (livesRef.current[answerSid]?.text ?? '') + (d.text ?? ''),
              reasoning: (livesRef.current[answerSid]?.reasoning ?? '') + (d.reasoning ?? ''),
            }),
          onUsage: (d) => patchLive(answerSid, { tokens: d.total_tokens ?? d.completion_tokens ?? 0 }),
          onDone: (d) => {
            // completed+settled 立即熄灭侧栏「生成中」；直播态等历史接管后由持久化 effect 撤下
            patchLive(answerSid, {
              citations: (d.citations as Citation[]) ?? [],
              completed: true,
              settled: true,
            })
            invalidateDetail(answerSid)
            invalidateSessions()
          },
          onError: (d) => {
            patchLive(answerSid, { error: d.message || '生成失败', errorCode: d.code })
            if (d.code === 'network_error' || d.code === 'stream_interrupted') {
              toast.error(d.message, {
                description: '连接已中断，不会自动重发；已生成内容可回查会话获取',
              })
            } else {
              toast.error(d.message)
            }
            // 恒回查：失败回答已落库时撤下直播态改由历史渲染（拿到 id 才能重新生成）
            invalidateDetail(answerSid)
          },
        },
        // 停止/删除会话经 controllersRef abort；切换会话不经此路（流保持后台继续）
        controller.signal,
      )
    } finally {
      const controllers = { ...controllersRef.current }
      delete controllers[answerSid]
      controllersRef.current = controllers
    }
  }

  const stopGen = () => {
    const sid = activeIdRef.current
    if (sid == null || !livesRef.current[sid]) return
    controllersRef.current[sid]?.abort()
    patchLive(sid, { settled: true })
    invalidateDetail(sid)
  }

  // ── 引用联动（角标 → 右栏高亮 → 点击分块查看） ──
  const [citeFocus, setCiteFocus] = useState<{ key: string; no: number } | null>(null)
  const [citationOpen, setCitationOpen] = useState(false)
  const [chunkView, setChunkView] = useState<{ citation: Citation; order: number } | null>(null)

  const elapsedMs = live ? Date.now() - live.startedAt : 0

  const displayMessages: DisplayMessage[] = useMemo(() => {
    const history: DisplayMessage[] = messages.map((m) => ({
      key: `h${m.id}`,
      id: m.id,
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
          completed: live.completed,
          error: live.error,
          errorCode: live.errorCode,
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

  // 仅拦截当前会话的重新生成（切换/新建会话不再拦截：直播态按会话存放，后台流继续推）
  const guardStreaming = () => {
    if (streamingNow(activeIdRef.current)) {
      return true
    }
    return false
  }

  const selectSession = (s: Session) => {
    setPaneOpen(false)
    navigate(`/workbench/chat/s/${s.id}`)
  }

  const newSession = () => {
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
          invalidateSessions()
        },
      },
    )
  }

  const exportSession = (s: Session) => {
    if (s.id === activeIdRef.current && messages.length > 0) {
      const filename = sanitizeFilename(s.title)
      downloadTextFile(filename, buildSessionMarkdown(s.title, messages))
      return
    }
    const target = sessions.find((x: { id: number; message_count?: number }) => x.id === s.id)
    if (!target || (target.message_count ?? 0) === 0) {
      return
    }
    navigate(`/workbench/chat/s/${s.id}`)
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    try {
      // 后台仍在生成也要掐断该会话的流（后端断连按 canceled 落库），并撤下其直播态
      controllersRef.current[deleting.id]?.abort()
      if (livesRef.current[deleting.id]) clearLive(deleting.id)
      await deleteSession.mutateAsync({ id: deleting.id })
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
            streamingIds={streamingIds}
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
            {/* 生效预设就绪提示：无 is_current+enabled 预设时问答回落系统默认编排配置。
                与后端 resolve_effective_preset 同口径；不阻断发送，仅引导配置。 */}
            {presetsQuery.isSuccess && !defaultPreset && (
              <div
                className="row"
                style={{
                  alignItems: 'center',
                  gap: 8,
                  padding: '8px 16px',
                  borderBottom: '1px solid var(--border)',
                  background: 'color-mix(in oklab, var(--warning, #d97706) 9%, var(--card))',
                  color: 'var(--foreground)',
                  fontSize: 12.5,
                }}
              >
                <TriangleAlert className="ic-sm ic" style={{ color: 'var(--warning, #d97706)', flexShrink: 0 }} />
                <span>
                  {presets.length === 0
                    ? '尚未创建问答预设：本次问答将使用系统默认编排配置'
                    : '当前没有启用的问答预设：本次问答将使用系统默认编排配置'}
                </span>
                <Link to="/system/qa-presets" style={{ marginLeft: 'auto', fontWeight: 550, whiteSpace: 'nowrap' }}>
                  前往问答预设
                </Link>
              </div>
            )}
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
              }}
              onRegenerate={(m) => {
                if (guardStreaming()) return
                const sid = activeIdRef.current
                if (sid == null) return
                if (m.id == null) {
                  // 未持久化（如发送前预检失败）：无可删除的原回答
                  return
                }
                const idx = displayMessages.indexOf(m)
                let question: string | null = null
                for (let i = idx - 1; i >= 0; i -= 1) {
                  if (displayMessages[i].role === 'user') {
                    question = displayMessages[i].content
                    break
                  }
                }
                if (!question) {
                  return
                }
                // 重新生成 = 删除原「回答+提问」对后重发提问（重答落在会话末尾；
                // 最后一条场景即原位替换，替代旧行为的重复追加提问）
                deleteMessage.mutate(
                  { id: sid, messageId: m.id },
                  {
                    onSuccess: () => {
                      invalidateDetail(sid)
                      invalidateSessions()
                      void doSend(question as string)
                    },
                    onError: () => {
                      /* 全局 onError toast 兜底 */
                    },
                  },
                )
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
