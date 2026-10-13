/**
 * useStableQuery — 决策 #14：稳定公共数据的 SWR hook。
 *
 * 包装 TanStack useQuery：
 * - initialData 先读 localCache（命中即秒渲染，TTL 30 分钟）
 * - staleTime 5 分钟（稳定公共数据：目录快照/厂商/检索模式枚举/loaders/分块策略等）
 * - 成功后写回缓存；网络失败回退缓存值（tryCatch 兜底）
 */
import { useQuery, type UseQueryOptions, type UseQueryResult } from '@tanstack/react-query'
import { cacheGet, cacheSet } from '@/lib/localCache'

export const STABLE_QUERY_STALE_TIME = 5 * 60 * 1000
const CACHE_TTL = 30 * 60 * 1000

export function stableCacheKey(key: readonly unknown[]): string {
  return key.map((part) => (typeof part === 'object' ? JSON.stringify(part) : String(part))).join('::')
}

/**
 * @param cacheKey 唯一缓存键（通常直接用 queryKey）
 * @param options 透传 useQuery 选项（staleTime 默认 5 分钟，可覆盖）
 */
export function useStableQuery<
  TQueryFnData,
  TError = Error,
  TData = TQueryFnData,
>(
  cacheKey: readonly unknown[],
  fetcher: (context: { signal: AbortSignal }) => Promise<TQueryFnData>,
  options?: Omit<UseQueryOptions<TQueryFnData, TError, TData>, 'queryKey' | 'queryFn'>,
): UseQueryResult<TData, TError> {
  const key = stableCacheKey(cacheKey)
  const cached = cacheGet<TQueryFnData>(key)
  return useQuery<TQueryFnData, TError, TData>({
    queryKey: cacheKey,
    queryFn: async ({ signal }) => {
      try {
        const data = await fetcher({ signal })
        cacheSet(key, data, CACHE_TTL)
        return data
      } catch (err) {
        const fallback = cacheGet<TQueryFnData>(key)
        if (fallback !== undefined) return fallback
        throw err
      }
    },
    initialData: cached,
    staleTime: STABLE_QUERY_STALE_TIME,
    ...options,
  })
}
