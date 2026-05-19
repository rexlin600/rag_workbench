/**
 * RAG 流程编排图 API 服务
 */
import api from '../axios'

export interface GraphNode {
  id: string
  label: string
  description: string
  color: string
  icon: string
}

export interface GraphEdge {
  from: string
  to: string
  label?: string
  condition?: string
}

export interface GraphSchema {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export async function getRagGraph(): Promise<{ success: boolean; data: GraphSchema }> {
  const res = await api.get('/rag-graph')
  return res.data
}
