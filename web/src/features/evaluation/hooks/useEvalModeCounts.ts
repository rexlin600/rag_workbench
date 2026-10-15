/** 评测任务 Tab 计数：按模式探测服务端全量 total。
 *  列表接口按页返回（新契约不再有 mode_counts），当前页凑数会少计/清零；
 *  每个 Tab 独立发 size=1 请求读 total，过滤口径与点击 Tab 后的列表完全一致。 */
import { useQueries } from '@tanstack/react-query'
import {
  getListEvalRunsQueryKey,
  listEvalRuns,
} from '@/api/generated/eval/eval'
import type { AxiosResponse } from 'axios'
import type { EvalRunPage } from '@/api/generated/model'
import { runsParams, unwrap } from '../lib'

export function useEvalModeCounts(tabs: { value: string }[]): Record<string, number> {
  const queries = useQueries({
    queries: tabs.map((t) => {
      const params = runsParams({ page: 1, size: 1, mode: t.value })
      return {
        queryKey: getListEvalRunsQueryKey(params),
        queryFn: () => listEvalRuns(params),
        staleTime: 15_000,
      }
    }),
  })
  const counts: Record<string, number> = {}
  tabs.forEach((t, i) => {
    counts[t.value] = unwrap(queries[i]?.data as AxiosResponse<EvalRunPage> | undefined)?.total ?? 0
  })
  return counts
}
