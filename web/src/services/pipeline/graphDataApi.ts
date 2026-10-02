/**
 * 图谱数据浏览与人工纠偏 API
 *
 * 后端：/api/v1/pipeline-jobs/graph-data/*（graph_data_router）
 * 只读：实体模糊搜索 / 实体详情（含溯源与关联边）/ 邻域子图；
 * 纠偏：实体编辑 / 实体删除（级联边）/ 关系删除 / 实体合并。
 * 纠偏会联动同步 {graph_id}_graphrag 索引向量（后端闭环）。
 */
import api from '../axios'

export interface GraphEntity {
  id: string
  name: string
  type: string
  aliases: string[]
  description: string
  sources: { doc_id: string; chunk_id: string; quote: string | null }[]
}

export interface GraphEdgeBrief {
  id: string
  type: string
  from_entity_id: string
  to_entity_id: string
  from_name: string
  to_name: string
}

export interface GraphEntityDetail extends GraphEntity {
  edges: GraphEdgeBrief[]
}

export interface GraphRelation extends GraphEdgeBrief {
  confidence: number
}

export interface GraphSubgraph {
  entities: GraphEntity[]
  relations: GraphRelation[]
}

export interface GraphSearchParams {
  graph_id: string
  q: string
  limit?: number
  graph_store?: string
}

export async function searchGraphEntities(
  params: GraphSearchParams,
): Promise<GraphEntity[]> {
  const response = await api.get<{ success: boolean; data?: GraphEntity[] }>(
    '/api/v1/pipeline-jobs/graph-data/search',
    { params },
  )
  if (!response.success || !response.data) throw new Error('实体搜索失败')
  return response.data
}

export async function getGraphEntityDetail(
  entityId: string,
  graphId: string,
  graphStore = 'neo4j',
): Promise<GraphEntityDetail> {
  const response = await api.get<{ success: boolean; data?: GraphEntityDetail }>(
    `/api/v1/pipeline-jobs/graph-data/entity/${encodeURIComponent(entityId)}`,
    { params: { graph_id: graphId, graph_store: graphStore } },
  )
  if (!response.success || !response.data) throw new Error('查询实体详情失败')
  return response.data
}

export async function getGraphSubgraph(params: {
  graph_id: string
  entity_id: string
  hops?: number
  limit?: number
  graph_store?: string
}): Promise<GraphSubgraph> {
  const response = await api.get<{ success: boolean; data?: GraphSubgraph }>(
    '/api/v1/pipeline-jobs/graph-data/subgraph',
    { params },
  )
  if (!response.success || !response.data) throw new Error('查询邻域子图失败')
  return response.data
}

export interface EntityEditPayload {
  name?: string
  type?: string
  aliases?: string[]
  description?: string
}

export async function editGraphEntity(
  entityId: string,
  graphId: string,
  payload: EntityEditPayload,
  options?: { graph_store?: string; vector_db_name?: string },
): Promise<GraphEntity> {
  const response = await api.patch<{ success: boolean; data?: GraphEntity }>(
    `/api/v1/pipeline-jobs/graph-data/entity/${encodeURIComponent(entityId)}`,
    payload,
    {
      params: {
        graph_id: graphId,
        graph_store: options?.graph_store ?? 'neo4j',
        vector_db_name: options?.vector_db_name ?? 'Milvus',
      },
    },
  )
  if (!response.success || !response.data) throw new Error('实体编辑失败')
  return response.data
}

export async function deleteGraphEntity(
  entityId: string,
  graphId: string,
  options?: { graph_store?: string; vector_db_name?: string },
): Promise<{ deleted_entity: string; deleted_edges: number }> {
  const response = await api.delete<{
    success: boolean
    data?: { deleted_entity: string; deleted_edges: number }
  }>(`/api/v1/pipeline-jobs/graph-data/entity/${encodeURIComponent(entityId)}`, {
    params: {
      graph_id: graphId,
      graph_store: options?.graph_store ?? 'neo4j',
      vector_db_name: options?.vector_db_name ?? 'Milvus',
    },
  })
  if (!response.success || !response.data) throw new Error('实体删除失败')
  return response.data
}

export async function deleteGraphRelation(
  relationId: string,
  graphId: string,
  options?: { graph_store?: string; vector_db_name?: string },
): Promise<void> {
  const response = await api.delete<{ success: boolean }>(
    `/api/v1/pipeline-jobs/graph-data/relation/${encodeURIComponent(relationId)}`,
    {
      params: {
        graph_id: graphId,
        graph_store: options?.graph_store ?? 'neo4j',
        vector_db_name: options?.vector_db_name ?? 'Milvus',
      },
    },
  )
  if (!response.success) throw new Error('关系删除失败')
}

export async function mergeGraphEntity(
  survivorId: string,
  mergedEntityId: string,
  graphId: string,
  options?: { graph_store?: string; vector_db_name?: string },
): Promise<void> {
  const response = await api.post<{ success: boolean }>(
    `/api/v1/pipeline-jobs/graph-data/entity/${encodeURIComponent(survivorId)}/merge`,
    { merged_entity_id: mergedEntityId },
    {
      params: {
        graph_id: graphId,
        graph_store: options?.graph_store ?? 'neo4j',
        vector_db_name: options?.vector_db_name ?? 'Milvus',
      },
    },
  )
  if (!response.success) throw new Error('实体合并失败')
}
