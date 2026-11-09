import { useEffect, useRef } from 'react'
import { ChevronRight, Coins, Copy, LoaderCircle, Quote, RefreshCw, Sparkles, Square, Timer } from 'lucide-react'
import type { Citation } from '@/api/generated/model'
import { renderAnswerHtml } from '../lib/markdown'
import { formatClock } from '../lib/sessionGroup'

export interface LiveInfo {
  modelLabel: string
  effortLabel: string
  stage: string
  percent?: number
  elapsedMs: number
  streaming: boolean
  /** done 正常完成（区别于用户停止：已完成不显示「已停止」） */
  completed?: boolean
  error?: string
  /** 错误分类（error 事件 code）：区分网络中断与配置/生成失败，提示文案不同 */
  errorCode?: string
}

export interface DisplayMessage {
  key: string
  /** 持久化消息 ID（历史消息才有；重新生成按它成对软删） */
  id?: number
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  reasoning?: string | null
  totalTokens?: number
  latencyMs?: number
  status?: 'completed' | 'failed' | 'canceled'
  createdAt: string
  /** 直播态（SSE 进行中 / 停止后保留部分内容） */
  live?: LiveInfo
}

/** 耗时统一以秒为单位显示（如 17.1s；长耗时也保持秒，便于横向比较）。 */
function formatElapsed(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`
}

/** Token 以 K 为单位显示（如 17.1K；不足 1000 原样显示，≥100K 取整）。 */
function formatTokens(n: number): string {
  if (n < 1000) return String(n)
  const k = n / 1000
  return `${k >= 100 ? Math.round(k) : k.toFixed(1)}K`
}

export const EMPTY_SUGGESTIONS = [
  '对比两个模型的索引成本',
  '这份财报的营收同比是多少？',
  '哪些实体与「社区摘要」相关？',
]

export interface ChatStreamProps {
  messages: DisplayMessage[]
  hasSession: boolean
  onPickSuggestion: (text: string) => void
  onCite: (messageKey: string, no: number) => void
  onCopy: (text: string) => void
  onRegenerate: (message: DisplayMessage) => void
  onStop: () => void
}

/** 中栏消息流：用户气泡靠右自适应宽度（mono 描边气泡，无头像/装饰符）、AI markdown + [doc:N] 引用角标 + 思考过程 + 流式光标。 */
export function ChatStream(props: ChatStreamProps) {
  const { messages } = props
  const scrollRef = useRef<HTMLDivElement>(null)
  const last = messages[messages.length - 1]
  const scrollSignal = `${messages.length}:${last?.content.length ?? 0}:${last?.live?.elapsedMs ?? 0}`

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    // jsdom 无 scrollTo：回退直接赋值 scrollTop
    if (typeof el.scrollTo === 'function') el.scrollTo({ top: el.scrollHeight })
    else el.scrollTop = el.scrollHeight
  }, [scrollSignal])

  return (
    <div
      ref={scrollRef}
      className="msgs"
      style={{ flex: 1, minHeight: 0, overflowY: 'auto', padding: '34px 26px 190px' }}
      onClick={(e) => {
        const target = e.target instanceof Element ? e.target : null
        const ref = target?.closest('[data-cite]')
        if (!ref) return
        const msg = ref.closest('[data-msg-key]')
        if (!msg) return
        props.onCite(msg.getAttribute('data-msg-key') as string, Number(ref.getAttribute('data-cite')))
      }}
    >
      {messages.length === 0 ? (
        <EmptyState hasSession={props.hasSession} onPick={props.onPickSuggestion} />
      ) : null}
      {messages.map((m, i) => (
        <MessageItem
          key={m.key}
          message={m}
          prev={messages[i - 1]}
          onCopy={props.onCopy}
          onRegenerate={props.onRegenerate}
          onStop={props.onStop}
        />
      ))}
    </div>
  )
}

function EmptyState({ hasSession, onPick }: { hasSession: boolean; onPick: (text: string) => void }) {
  return (
    <div className="empty" style={{ maxWidth: 680, marginInline: 'auto', paddingTop: '12vh' }}>
      <div className="e-ic">
        <Sparkles className="ic-lg" />
      </div>
      <div className="e-t">有什么可以帮你？</div>
      <p>GraphRAG 会检索你的知识库并给出带引用来源的回答。</p>
      {/* 选中已有会话但历史为空：明示「暂无消息」，避免被误读为点击会话加载失败 */}
      {hasSession && (
        <p className="muted" style={{ fontSize: 12, marginTop: -6 }}>
          该会话暂无消息记录（历史生成可能未保存成功），可直接继续提问。
        </p>
      )}
      <div className="row wrap" style={{ justifyContent: 'center' }}>
        {EMPTY_SUGGESTIONS.map((s) => (
          <button type="button" key={s} className="chip" onClick={() => onPick(s)}>
            {s}
          </button>
        ))}
      </div>
    </div>
  )
}

function MessageItem({
  message,
  prev,
  onCopy,
  onRegenerate,
  onStop,
}: {
  message: DisplayMessage
  prev?: DisplayMessage
  onCopy: (text: string) => void
  onRegenerate: (m: DisplayMessage) => void
  onStop: () => void
}) {
  const isUser = message.role === 'user'
  const live = message.live
  const elapsedSec = formatElapsed(live?.elapsedMs ?? message.latencyMs ?? 0)

  return (
    <div
      className={`msg group ${isUser ? 'user' : 'ai'}`}
      data-msg-key={message.key}
      data-status={message.status ?? (live?.error ? 'failed' : live?.streaming === false ? 'canceled' : undefined)}
      style={{
        display: 'flex',
        // 抵消 tokens.css .msg.user 的 row-reverse（本组件不用头像行布局）
        flexDirection: 'row',
        justifyContent: isUser ? 'flex-end' : 'flex-start',
        width: '100%',
        maxWidth: 760,
        marginInline: 'auto',
        marginTop: prev ? 30 : 0,
      }}
    >
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: isUser ? 'flex-end' : 'stretch',
          minWidth: 0,
          width: '100%',
          maxWidth: isUser ? '82%' : '100%',
        }}
      >
        {isUser ? (
          <div className="row" style={{ justifyContent: 'flex-end', minHeight: 16, marginBottom: 4 }}>
            <span className="num muted" style={{ fontSize: 10.5 }}>
              {formatClock(message.createdAt)}
            </span>
          </div>
        ) : (
          <AssistantMeta message={message} live={live} elapsedSec={elapsedSec} onStop={onStop} />
        )}

        {isUser ? (
          <div
            className="mono break-anywhere"
            style={{
              padding: '10px 14px',
              border: '1px solid color-mix(in oklab, var(--primary) 22%, var(--border))',
              borderRadius: '12px 12px 4px 12px',
              background: 'color-mix(in oklab, var(--primary) 7%, var(--card))',
              boxShadow: 'var(--shadow-card)',
              fontSize: 13,
              fontWeight: 520,
              whiteSpace: 'pre-wrap',
              lineHeight: 1.7,
            }}
          >
            {message.content}
          </div>
        ) : (
          <>
            {(live || message.reasoning) && (
              <details
                className="think"
                open={Boolean(live?.streaming)}
                style={{
                  marginTop: 10,
                  padding: '8px 10px',
                  borderLeft: '2px solid var(--border-strong, var(--border))',
                  background: 'color-mix(in oklab, var(--muted) 55%, transparent)',
                  color: 'var(--muted-fg)',
                  fontSize: 11,
                  lineHeight: 1.65,
                }}
              >
                <summary style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer', listStyle: 'none' }}>
                  <ChevronRight className="ic-sm ic" style={{ color: 'var(--muted-fg)' }} />
                  <Timer className="ic-sm ic" style={{ color: 'var(--muted-fg)' }} />
                  {live
                    ? live.error
                      ? '生成失败'
                      : `${live.stage}${live.percent != null ? ` · ${live.percent}%` : ''}`
                    : '思考过程'}
                </summary>
                <div className="detail" style={{ marginTop: 5, paddingLeft: 4, whiteSpace: 'pre-wrap' }}>
                  {message.reasoning || (live ? '正在检索与组装上下文…' : '')}
                </div>
              </details>
            )}
            <div
              className="md-body"
              style={{ fontSize: 14, lineHeight: 1.78, marginTop: 7 }}
              dangerouslySetInnerHTML={{
                __html:
                  renderAnswerHtml(message.content || (live?.streaming ? '' : '（暂无内容）')) +
                  (live?.streaming ? '<span class="stream-caret"></span>' : ''),
              }}
            />
            {live?.error && (
              <p className="err-c" style={{ fontSize: 12, marginTop: 8 }}>
                {live.error}
                {live.errorCode === 'network_error' || live.errorCode === 'stream_interrupted'
                  ? '（连接已中断，不会自动重发；可回查会话或重新生成）'
                  : '（不会自动重发；若持续失败请检查问答预设与模型配置，或重新生成）'}
              </p>
            )}
            {/* 操作栏（复制/重新生成）：置于回答正文下方，对齐主流问答页布局；流式/中断态不展示 */}
            {!live && (
              <div className="acts row" style={{ gap: 4, marginTop: 8 }}>
                <button
                  type="button"
                  className="btn ghost icon sm"
                  title="复制回答"
                  aria-label="复制回答"
                  onClick={() => onCopy(message.content)}
                >
                  <Copy className="ic-sm ic" />
                </button>
                <button
                  type="button"
                  className="btn ghost icon sm"
                  title="重新生成"
                  aria-label="重新生成"
                  onClick={() => onRegenerate(message)}
                >
                  <RefreshCw className="ic-sm ic" />
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}

function AssistantMeta({
  message,
  live,
  elapsedSec,
  onStop,
}: {
  message: DisplayMessage
  live?: LiveInfo
  elapsedSec: string
  onStop: () => void
}) {
  return (
    <div
      className="row wrap"
      style={{ minHeight: 22, marginBottom: 7, color: 'var(--muted-fg)', fontSize: 10.5, gap: 5 }}
    >
      {live ? (
        <>
          <b style={{ color: 'var(--foreground)', fontWeight: 650 }}>{live.modelLabel}</b>
          <span>·</span>
          <span className="num">{live.effortLabel}</span>
          {live.streaming ? (
            <span className="badge info" style={{ fontSize: 10.5, padding: '1px 8px' }}>
              <LoaderCircle className="ic ic-spin" size={11} />
              生成中&nbsp;<span className="num">{elapsedSec}</span>
            </span>
          ) : live.completed ? (
            <span className="badge neutral" style={{ fontSize: 10.5, padding: '1px 8px' }}>
              <Timer size={11} />
              已完成 · <span className="num">{elapsedSec}</span>
            </span>
          ) : (
            <span
              className={`badge ${live?.error ? 'err' : 'neutral'}`}
              style={{ fontSize: 10.5, padding: '1px 8px' }}
            >
              <Timer size={11} />
              {live?.error ? '已中断' : '已停止'} · <span className="num">{elapsedSec}</span>
            </span>
          )}
          <span className="acts row" style={{ gap: 4, marginLeft: 'auto', opacity: 1 }}>
            {live.streaming && (
              <button type="button" className="btn ghost sm" title="停止生成" onClick={onStop}>
                <Square className="ic-sm ic" />
                停止
              </button>
            )}
          </span>
        </>
      ) : (
        <>
          <b style={{ color: 'var(--foreground)', fontWeight: 650 }}>AI 助手</b>
          <span>·</span>
          {message.status === 'canceled' ? (
            <span className="num">已停止</span>
          ) : message.status === 'failed' ? (
            <span className="num err-c">生成失败</span>
          ) : null}
          {message.latencyMs != null && (
            <span className="badge info num" style={{ fontSize: 10.5, padding: '1px 8px' }} title="回答耗时（秒）">
              <Timer size={11} />
              {formatElapsed(message.latencyMs)}
            </span>
          )}
          {message.totalTokens != null && (
            <span className="badge warn num" style={{ fontSize: 10.5, padding: '1px 8px' }} title={`Token 用量：${message.totalTokens}`}>
              <Coins size={11} />
              {formatTokens(message.totalTokens)}
            </span>
          )}
          {message.citations.length > 0 && (
            <span className="badge ok num" style={{ fontSize: 10.5, padding: '1px 8px' }} title="引用来源数">
              <Quote size={11} />
              {message.citations.length} 引用
            </span>
          )}
        </>
      )}
    </div>
  )
}
