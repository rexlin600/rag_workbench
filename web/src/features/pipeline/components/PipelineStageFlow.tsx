import { Cpu, Database, Folder, Layers, Network, Wrench } from 'lucide-react'
import type { ComponentType } from 'react'
import { cn } from '@/lib/utils'
import { STAGE_LABEL, type PipelineStage } from '@/features/pipeline/constants'

export type StageFlowState = 'ok' | 'run' | 'err' | 'wait'

export interface StageFlowItem {
  stage: PipelineStage
  st: StageFlowState
  /** 耗时（如 3m42s），未开始为 —。 */
  duration?: string
}

const STAGE_ICONS: Record<PipelineStage, ComponentType<{ className?: string }>> = {
  load: Wrench,
  chunk: Layers,
  embed: Cpu,
  store: Database,
  graph_extract: Network,
  graph_index: Network,
  // Folder 预留给 load 的第二分步（解析清洗 / 加载入库），当前合并展示
  _: Folder,
} as Record<PipelineStage | '_', ComponentType<{ className?: string }>>

/** 水平六阶段链路（原型 pipeline-runs .stages 直译）：
 * 状态点 + 阶段名 + 耗时，点击胶囊切换下方日志流。 */
export function PipelineStageFlow({
  stages,
  activeStage,
  onSelect,
}: {
  stages: StageFlowItem[]
  activeStage: PipelineStage
  onSelect: (stage: PipelineStage) => void
}) {
  return (
    <div className="stages">
      {stages.map((item, i) => {
        const Icon = STAGE_ICONS[item.stage] ?? Wrench
        const active = item.stage === activeStage
        return (
          <span key={item.stage} style={{ display: 'contents' }}>
            <button
              type="button"
              className={cn('stg', `st-${item.st}`, active && 'active')}
              aria-pressed={active}
              title="查看该阶段日志"
              onClick={() => onSelect(item.stage)}
            >
              <span className="s-dot" />
              <span className="s-nm">
                <Icon className="ic-sm ic" />
                {STAGE_LABEL[item.stage]}
              </span>
              <span className="s-t">{item.duration ?? '—'}</span>
            </button>
            {i < stages.length - 1 && <span className="stg-link" aria-hidden="true" />}
          </span>
        )
      })}
    </div>
  )
}
