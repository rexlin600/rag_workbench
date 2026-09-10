/**
 * RAG 流程编排图 API 服务
 */
import api from '../axios'

export interface FlowPosition {
  x: number
  y: number
}

export interface FlowNodeData {
  kind: string
  label: string
  subtitle?: string | null
  status: 'active' | 'disabled'
  disabled_reason?: string | null
}

export interface FlowNode {
  id: string
  type: string
  position: FlowPosition
  data: FlowNodeData
  zIndex?: number
}

export interface FlowEdge {
  id: string
  source: string
  target: string
  type?: string
  label?: string
  style?: Record<string, string>
  sourceHandle?: string
  targetHandle?: string
  pathOptions?: { offset?: number; borderRadius?: number }
  markerEnd?: Record<string, string | number>
  zIndex?: number
  data?: {
    nudgeX?: number
    nudgeY?: number
    centerX?: number
    centerY?: number
    condition?: string
  }
}

export interface FlowGroup {
  id: string
  label: string
  position: FlowPosition
  size: { width: number; height: number }
  style: { fill: string; stroke: string; color: string }
}

export interface FlowData {
  nodes: FlowNode[]
  edges: FlowEdge[]
  groups: FlowGroup[]
}

export async function getRagGraphFlow(configId?: number | null): Promise<{
  success: boolean
  data: FlowData
}> {
  const params = configId != null ? { config_id: configId } : {}
  return api.get('/api/v1/rag-graph/flow', { params })
}

/** @deprecated 使用 getRagGraphFlow 代替（VueFlow 版本） */
export async function getRagGraphMermaid(
  configId?: number | null,
): Promise<{ success: boolean; data: { mermaid: string } }> {
  const params = configId != null ? { config_id: configId } : {}
  return api.get('/api/v1/rag-graph/mermaid', { params })
}
