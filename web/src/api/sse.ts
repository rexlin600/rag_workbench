import { useCallback, useRef } from 'react'

/** SSE 五事件（J1 冻结口径：progress* → delta* → usage? → done | error）。 */
export interface SseHandlers {
  onProgress?: (data: { stage: string; percent?: number }) => void
  onDelta?: (data: { text?: string; reasoning?: string }) => void
  onUsage?: (data: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number; cost?: number | null }) => void
  onDone?: (data: { answer_id: number; session_id: number; citations?: unknown[] }) => void
  onError?: (data: { code?: string; message: string; trace_id?: string | null; session_id?: number | null }) => void
}

export interface UseSseOptions extends SseHandlers {
  /** 会话详情回查（断线/页面隐藏后不自动重发非幂等 POST，先回查）。 */
  getSession?: (sessionId: number) => Promise<unknown>
}

/**
 * 问答流式请求（方案 A §5）：
 * - fetch + eventsource-parser 手工解析（POST + Accept: text/event-stream）
 * - AbortController 停止；页面隐藏不自动断开（由调用方决定）
 * - 事件名严格 progress/delta/usage/done/error；忽略注释帧（心跳）
 */
export function useSSE() {
  const abortRef = useRef<AbortController | null>(null)

  const stop = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
  }, [])

  const stream = useCallback(
    async (
      url: string,
      body: Record<string, unknown>,
      handlers: SseHandlers,
      signal?: AbortSignal,
    ): Promise<void> => {
      const controller = new AbortController()
      abortRef.current = controller
      if (signal) {
        signal.addEventListener('abort', () => controller.abort(), { once: true })
      }

      let response: Response
      try {
        response = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify(body),
          signal: controller.signal,
        })
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        handlers.onError?.({ code: 'network_error', message: '网络连接失败' })
        return
      }

      if (!response.ok || !response.body) {
        // 非流式错误（统一错误体）
        let payload: { code?: string; message?: string; trace_id?: string } = {}
        try {
          payload = await response.json()
        } catch {
          /* 忽略解析失败 */
        }
        handlers.onError?.({
          code: payload.code ?? `http_${response.status}`,
          message: payload.message ?? `请求失败（${response.status}）`,
          trace_id: payload.trace_id ?? null,
        })
        return
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      const emit = (eventName: string, dataText: string) => {
        if (!eventName) return
        let data: Record<string, unknown> = {}
        try {
          data = JSON.parse(dataText) as Record<string, unknown>
        } catch {
          return
        }
        switch (eventName) {
          case 'progress':
            handlers.onProgress?.(data as { stage: string; percent?: number })
            break
          case 'delta':
            handlers.onDelta?.(data as { text?: string; reasoning?: string })
            break
          case 'usage':
            handlers.onUsage?.(data as { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number })
            break
          case 'done':
            handlers.onDone?.(data as { answer_id: number; session_id: number; citations?: unknown[] })
            break
          case 'error':
            handlers.onError?.(data as { code?: string; message: string; trace_id?: string | null; session_id?: number | null })
            break
          default:
            break
        }
      }

      // 手工分帧（与 eventsource-parser 兼容；比引完整 parser 更直观地处理命名事件）
      const dispatchFrame = (frame: string) => {
        let eventName = ''
        const dataLines: string[] = []
        for (const line of frame.split('\n')) {
          if (line.startsWith(':')) continue // 注释帧（心跳）
          if (line.startsWith('event:')) eventName = line.slice(6).trim()
          else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
        }
        if (dataLines.length) emit(eventName, dataLines.join('\n'))
      }

      try {
        for (;;) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          let sep: number
          // 事件以空行分隔
          while ((sep = buffer.indexOf('\n\n')) !== -1) {
            const frame = buffer.slice(0, sep)
            buffer = buffer.slice(sep + 2)
            dispatchFrame(frame)
          }
        }
        if (buffer.trim()) dispatchFrame(buffer)
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          handlers.onError?.({ code: 'stream_interrupted', message: '流式连接中断' })
        }
      } finally {
        abortRef.current = null
      }
    },
    [],
  )

  return { stream, stop }
}
