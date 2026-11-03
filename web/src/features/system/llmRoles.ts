/**
 * 任务模型（ai_llm_tasks）类型目录与绑定视图。
 *
 * 任务类型收敛为内建三类（prompt_optimize / eval / graph_extract），同类型仅一条
 * 配置；历史自定义类型行仍可展示 / 编辑，但新建入口不再提供自定义 key。
 * 内建类型在此维护展示元数据与**默认描述**——新建任务选择类型时自动带入
 * 名称与描述（可编辑），并预填默认 LLM 参数（defaultTaskParams）。
 */
import { Braces, Gauge, Wand2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { LlmTaskView } from '@/api/generated/model'

/** 内建任务类型元数据（默认名称 / 描述 / 职责 / 建议参数）。 */
export interface TaskTypeMeta {
  taskType: string
  label: string
  icon: LucideIcon
  /** 默认描述：新建任务自动带入 */
  description: string
  /** 抽屉内只读职责说明 */
  duty: string
  /** 内建类型后端强校验的提示词模板类型（自定义任务无此约束） */
  promptType?: number
  promptTypeName?: string
  suggestTemp: number
}

export const TASK_TYPE_CATALOG: TaskTypeMeta[] = [
  {
    taskType: 'prompt_optimize',
    label: '提示词优化',
    icon: Wand2,
    description: '模板库提示词的智能改写，按目标类型优化 system / user 提示词并校验变量占位符。',
    duty: '提示词优化：在提示词模板库中按需触发，改写提示词并校验变量占位符一致性。未配置任务时优化入口不可用。',
    promptType: 14,
    promptTypeName: '提示词优化',
    suggestTemp: 0.4,
  },
  {
    taskType: 'eval',
    label: '评测 LLM',
    icon: Gauge,
    description: '评测任务的 RAGAS Judge，按评分准则对答案与引用逐项打分并快照进评测运行（跨 run 对比钉死同一 judge）。',
    duty: '评测 LLM：评测任务的 RAGAS Judge，按评分准则打分并快照进评测运行。未配置任务时无法发起评测。',
    promptType: 20,
    promptTypeName: 'RAGAS 评测',
    suggestTemp: 0,
  },
  {
    taskType: 'graph_extract',
    label: '抽取 LLM',
    icon: Braces,
    description: '图谱构建窗口抽取实体与关系（schema 白名单 + 严格 JSON 契约）。',
    duty: '抽取 LLM：图谱构建的实体 / 关系抽取，未配置时回退意图识别模型。',
    promptType: 19,
    promptTypeName: '图谱抽取',
    suggestTemp: 0.1,
  },
]

export const taskTypeMeta = (taskType: string): TaskTypeMeta | undefined =>
  TASK_TYPE_CATALOG.find((m) => m.taskType === taskType)

/** 类型展示名：内建返回目录 label，自定义返回 key 原样。 */
export const taskTypeLabel = (taskType: string): string =>
  taskTypeMeta(taskType)?.label ?? taskType

/** 内建类型的默认描述；自定义任务返回空串（由用户填写）。 */
export const defaultTaskDescription = (taskType: string): string =>
  taskTypeMeta(taskType)?.description ?? ''

/** 新建任务抽屉的默认 LLM 参数（温度随类型建议值，其余为通用兜底；后端不强制）。 */
export interface TaskParamDefaults {
  temperature: number
  max_tokens: number
  timeout: number
  max_retries: number
}

export const DEFAULT_TASK_PARAM_FALLBACK: TaskParamDefaults = {
  temperature: 0.3,
  max_tokens: 4096,
  timeout: 60,
  max_retries: 2,
}

/** 按任务类型给出抽屉预填默认值（未识别类型回落通用兜底）。 */
export const defaultTaskParams = (taskType: string): TaskParamDefaults => ({
  ...DEFAULT_TASK_PARAM_FALLBACK,
  temperature: taskTypeMeta(taskType)?.suggestTemp ?? DEFAULT_TASK_PARAM_FALLBACK.temperature,
})

/** 任务行 → 绑定视图（卡片摘要与抽屉回填共用）。 */
export interface TaskBinding {
  enabled: boolean
  llmConfigId: number | null
  promptTemplateId: number | null
  params: Record<string, unknown>
}

/** 抽屉提交载荷（创建 / 全量更新共用；task_type 仅创建时携带）。 */
export interface TaskPayload {
  taskType: string
  name: string
  description?: string
  llmConfigId: number
  promptTemplateId: number
  params: Record<string, unknown>
  enabled: boolean
}

type Dict = Record<string, unknown>

export function bindingFromTask(task: LlmTaskView): TaskBinding {
  const params =
    task.llm_parameters && typeof task.llm_parameters === 'object' && !Array.isArray(task.llm_parameters)
      ? (task.llm_parameters as Dict)
      : {}
  return {
    enabled: task.enabled !== false,
    llmConfigId: typeof task.llm_config_id === 'number' ? task.llm_config_id : null,
    promptTemplateId:
      typeof task.prompt_template_id === 'number' ? task.prompt_template_id : null,
    params,
  }
}
