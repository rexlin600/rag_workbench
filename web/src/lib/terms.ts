/**
 * 全站术语展示统一口径（配置页/工作台/数据与扩展共用）。
 *
 * 规则：
 * - 产品/厂商名：一律官方大小写（DashVector、Milvus、pgvector、PostgreSQL、
 *   Neo4j、Elasticsearch、Qdrant）；引擎/类型代码（engine_type 等）仅作存储
 *   标识，展示一律经 `engineLabel` 转官方名，不裸露小写代码；
 * - 距离度量代码：大写 COSINE / IP / L2，引擎原生别名（dotproduct/euclidean）
 *   仅在提示文案中出现；
 * - 枚举状态（修订/查询/图谱批次）：统一中文标签，不裸露英文枚举值；
 * - 策略代码（切块）：中文标签为主、代码为辅（`递归文本切块 · simple`）。
 */

/** 引擎/类型代码 → 官方产品名（键一律小写匹配） */
const ENGINE_LABEL: Record<string, string> = {
  milvus: 'Milvus',
  pgvector: 'pgvector',
  postgresql: 'PostgreSQL',
  dashvector: 'DashVector',
  neo4j: 'Neo4j',
  elasticsearch: 'Elasticsearch',
  qdrant: 'Qdrant',
  tencent_vectordb: 'Tencent VectorDB',
  memgraph: 'Memgraph',
  falkordb: 'FalkorDB',
  local: '本地存储',
  s3: 'S3 对象存储',
  oss: '阿里云 OSS',
  obs: '华为 OBS',
  cos: '腾讯 COS',
}

export function engineLabel(type?: string | null): string {
  if (!type) return '—'
  return ENGINE_LABEL[type.toLowerCase()] ?? type
}

/** 索引修订状态 → 中文标签 + 徽章色调 */
export const REVISION_STATE: Record<string, { label: string; tone: string }> = {
  active: { label: '活跃', tone: 'ok' },
  provisioning: { label: '资源准备中', tone: 'info' },
  building: { label: '构建中', tone: 'info' },
  validating: { label: '验证中', tone: 'info' },
  retiring: { label: '退役中', tone: 'warn' },
  retired: { label: '已退役', tone: '' },
}

export function revisionStateMeta(state?: string | null): { label: string; tone: string } {
  if (!state) return { label: '—', tone: '' }
  return REVISION_STATE[state] ?? { label: state, tone: '' }
}

/** 文档查询/加工状态 → 中文标签 */
const QUERY_STATE: Record<string, string> = {
  queryable: '可查询',
  building: '加工中',
  pending: '等待中',
  failed: '失败',
}

export function queryStateLabel(state?: string | null): string {
  if (!state) return '等待中'
  return QUERY_STATE[state] ?? state
}

/** 图谱构建批次状态 → 中文标签 */
const GRAPH_BUILD_STATUS: Record<string, string> = {
  completed: '已完成',
  running: '运行中',
  pending: '等待中',
  failed: '失败',
  cancelled: '已取消',
}

export function graphBuildStatusLabel(status?: string | null): string {
  if (!status) return '—'
  return GRAPH_BUILD_STATUS[status] ?? status
}

/** 图谱构建范围 → 中文标签（短版，表格/批次列表用） */
const GRAPH_SCOPE: Record<string, string> = {
  all_queryable: '全部可查询',
  changed_since_last: '变更文档',
  failed_only: '仅重跑失败',
}

export function graphScopeLabel(scope?: string | null): string {
  if (!scope) return '—'
  return GRAPH_SCOPE[scope] ?? scope
}

/** 图谱写入方式 → 中文标签 */
const GRAPH_WRITE_MODE: Record<string, string> = {
  merge: '增量合并',
  rebuild_namespace: '清空命名空间重建',
}

export function graphWriteModeLabel(mode?: string | null): string {
  if (!mode) return '—'
  return GRAPH_WRITE_MODE[mode] ?? mode
}

/** 切块策略代码 → 中文标签（代码为辅） */
export const CHUNK_STRATEGY_LABEL: Record<string, string> = {
  simple: '递归文本切块 · simple',
  layered: 'Markdown 标题分层 · layered',
  semantic: '语义切块 · semantic',
  parent_child: '父子切块 · parent_child',
  record: '结构化记录透传 · record',
  no_chunk: '不切块 · no_chunk',
}

export function chunkStrategyLabel(code?: string | null): string {
  if (!code) return '—'
  return CHUNK_STRATEGY_LABEL[code] ?? code
}

