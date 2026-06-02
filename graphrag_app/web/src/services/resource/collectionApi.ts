import api from '../axios'
import type { PaginationResponse } from '@/types/common'
import { normalizeListResponse, type ListResponse, type RawListResponse } from '../configuration/listResponse'

export interface CollectionInfo {
  name: string
  description: string | null
  dimension: number | null
  metric_type: string | null
  count: number | null
  created_at: string | null
}

export type CollectionListResponse = ListResponse<CollectionInfo>

export async function listCollections(
  provider: string,
  vectorDbName: string,
  page: number = 1,
  pageSize: number = 100
): Promise<CollectionListResponse> {
  const res = await api.get<RawListResponse<CollectionInfo>>(`/api/v1/collections/${provider}/${vectorDbName}`, {
    params: { page, page_size: pageSize }
  })
  return normalizeListResponse(res)
}
