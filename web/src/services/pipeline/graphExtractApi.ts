/**
 * 图谱构建 API：状态底表（切块产物 × 文档级图谱状态）+ 多产物同步构建任务
 *
 * 事实源为 Neo4j：构建状态（图内 :BuildState）仅作增量缓存/报告，
 * 图里有没有该文档贡献以 live_entities / graph_collections / drift 为准。
 */
import api from '../axios'
import { markJobFinished, submitPipelineJob, watchPipelineJob } from './pipelineJobApi'

// ── 状态底表 ────────────────────────────────────────────────

export type GraphDocState =
  | 'unbuilt'       // 未构建（或无有效台账）
  | 'unchanged'     // 已构建 · 未变
  | 'changed'       // 内容已变更 · 待重抽
  | 'missing'       // 台账说建过但图里没有 → 以图为准，待重建
  | 'vanished'      // 切块产物已删除 · 待清理
  | 'vanished_artifact' // 产物文件已不存在且无图谱贡献记录
  | 'orphan'        // 图里有贡献、产物/台账已无 → 图谱残留（反向对账 P0-13）

/** 图内 :BuildState 节点（增量缓存 / 报告，非事实源） */
export interface GraphBuildState {
  valid?: boolean
  graph_id?: string
  doc_key?: string
  doc_id?: string
  artifact_id?: string
  file_path?: string
  content_hash?: string
  schema_version?: string
  /** 抽取块数 */
  windows_total?: number
  entity_count?: number
  relation_count?: number
  prompt_template_id?: number
  built_at?: string | null
}

export interface GraphStatusItem {
  artifact_id: string
  doc_id: string | null
  doc_name: string
  doc_category?: string | null
  doc_size?: number | null
  chunk_total: number
  chunk_code?: string | null
  chunk_name?: string | null
  file_path: string | null
  file_alive: boolean
  created_at: string | null
  /** Neo4j 是否可达（不可达时不下漂移结论） */
  graph_available?: boolean
  collections: string[]
  graph: {
    state: GraphDocState
    collection_name?: string
    collections?: string[]
    build_state_valid?: boolean
    /** 图内 :BuildState 节点（缓存 / 报告） */
    build_state?: GraphBuildState
    /** 图实数（事实源）：该文档在图中的实体数；null=图不可达 */
    live_entities?: number | null
    /** 图内出现该文档的知识库（事实源；不依赖 BuildState） */
    graph_collections?: string[]
    /** Neo4j 是否可达 */
    graph_available?: boolean
    /** BuildState 快照 vs 图实数对账结果（null=一致或无法判定） */
    drift?: 'missing' | 'mismatch' | null
    // 兼容字段
    content_hash?: string
    schema_version?: string
    windows_total?: number
    entities?: number
    relations?: number
    built_at?: string | null
  }
}

export interface GraphStats {
  entities: number
  relations: number
  chunks: number
  docs: number
  available: boolean
}

export type GraphStageStatus = 'none' | 'building' | 'fresh' | 'stale' | 'broken' | 'error'

export interface GraphStageInfo {
  status: GraphStageStatus
  reasons: string[]
}

export interface GraphCommunityStageInfo extends GraphStageInfo {
  stats?: {
    communities?: number
    summarized?: number
    levels?: Record<string, number>
    vector_collection?: string
    vector_rows?: number
    entity_count?: number
    relation_count?: number
    built_at?: string
    content_hash?: string
  }
}

export interface GraphStageStatusMap {
  standard: Record<string, string>
  collections: Record<string, { graph: GraphStageInfo; community: GraphCommunityStageInfo }>
}

export interface GraphStatusResponse {
  success: boolean
  data: {
    items: GraphStatusItem[]
    total: number
    page: number
    page_size: number
    collections: string[]
    stats: Record<string, GraphStats>
    /** 图内 :BuildState 汇总 */
    build_states: {
      total: number
      valid: number
      by_collection: Record<string, number>
      by_schema_version: Record<string, number>
    }
    /** 阶段标准状态（图谱/社区统一枚举，G3） */
    stage_status?: GraphStageStatusMap
  }
}

export interface GraphBuildStatesResponse {
  success: boolean
  data: {
    items: GraphBuildState[]
    total: number
    available: boolean
  }
}

/** 图内全部 :BuildState 节点明细（可视化） */
export async function getGraphBuildStates(): Promise<GraphBuildStatesResponse['data']> {
  const response = await api.get<GraphBuildStatesResponse>(
    '/api/v1/pipeline-jobs/graph-build-states',
  )
  if (!response.success || !response.data) throw new Error('查询 BuildState 明细失败')
  return response.data
}

export async function getGraphStatus(
  page = 1,
  pageSize = 10,
  search?: string,
  collectionName?: string,
): Promise<GraphStatusResponse['data']> {
  const response = await api.get<GraphStatusResponse>('/api/v1/pipeline-jobs/graph-status', {
    params: {
      page,
      page_size: pageSize,
      search: search || undefined,
      collection_name: collectionName || undefined,
    },
  })
  if (!response.success || !response.data) throw new Error('查询图谱状态失败')
  return response.data
}