/** 切块参数键 → 中文展示名（未知键回退原键名） */
const CHUNK_PARAM_LABEL: Record<string, string> = {
  chunk_size: '块大小',
  chunk_overlap: '重叠大小',
  is_separator_regex: '分隔符正则',
  merge_chunks: '合并小块',
  parent_chunk_size: '父块大小',
  parent_chunk_overlap: '父块重叠',
  child_chunk_size: '子块大小',
  child_chunk_overlap: '子块重叠',
  embedding_node_size: '嵌入节点大小',
  window_size: '语义窗口',
  min_chunk_size: '最小块大小',
  threshold: '相似度阈值',
}

export function chunkParamLabel(key: string): string {
  return CHUNK_PARAM_LABEL[key] ?? key
}

/** 切块参数值 → 展示文本（布尔转 是/否，其余 String 化） */
export function chunkParamValue(value: unknown): string {
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (value == null || value === '') return '—'
  return String(value)
}

/** 切块参数摘要（`块大小 1000 · 重叠大小 200`；空对象返回 null） */
export function chunkParamsSummary(params: Record<string, unknown> | null | undefined): string | null {
  const entries = Object.entries(params ?? {}).filter(([, v]) => v != null)
  if (entries.length === 0) return null
  return entries.map(([k, v]) => `${chunkParamLabel(k)} ${chunkParamValue(v)}`).join(' · ')
}

/**
 * 距离度量统一展示：输入容忍大小写与 SDK 别名（cosine/dotproduct/euclidean/
 * inner_product 等），统一输出「大写代码（中文 · 原生别名）」。
 * DashVector 的 dotproduct（即 IP）为唯一支持稀疏检索的度量，标签特别标注。
 */
const METRIC_CODE_ALIASES: Record<string, string> = {
  cosine: 'COSINE',
  cos: 'COSINE',
  ip: 'IP',
  innerproduct: 'IP',
  inner_product: 'IP',
  dotproduct: 'IP',
  'dot-product': 'IP',
  dot: 'IP',
  l2: 'L2',
  euclidean: 'L2',
  euclid: 'L2',
}

/** 任意来源的度量字符串 → 规范大写代码（未知值原样大写返回） */
export function metricCode(metric?: string | null): string {
  if (!metric) return '—'
  const key = metric.trim().toLowerCase()
  return METRIC_CODE_ALIASES[key] ?? metric.trim().toUpperCase()
}

/** 距离度量统一展示标签；engineType 用于 DashVector 稀疏检索标注 */
export function metricDisplay(metric?: string | null, engineType?: string | null): string {
  const code = metricCode(metric)
  if (code === 'COSINE') return 'COSINE（余弦相似度）'
  if (code === 'IP') {
    return engineType?.toLowerCase() === 'dashvector'
      ? 'IP（内积 · dotproduct · 支持稀疏检索）'
      : 'IP（内积 · dotproduct）'
  }
  if (code === 'L2') return 'L2（欧氏距离 · euclidean）'
  return code
}

/** 知识库类型 → 展示标签 */
const KB_TYPE_LABEL: Record<string, string> = {
  rag: 'RAG 检索',
  wiki: 'Wiki 知识库',
}

export function kbTypeLabel(type?: string | null): string {
  if (!type) return 'RAG 检索'
  return KB_TYPE_LABEL[type.toLowerCase()] ?? type
}

/** 知识库运行状态 → 中文标签 + 徽章色调 */
const KB_STATUS: Record<string, { label: string; tone: string }> = {
  ready: { label: '就绪', tone: 'ok' },
  draft: { label: '草稿', tone: 'warn' },
  provisioning: { label: '资源准备中', tone: 'info' },
  migrating: { label: '迁移中', tone: 'warn' },
  error: { label: '需处理', tone: 'err' },
}

export function kbStatusMeta(status?: string | null): { label: string; tone: string } {
  if (!status) return { label: '就绪', tone: '' }
  return KB_STATUS[status] ?? { label: status, tone: '' }
}

/** 阶段失败 error_code → 中文短标签（message 缺失时的兜底说明） */
const STAGE_ERROR_CODE: Record<string, string> = {
  main_chain_failed: '主链执行失败',
  executor_error: '富化执行器异常',
  no_input: '输入内容不可用',
  graph_store_missing: '未绑定图数据库',
}

export function stageErrorCodeLabel(code?: string | null): string {
  if (!code) return '执行失败'
  return STAGE_ERROR_CODE[code] ?? code
}
