import { Download, Terminal } from 'lucide-react'
import type { LogLine } from '@/features/pipeline/constants'
import { STAGE_LABEL, type PipelineStage } from '@/features/pipeline/constants'
import type { StageFlowState } from '@/features/pipeline/components/PipelineStageFlow'

const STATE_BADGE: Record<StageFlowState, { label: string; cls: string }> = {
  ok: { label: '成功', cls: 'ok' },
  run: { label: '运行中', cls: 'warn' },
  err: { label: '失败', cls: 'err' },
  wait: { label: '未开始', cls: 'neutral' },
}

/** 阶段日志流（原型 pipeline-runs .logbox 直译）：
 * mono 行 + ts/[tag] 结构，WARN/ERROR 着色；导出为 .log 文本下载。
 *
 * 传输方式说明（契约口径）：pipeline 域生成客户端没有日志 SSE 端点
 * （src/api/sse.ts 的 useSSE 是问答 POST 流专用，五事件 progress/delta/usage/done/error），
 * 因此日志按「轮询 useGetPipelineRecordContent」拉取——调用方以 refetchInterval
 * 控制刷新节奏（自动刷新开关 / useJobPolling）。 */
export function PipelineLogStream({
  stage,
  state,
  lines,
  loading,
  onExport,
}: {
  stage: PipelineStage
  state: StageFlowState
  lines: LogLine[]
  loading?: boolean
  onExport: () => void
}) {
  const badge = STATE_BADGE[state]
  return (
    <div className="logbox">
      <div className="log-h">
        <Terminal className="ic-sm ic" />
        <b className="mono" style={{ color: 'var(--foreground)' }}>
          {STAGE_LABEL[stage]}
        </b>
        <span className={`badge ${badge.cls}`}>{badge.label}</span>
        <span style={{ flex: 1 }} />
        <span className="num">{loading ? '加载中…' : `${lines.length} 行`}</span>
        <button className="btn ghost sm" onClick={onExport}>
          <Download className="ic-sm ic" />
          导出
        </button>
      </div>
      <div className="log-b">
        {lines.length === 0 && !loading && <div className="ll muted">暂无日志</div>}
        {lines.map((line, i) => (
          <div key={i} className={`ll${line.level !== 'info' ? ` ${line.level}` : ''}`}>
            <span className="ts">{line.ts}</span> <span className="tg">[{line.tag}]</span> {line.msg}
          </div>
        ))}
      </div>
    </div>
  )
}

/** 拼接日志文本（导出用）。 */
export function logLinesToText(lines: LogLine[]): string {
  return lines
    .map((l) => `${l.level !== 'info' ? `[${l.level.toUpperCase()}] ` : ''}${l.ts} [${l.tag}] ${l.msg}`)
    .join('\n')
}
