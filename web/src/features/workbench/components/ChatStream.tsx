import { useEffect, useRef } from 'react'
import { ChevronRight, Copy, LoaderCircle, RefreshCw, Sparkles, Square, Timer } from 'lucide-react'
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
  error?: string
}

export interface DisplayMessage {
  key: string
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

/** 中栏消息流：用户气泡靠右（mono 描边气泡）、AI markdown + [doc:N] 引用角标 + 思考过程 + 流式光标。 */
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
      {messages.length === 0 ? <EmptyState onPick={props.onPickSuggestion} /> : null}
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

function EmptyState({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className="empty" style={{ maxWidth: 680, marginInline: 'auto', paddingTop: '12vh' }}>
      <div className="e-ic">
        <Sparkles className="ic-lg" />
      </div>
      <div className="e-t">从一个问题开始</div>
      <p>GraphRAG 将自动检索知识库并给出带引用来源的回答；输入 @ 可精确引用某个文档。</p>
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
  const elapsedSec = ((live?.elapsedMs ?? message.latencyMs ?? 0) / 1000).toFixed(1)

  return (
    <div
      className={`msg group ${isUser ? 'user' : 'ai'}`}
      data-msg-key={message.key}
      data-status={message.status ?? (live?.error ? 'failed' : live?.streaming === false ? 'canceled' : undefined)}
      style={{
        display: 'grid',
        gridTemplateColumns: '20px minmax(0, 820px)',
        justifyContent: 'center',
        gap: 10,
        marginTop: prev ? 30 : 0,
      }}
    >
      <span
        aria-hidden="true"
        style={{
          gridColumn: 1,
          alignSelf: 'start',
          paddingTop: isUser ? 1 : 5,
          color: 'var(--primary)',
          font: isUser ? '700 14px/1.7 var(--font-mono)' : '400 10px/1.7 var(--font-mono)',
        }}
      >
        {isUser ? '>' : '◆'}
      </span>
      <div style={{ gridColumn: 2, minWidth: 0, width: '100%', maxWidth: 820 }}>
        {isUser ? (
          <div className="row" style={{ justifyContent: 'flex-end', minHeight: 16, marginBottom: 4 }}>
            <span className="num muted" style={{ fontSize: 10.5 }}>
              {formatClock(message.createdAt)}
            </span>
          </div>
        ) : (
          <AssistantMeta
            message={message}
            live={live}
            elapsedSec={elapsedSec}
            onCopy={onCopy}
            onRegenerate={onRegenerate}
            onStop={onStop}
          />
        )}

        {isUser ? (
          <div
            className="mono break-anywhere"
            style={{
              padding: '12px 14px',
                  border: '1px solid color-mix(in oklab, var(--primary) 22%, var(--border))',
              borderRadius: 8,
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
                {live.error}（连接已中断，不会自动重发；可回查会话或重新生成）
              </p>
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
  onCopy,
  onRegenerate,
  onStop,
}: {
  message: DisplayMessage
  live?: LiveInfo
  elapsedSec: string
  onCopy: (t: string) => void
  onRegenerate: (m: DisplayMessage) => void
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
          <span>·</span>
          {live.streaming ? (
            <span className="row" style={{ gap: 5 }}>
              <LoaderCircle className="ic-sm ic ic-spin" style={{ color: 'var(--ok)' }} />
              生成中 <span className="num">{elapsedSec}s</span>
            </span>
          ) : (
            <span className="num">{live?.error ? '已中断' : '已停止'} · {elapsedSec}s</span>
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
            <>
              <span>·</span>
              <span className="num">{(message.latencyMs / 1000).toFixed(1)}s</span>
            </>
          )}
          {message.totalTokens != null && (
            <>
              <span>·</span>
              <span className="num">{message.totalTokens} tokens</span>
            </>
          )}
          {message.citations.length > 0 && (
            <>
              <span>·</span>
              <span className="num">{message.citations.length} 引用</span>
            </>
          )}
          <span className="acts row" style={{ gap: 4, marginLeft: 'auto' }}>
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
          </span>
        </>
      )}
    </div>
  )
}