// ── 抽取类型默认值（无领域预设，仅实体 / 关系两张表）──────────

export interface GraphSchemaDefaults {
  entity_types: string[]
  relation_types: string[]
}

export async function getGraphSchemaDefaults(): Promise<GraphSchemaDefaults> {
  const response = await api.get<{ success: boolean; data?: GraphSchemaDefaults }>(
    '/api/v1/pipeline-jobs/graph-schema-defaults',
  )
  if (!response.success || !response.data) throw new Error('查询图谱默认类型失败')
  return response.data
}

/** 按 doc_id 扣减图内残留贡献（反向对账 orphan，P0-13） */
export async function cleanupGraphDocument(collectionName: string, docId: string): Promise<void> {
  const formData = new FormData()
  formData.append('collection_name', collectionName)
  formData.append('doc_id', docId)
  const response = await api.post<{ success: boolean }>(
    '/api/v1/pipeline-jobs/graph-document-cleanup',
    formData,
  )
  if (!response.success) throw new Error('清理图谱残留失败')
}

// ── 词表（graph_schema_type，P0-10）──────────────────────────

export interface GraphSchemaTypeItem {
  id: number
  collection_name: string
  kind: 'entity' | 'relation' | string
  label: string
  description?: string | null
  examples?: string[]
  source_hint?: string[]
  target_hint?: string[]
  origin: string
  enabled: boolean
  deleted_flag?: boolean
  pack: string
  required: boolean
  sort_order: number
  updated_at?: string | null
}

/** 全局预设 + 指定本库覆盖（解析在前端完成，与后端 resolve_vocabulary 同规则）。 */
export async function getGraphSchema(
  collectionName?: string,
  allScopes = false,
): Promise<GraphSchemaTypeItem[]> {
  const response = await api.get<{ success: boolean; data?: { items: GraphSchemaTypeItem[] } }>(
    '/api/v1/pipeline-jobs/graph-schema',
    { params: { collection_name: collectionName || undefined, all_scopes: allScopes || undefined } },
  )
  if (!response.success || !response.data) throw new Error('查询图谱词表失败')
  return response.data.items
}

// ── 词表管理页：分页合并视图 ─────────────────────────────────

/** 管理页合并视图行：库作用域下 = 本库覆盖行 ⊕ 未覆盖的全局行。 */
export interface GraphSchemaViewRow {
  global: GraphSchemaTypeItem | null
  override: GraphSchemaTypeItem | null
  /** 展示行（override ?? global），排序/过滤/编辑均基于它 */
  row: GraphSchemaTypeItem
  /** row 是否归属当前作用域（库作用域下的全局行为 false，仅可切换注入） */
  owned: boolean
  /** 生效注入状态（override.enabled ?? (global.required || global.enabled)） */
  eff_enabled: boolean
  overridden: boolean
  required: boolean
}

export interface GraphSchemaPageData {
  items: GraphSchemaViewRow[]
  total: number
  page: number
  page_size: number
  /** 全部存在覆盖行的作用域（含其他类型），供作用域下拉与空作用域回退 */
  scopes: string[]
  stats: { total: number; enabled: number; required: number; overrides: number }
}

export interface GraphSchemaPageQuery {
  collection_name?: string
  kind?: 'entity' | 'relation'
  pack?: string
  origin?: string
  search?: string
  page: number
  page_size?: number
}

/** 管理页分页查询：合并视图 + 过滤，按 (来源, 领域包, 词条) 排序。 */
export async function getGraphSchemaPage(q: GraphSchemaPageQuery): Promise<GraphSchemaPageData> {
  const response = await api.get<{ success: boolean; data?: GraphSchemaPageData }>(
    '/api/v1/pipeline-jobs/graph-schema',
    {
      params: {
        collection_name: q.collection_name || undefined,
        kind: q.kind || undefined,
        pack: q.pack || undefined,
        origin: q.origin || undefined,
        search: q.search || undefined,
        page: q.page,
        page_size: q.page_size ?? 20,
      },
    },
  )
  if (!response.success || !response.data) throw new Error('查询图谱词表失败')
  return response.data
}

/** 词条 upsert 入参：命中 (collection_name, kind, label) 即整体覆盖，软删行复活。 */
export interface GraphSchemaTypeUpsertPayload {
  collection_name?: string
  kind: 'entity' | 'relation'
  label: string
  description?: string | null
  examples?: string[]
  source_hint?: string[]
  target_hint?: string[]
  origin?: string
  enabled?: boolean
  pack?: string
  required?: boolean
  sort_order?: number
}

export async function upsertGraphSchemaType(
  payload: GraphSchemaTypeUpsertPayload,
): Promise<GraphSchemaTypeItem> {
  const response = await api.post<{ success: boolean; data?: GraphSchemaTypeItem }>(
    '/api/v1/pipeline-jobs/graph-schema',
    payload,
  )
  if (!response.success || !response.data) throw new Error('保存图谱词条失败')
  return response.data
}

