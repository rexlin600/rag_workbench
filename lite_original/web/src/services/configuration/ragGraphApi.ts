/**
 * RAG 流程编排图 API 服务
 */
import api from '../axios'

export async function getRagGraphMermaid(): Promise<{ success: boolean; data: { mermaid: string } }> {
  return api.get('/api/v1/rag-graph/mermaid')
}
