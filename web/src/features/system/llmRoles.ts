/**
 * 问答编排 · 系统级 LLM 角色模型。
 *
 * 契约说明：openapi-draft 未提供 /qa/roles 资源（P1-02 未落契约），
 * 角色配置按 /qa/config（QaConfig）的分区实现：
 *   - intent / eval / graph_extract / prompt_optimize 挂在 fast_llm_config 各角色节
 *   - 检索规划（rewrite_scene）为 QaConfig 顶层场景节（后端校验「规划检索：必须启用并选择规划模型」）
 * 节点结构（后端 qa_config_sections_dto）：{ llm_config_id, llm_parameters, prompt_template_id }。
 */
import type { QaConfig, UpdateQAConfigRequest } from '@/api/generated/model'
import { Braces, Gauge, GitFork, Target, Wand2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type RoleKey = 'intent' | 'plan' | 'rewrite' | 'judge' | 'extract'
export type FastRoleKey = 'intent' | 'eval' | 'graph_extract' | 'prompt_optimize'

export interface RoleDef {
  key: RoleKey
  /** fast_llm_config 角色节键（scene 角色为 undefined） */
  fastKey?: FastRoleKey
  /** 检索规划场景（QaConfig.rewrite_scene） */
  scene?: boolean
  name: string
  badge: string
  icon: LucideIcon
  desc: string
  /** 抽屉内只读职责说明 */
  duty: string
  /** 后端校验的提示词模板类型（意图12/查询改写2/提示词优化14/RAGAS评测20/图谱抽取19） */
  promptType: number
  promptTypeName: string
  /** 必选角色：开关锁定启用（后端强制） */
  required: boolean
  suggestTemp: number
}

export const ROLES: RoleDef[] = [
  {
    key: 'intent',
    fastKey: 'intent',
    name: '意图识别',
    badge: '链路前置',
    icon: Target,
    desc: '判断问题类型与目标知识域，输出 intent 与领域标签，驱动后续检索路由',
    duty: '意图识别：判断问题类型与目标知识域，为后续链路输出 intent / domains / 改写标记。',
    promptType: 12,
    promptTypeName: '意图路由',
    required: true,
    suggestTemp: 0.1,
  },
  {
    key: 'plan',
    scene: true,
    name: '检索规划',
    badge: '链路前置',
    icon: GitFork,
    desc: '选择检索模式与库，按意图规划混合 / 图谱 / 表格的检索路径与参数',
    duty: '检索规划：按意图规划检索路径，改写并生成检索查询（retrieval_query）供召回使用。',
    promptType: 2,
    promptTypeName: '查询改写',
    required: true,
    suggestTemp: 0.2,
  },
  {
    key: 'rewrite',
    fastKey: 'prompt_optimize',
    name: '提示词优化',
    badge: '按需后置',
    icon: Wand2,
    desc: '模板库提示词的智能改写，按目标类型优化 system / user 提示词并校验变量占位符',
    duty: '提示词优化：在提示词模板库中按需触发，改写提示词并校验变量占位符一致性。',
    promptType: 14,
    promptTypeName: '提示词优化',
    required: false,
    suggestTemp: 0.4,
  },
  {
    key: 'judge',
    fastKey: 'eval',
    name: '评测 LLM',
    badge: '按需后置',
    icon: Gauge,
    desc: '回答质量 judge，按评分准则对答案与引用逐项打分，输出结构化评分',
    duty: '评测 LLM：评测任务的 RAGAS Judge，按评分准则打分并快照进评测运行（跨 run 对比钉死同一 judge）。',
    promptType: 20,
    promptTypeName: 'RAGAS 评测',
    required: true,
    suggestTemp: 0,
  },
  {
    key: 'extract',
    fastKey: 'graph_extract',
    name: '抽取 LLM',
    badge: '按需后置',
    icon: Braces,
    desc: '结构化字段抽取，从答案与引用中抽取实体 / 字段，供下游表格沉淀',
    duty: '抽取 LLM：图谱构建的实体 / 关系抽取，未配置时回退意图识别模型。',
    promptType: 19,
    promptTypeName: '图谱抽取',
    required: false,
    suggestTemp: 0.1,
  },
]

/** 角色绑定状态（从 QaConfig 分区读出）。 */
export interface RoleBinding {
  enabled: boolean
  llmConfigId: number | null
  promptTemplateId: number | null
  /** LLM 参数覆盖（temperature / max_tokens / timeout / max_retries 等） */
  params: Record<string, unknown>
}

type Dict = Record<string, unknown>

function asDict(v: unknown): Dict {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Dict) : {}
}

function numOrNull(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

/** 当前生效的 rewrite_scene 字典（顶层优先，回退 retrieval_config.rewrite_scene）。 */
export function readSceneDict(config: QaConfig | undefined): Dict {
  return asDict(config?.rewrite_scene ?? asDict(config?.retrieval_config).rewrite_scene)
}

function bindingFromNode(node: Dict, enabled: boolean): RoleBinding {
  return {
    enabled,
    llmConfigId: numOrNull(node.llm_config_id),
    promptTemplateId: numOrNull(node.prompt_template_id),
    params: asDict(node.llm_parameters),
  }
}

export function readRoleBinding(config: QaConfig | undefined, def: RoleDef): RoleBinding {
  if (!config) {
    return { enabled: def.required, llmConfigId: null, promptTemplateId: null, params: {} }
  }
  if (def.scene) {
    const scene = readSceneDict(config)
    return bindingFromNode(scene, scene.enabled !== false)
  }
  const node = asDict(asDict(config.fast_llm_config)[def.fastKey as string])
  return bindingFromNode(node, def.required || numOrNull(node.llm_config_id) !== null)
}

export interface RoleBindingInput {
  llmConfigId: number | null
  promptTemplateId: number | null
  params: Record<string, unknown>
}

/** 保存角色绑定 → QaConfig 分区 patch（后端按子键合并 + 全量校验）。 */
export function buildRolePatch(
  config: QaConfig | undefined,
  def: RoleDef,
  input: RoleBindingInput,
): UpdateQAConfigRequest {
  const node = {
    llm_config_id: input.llmConfigId,
    llm_parameters: input.params,
    prompt_template_id: input.promptTemplateId,
  }
  if (def.scene) {
    return { rewrite_scene: { ...readSceneDict(config), enabled: true, prompt_template_mode: 'system', ...node } }
  }
  return { fast_llm_config: { [def.fastKey as string]: node } }
}

/** 停用可选角色：清空绑定（后端语义：未配置 = 不生效）。 */
export function buildDisablePatch(config: QaConfig | undefined, def: RoleDef): UpdateQAConfigRequest {
  const empty = { llm_config_id: null, prompt_template_id: null }
  if (def.scene) {
    return { rewrite_scene: { ...readSceneDict(config), enabled: false, ...empty } }
  }
  return { fast_llm_config: { [def.fastKey as string]: { ...empty, llm_parameters: {} } } }
}

export const EMPTY_BINDING: RoleBinding = { enabled: false, llmConfigId: null, promptTemplateId: null, params: {} }