export async function deleteGraphSchemaType(id: number): Promise<void> {
  const response = await api.delete<{ success: boolean }>(
    `/api/v1/pipeline-jobs/graph-schema/${id}`,
  )
  if (!response.success) throw new Error('删除图谱词条失败')
}

/** 观测词条（observed）提升为启用（→ promoted），下一次构建生效。 */
export async function promoteGraphSchemaType(id: number): Promise<GraphSchemaTypeItem> {
  const response = await api.post<{ success: boolean; data?: GraphSchemaTypeItem }>(
    `/api/v1/pipeline-jobs/graph-schema/${id}/promote`,
  )
  if (!response.success || !response.data) throw new Error('提升图谱词条失败')
  return response.data
}

// ── 构建任务 ────────────────────────────────────────────────

export interface GraphBuildRequest {
  file_ids: string[]
  collection_name: string
  entity_types?: string[]
  relation_types?: string[]
  dry_run?: boolean
  dry_run_sample?: 'head' | 'evenly'
  mode?: 'incremental' | 'rebuild'
  cache_policy?: 'keep' | 'clear'
  window_size?: number
  window_overlap?: number
}

export interface GraphBuildDoneEvent {
  type: 'done'
  entities?: number
  relations?: number
  llm_tokens?: number
  cache_hits?: number
  windows_total?: number
  skipped?: number
  cleaned?: number
  failed?: number
  mode?: string
  /** 社区构建（graph_community）done 载荷字段 */
  communities?: number
  summarized?: number
  merged_descriptions?: number
  duration_seconds?: number
  vector?: { collection?: string; rows?: number; entities?: number; communities_with_summary?: number }
  items?: { doc: string; action: string; entities?: number; relations?: number; llm_tokens?: number; error?: string }[]
  [key: string]: unknown
}

export type GraphBuildStreamEvent =
  | { type: 'progress'; value?: number; message?: string }
  | GraphBuildDoneEvent
  | { type: 'error'; message: string }

/** 提交图谱同步构建任务并轮询进度（模式同 vectorStoreApi） */
export async function* startGraphBuildStream(
  request: GraphBuildRequest,
  signal?: AbortSignal,
): AsyncGenerator<GraphBuildStreamEvent, void, unknown> {
  const formData = new FormData()
  formData.append('file_ids', JSON.stringify(request.file_ids))
  formData.append('collection_name', request.collection_name)
  if (request.entity_types?.length) formData.append('entity_types', JSON.stringify(request.entity_types))
  if (request.relation_types?.length) formData.append('relation_types', JSON.stringify(request.relation_types))
  if (request.dry_run) formData.append('dry_run', 'true')
  if (request.dry_run_sample) formData.append('dry_run_sample', request.dry_run_sample)
  if (request.window_size && request.window_size > 1) {
    formData.append('window_size', String(request.window_size))
    if (request.window_overlap) formData.append('window_overlap', String(request.window_overlap))
  }
  if (request.mode) formData.append('mode', request.mode)
  if (request.cache_policy) formData.append('cache_policy', request.cache_policy)
  try {
    const job = await submitPipelineJob('graph', formData)
    for await (const event of watchPipelineJob<GraphBuildStreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('graph')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交图谱构建任务失败',
    }
  }
}


// ── 社区构建（G3：Leiden 社区 + 多级摘要 + 双向量化）─────────────

export interface GraphCommunityRequest {
  collection_name: string
  /** 摘要层级：top=顶层 / top2=前两层 / all=全部层级 */
  summarize_levels?: 'top' | 'top2' | 'all'
  /** Leiden 细分阈值：≥该成员数的社区递归细分 */
  max_cluster_size?: number
  /** 摘要门槛：<该成员数的社区不生成摘要（向量由实体描述覆盖） */
  min_community_size?: number
  concurrency?: number
}

/** 提交社区构建任务并轮询进度（图谱构建同款模式；仅任务提交，执行在 worker） */
export async function* startGraphCommunityStream(
  request: GraphCommunityRequest,
  signal?: AbortSignal,
): AsyncGenerator<GraphBuildStreamEvent, void, unknown> {
  const formData = new FormData()
  formData.append('collection_name', request.collection_name)
  if (request.summarize_levels) formData.append('summarize_levels', request.summarize_levels)
  if (request.max_cluster_size) formData.append('max_cluster_size', String(request.max_cluster_size))
  if (request.min_community_size) formData.append('min_community_size', String(request.min_community_size))
  if (request.concurrency) formData.append('concurrency', String(request.concurrency))
  try {
    const job = await submitPipelineJob('graph_community', formData)
    for await (const event of watchPipelineJob<GraphBuildStreamEvent>(job.id, signal)) {
      if ((event as { type?: string }).type === 'snapshot') continue
      if (event.type === 'done' || event.type === 'error') markJobFinished('graph_community')
      yield event
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    yield {
      type: 'error',
      message: error instanceof Error ? error.message : '提交社区构建任务失败',
    }
  }
}
