/**
 * 逻辑知识库工作台（资源绑定改造 Phase 4）。
 *
 * 路由 /pipeline/kb/:id —— 与物理 Collection 文档页（/pipeline/libraries/:id）
 * 分离：本页展示逻辑知识库的运行时与资源视图（概览 + 运行时面板），
 * 修改走「复制为草稿 → 校验 → 发布 → 切换」，不提供直接编辑资源绑定。
 */
import { Link, useParams } from 'react-router'
import { ChevronLeft } from 'lucide-react'

import { useGetKnowledgeBase } from '@/api/generated/pipeline/pipeline'
import {
  KnowledgeBaseRuntimePanel,
} from '@/features/pipeline/components/KnowledgeBaseRuntime'
import { formatDate } from '@/lib/format'

export function Component() {
  const { id } = useParams()
  const kbId = Number(id)
  const kb = useGetKnowledgeBase(kbId, {
    query: { enabled: Number.isFinite(kbId) && kbId > 0 },
  })
  const data = kb.data?.data as
    | {
        name?: string
        description?: string | null
        status?: string
        created_at?: string | null
        updated_at?: string | null
        ingest_runtime_name?: string | null
        graph_runtime_name?: string | null
        document_count?: number
        chunk_count?: number
      }
    | undefined

  if (kb.isLoading) {
    return <div className="pl app-page"><main className="content">加载知识库…</main></div>
  }
  if (!data) {
    return (
      <div className="pl app-page">
        <main className="content">
          <div className="card"><div className="card-b">知识库不存在或已删除</div></div>
        </main>
      </div>
    )
  }

  return (
    <div className="pl app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <Link to="/pipeline/libraries">知识库</Link>
              <span>/</span>
              {data.name}
            </div>
            <h1>{data.name}</h1>
          </div>
        </div>
      </header>
      <main className="content">
        <section className="kb-workbench-overview">
          <div className="card">
            <div className="card-b">
              <h3>概览</h3>
              <div className="mini">
                <span>状态 <b>{data.status === 'ready' ? '就绪' : data.status}</b></span>
                <span>文档 <b className="num">{data.document_count ?? 0}</b></span>
                <span>分块 <b className="num">{(data.chunk_count ?? 0).toLocaleString()}</b></span>
                <span>创建于 {data.created_at ? formatDate(data.created_at) : '—'}</span>
              </div>
              {data.description ? <p>{data.description}</p> : null}
              <p className="runtime-hint">
                <ChevronLeft className="ic-sm ic" style={{ verticalAlign: -2 }} />
                文档加工请前往
                <Link to="/pipeline/libraries">物理 Collection 文档页</Link>
                ；本页管理运行时与资源。
              </p>
            </div>
          </div>
        </section>
        <section>
          <KnowledgeBaseRuntimePanel knowledgeBaseId={kbId} />
        </section>
      </main>
    </div>
  )
}
