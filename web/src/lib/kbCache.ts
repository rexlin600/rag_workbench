/**
 * refreshKb — 知识库缓存统一失效助手。
 *
 * TanStack 的键匹配按数组元素逐一比较：列表键 ['/api/v1/knowledge-bases']
 * 与明细键 ['/api/v1/knowledge-bases/${kbId}'] 首元素是不同字符串，互不匹配。
 * 因此只失效列表前缀时，明细 / 配置 / 文档 / attempts / 图谱批次 / 索引修订
 * 等已挂载查询会一直返回旧数据（refetchOnWindowFocus 已全局关闭）。
 *
 * 这里统一失效两类键：
 * - 全局共享键：KB 列表（含 params 变体）+ config-options（KB 设置下拉）
 * - 单库明细族：首元素为 `/api/v1/knowledge-bases/${kbId}` 或以其为前缀的
 *   完整 URL 字符串（config / documents / attempts[/id] / graph-builds /
 *   index-revisions / storage-migrations），用 predicate 按 URL 前缀匹配，
 *   新增明细端点时无需同步维护本文件。
 */
import type { QueryClient } from '@tanstack/react-query'
import {
  getListKnowledgeBasesQueryKey,
  getListKnowledgeBaseConfigOptionsQueryKey,
} from '@/api/generated/pipeline/pipeline'

export function refreshKb(queryClient: QueryClient, kbId?: number): Promise<void> {
  const jobs: Array<Promise<unknown>> = [
    queryClient.invalidateQueries({ queryKey: getListKnowledgeBasesQueryKey() }),
    queryClient.invalidateQueries({ queryKey: getListKnowledgeBaseConfigOptionsQueryKey() }),
  ]
  if (kbId != null && kbId > 0) {
    jobs.push(queryClient.invalidateQueries({
      predicate: (query) => {
        const head = query.queryKey[0]
        return typeof head === 'string' &&
          (head === `/api/v1/knowledge-bases/${kbId}` || head.startsWith(`/api/v1/knowledge-bases/${kbId}/`))
      },
    }))
  }
  return Promise.all(jobs).then(() => undefined)
}

/**
 * refreshKbOptions — 仅失效 KB config-options 聚合键。
 *
 * config-options 是知识库设置/概览页资源下拉（模型、向量库、文件存储、
 * 解析引擎、图数据库、媒体模型等）的唯一数据源；这些资源在各自管理页
 * 新增/编辑/启停后，必须失效本键下拉才会出现新选项。
 */
export function refreshKbOptions(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: getListKnowledgeBaseConfigOptionsQueryKey() })
}

/**
 * refreshVectorCollections — 失效全部向量集合键。
 *
 * 键首元素是含 provider/db 的完整 URL（`/api/v1/vector/collections/${provider}/${db}`），
 * 无法用固定前缀键匹配，须用 predicate 按 URL 前缀失效；向量实例增删改
 * （连接信息变化）后，集合选择器与行内集合数随之刷新。
 */
export function refreshVectorCollections(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({
    predicate: (query) => typeof query.queryKey[0] === 'string' &&
      query.queryKey[0].startsWith('/api/v1/vector/collections'),
  })
}
