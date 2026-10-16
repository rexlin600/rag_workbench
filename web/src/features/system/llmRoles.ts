/**
 * 任务模型（ai_llm_tasks）角色元数据与绑定视图。
 *
 * 契约说明：阶段 6a 起提示词优化 / 评测 LLM / 图谱抽取三个任务场景为独立实体
 * （/llm-tasks，每 task_type 仅一条记录），不再挂 /qa/config 的 fast_llm_config
 * 分区；在线问答的意图识别与检索规划由 Agent 预设独立维护。
 * 本文件只保留三类任务的展示元数据（图标 / 提示词模板类型 / 建议参数）与
 * 任务行 → 绑定视图的换算；读改写 /qa/config 的适配层已随分区一并退役。
 */
import type { LlmTaskView } from '@/api/generated/model'
import { Braces, Gauge, Wand2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type TaskType = 'prompt_optimize' | 'eval' | 'graph_extract'
export type RoleKey = 'rewrite' | 'judge' | 'extract'

export interface RoleDef {
  key: RoleKey
  /** ai_llm_tasks.task_type（每类型仅一条记录） */
  taskType: TaskType
  name: string
  badge: string
  icon: LucideIcon
  desc: string
  /** 抽屉内只读职责说明 */
  duty: string
  /** 后端校验的提示词模板类型（提示词优化14/RAGAS评测20/图谱抽取19） */
  promptType: number
  promptTypeName: string
  suggestTemp: number
}

export const ROLES: RoleDef[] = [
  {
    key: 'rewrite',
    taskType: 'prompt_optimize',
    name: '提示词优化',
    badge: '按需后置',
    icon: Wand2,
    desc: '模板库提示词的智能改写，按目标类型优化 system / user 提示词并校验变量占位符',
    duty: '提示词优化：在提示词模板库中按需触发，改写提示词并校验变量占位符一致性。未配置任务时优化入口不可用。',
    promptType: 14,
    promptTypeName: '提示词优化',
    suggestTemp: 0.4,
  },
  {
    key: 'judge',
    taskType: 'eval',
    name: '评测 LLM',
    badge: '按需后置',
    icon: Gauge,
    desc: '回答质量 judge，按评分准则对答案与引用逐项打分，输出结构化评分',
    duty: '评测 LLM：评测任务的 RAGAS Judge，按评分准则打分并快照进评测运行（跨 run 对比钉死同一 judge）。未配置任务时无法发起评测。',
    promptType: 20,
    promptTypeName: 'RAGAS 评测',
    suggestTemp: 0,
  },
  {
    key: 'extract',
    taskType: 'graph_extract',
    name: '抽取 LLM',
    badge: '按需后置',
    icon: Braces,
    desc: '结构化字段抽取，从答案与引用中抽取实体 / 字段，供下游表格沉淀',
    duty: '抽取 LLM：图谱构建的实体 / 关系抽取，未配置时回退意图识别模型。',
    promptType: 19,
    promptTypeName: '图谱抽取',
    suggestTemp: 0.1,
  },
]

/** 角色绑定状态（从 ai_llm_tasks 任务行读出）。 */
export interface RoleBinding {
  enabled: boolean
  llmConfigId: number | null
  promptTemplateId: number | null
  /** LLM 参数覆盖（temperature / max_tokens / timeout / max_retries 等） */
  params: Record<string, unknown>
}

export interface RoleBindingInput {
  llmConfigId: number | null
  promptTemplateId: number | null
  params: Record<string, unknown>
}

type Dict = Record<string, unknown>

function asDict(v: unknown): Dict {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Dict) : {}
}

/** 任务行 → 角色绑定视图（卡片摘要与抽屉回填共用）。 */
export function bindingFromTask(task: LlmTaskView): RoleBinding {
  return {
    enabled: task.enabled !== false,
    llmConfigId: typeof task.llm_config_id === 'number' ? task.llm_config_id : null,
    promptTemplateId:
      typeof task.prompt_template_id === 'number' ? task.prompt_template_id : null,
    params: asDict(task.llm_parameters),
  }
}

export const EMPTY_BINDING: RoleBinding = { enabled: false, llmConfigId: null, promptTemplateId: null, params: {} }
