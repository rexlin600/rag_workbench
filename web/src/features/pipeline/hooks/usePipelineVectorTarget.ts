import { useListVectorStores } from '@/api/generated/model-management/model-management'
import {
  PIPELINE_DB_FALLBACK,
  PIPELINE_PROVIDER_FALLBACK,
} from '@/features/pipeline/constants'

/**
 * 解析向量库路由参数：知识库（态 1）以 vector collection 为主键，
 * provider/db 取自 /vector/stores —— 优先首个启用的本地实例（pgvector/Milvus
 * 自托管、不依赖外部凭据；远程云实例凭据缺失时集合接口会 500 拖空列表），
 * 再退回首个启用实例，契约未就绪时回落到常量。
 */
export interface PipelineVectorTarget {
  provider: string
  db: string
  /** 是否仍在解析（解析完成前以兜底值渲染，避免阻塞首屏）。 */
  resolved: boolean
}

export function usePipelineVectorTarget(): PipelineVectorTarget {
  const { data } = useListVectorStores({ size: 20 })
  const items = data?.data?.items ?? []
  const first =
    items.find((s) => s.enable !== false && s.is_local) ??
    items.find((s) => s.enable !== false) ??
    items[0]
  if (!first) {
    return { provider: PIPELINE_PROVIDER_FALLBACK, db: PIPELINE_DB_FALLBACK, resolved: false }
  }
  return { provider: first.provider, db: first.vector_db_name, resolved: true }
}
