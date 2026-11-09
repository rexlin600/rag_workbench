import { RefreshButton } from '@/components/mgmt-bits'
import { useNavigate, useParams } from 'react-router'
import { ArrowRight, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteKnowledgeBase,
  useListKnowledgeBases,
} from '@/api/generated/pipeline/pipeline'
import type { KnowledgeBaseView } from '@/api/generated/model'
import { apiErrorMessage } from '@/lib/apiError'
import { refreshKb } from '@/lib/kbCache'
import { cn } from '@/lib/utils'
import { ConfirmDialog } from '@/features/workbench/components/ConfirmDialog'
import { PipelinePager } from '@/features/pipeline/components/PipelinePager'
import { KBSettingsDialog } from '@/features/pipeline/components/KBSettingsDialog'
import { KbCover } from '@/features/pipeline/components/KbCover'
import { KnowledgeBaseLightCreateDialog } from '@/features/pipeline/components/KnowledgeBaseRuntime'
import '@/features/pipeline/pipeline.css'


/** 知识库页（原型 knowledge-base.html 两态）：
 * 态 1 /pipeline/libraries —— 逻辑知识库卡片网格；
 * 态 2 /pipeline/libraries/:id —— 旧库内文档表已随阶段 3 旧链（/pipeline
 * 文档/任务聚合）下线，改为引导跳转知识库工作台（/pipeline/kb/:id）。
 *
 * 契约口径：
 * - 列表只以 knowledge_bases 为业务主键；Collection 是知识库运行时的物理资产，
 *   不在此页单独展示，避免同一资产被重复计数或把 GraphRAG 派生 Collection 误认为知识库。
 * - 兼容历史直链的 :id 仍使用 ref_key（provider::db::collection），无法直接映射
 *   逻辑知识库 ID，统一引导回列表选择。 */
export function Component() {
  const { id } = useParams()
  return (
    <div className="pl app-page">
      {id ? <LegacyLibraryView /> : <LibraryListView />}
    </div>
  )
}

/* ================= 态 1 · 知识库卡片网格 ================= */

function LibraryListView() {
  const navigate = useNavigate()
  const [createOpen, setCreateOpen] = useState(false)

  return (
    <>
      <header className="page-head">
        <div className="spread">
          <div>
<h1>知识库</h1>
            <p className="sub">知识库是文档、索引和加工配置的业务边界；资源在知识库设置中按需绑定。</p>
          </div>
          <div className="actions">
            <RefreshButton queryKeys={['/api/v1/knowledge-bases']} />
            <button className="btn primary" onClick={() => setCreateOpen(true)}>
              <Plus className="ic-sm ic" />
              新建知识库
            </button>
          </div>
        </div>
      </header>

      <main className="content">
        <LogicalKnowledgeBaseSection />
      </main>

      <KnowledgeBaseLightCreateDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={(kbId) => navigate(`/pipeline/kb/${kbId}`)}
      />

    </>
  )
}


/* ================= 态 2 · 旧直链引导（库内文档表已下线） ================= */

function LegacyLibraryView() {
  const navigate = useNavigate()
  return (
    <>
      <header className="page-head">
        <div className="spread">
          <div>
<h1>库内文档</h1>
          </div>
        </div>
      </header>

      <main className="content">
        <section>
          <div className="empty">
            <div className="e-t">文档管理已迁移至知识库工作台</div>
            <p>
              库内文档直链（provider::db::collection 旧格式）不再维护；
              请从知识库列表进入对应知识库的工作台管理文档、任务与图谱。
            </p>
            <div style={{ display: 'flex', gap: 8, justifyContent: 'center', marginTop: 12 }}>
              <button className="btn primary" onClick={() => navigate('/pipeline/libraries')}>
                返回知识库列表
              </button>
            </div>
          </div>
        </section>
      </main>
    </>
  )
}


/** 知识库分页查询页：以知识库为业务边界展示状态、资源摘要与数据资产，
 * 不暴露连接详情。筛选条件和页码直接传给服务端。 */
function LogicalKnowledgeBaseSection() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [manageId, setManageId] = useState<number | null>(null)
  const [deleting, setDeleting] = useState<KnowledgeBaseView | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const deleteKb = useDeleteKnowledgeBase()
  const [keyword, setKeyword] = useState('')
  const [status, setStatus] = useState('all')
  const [kbType, setKbType] = useState('all')
  const [query, setQuery] = useState({ keyword: '', status: 'all', kbType: 'all' })
  const [page, setPage] = useState(1)
  const pageSize = 12
  const knowledgeBases = useListKnowledgeBases({
    page,
    size: pageSize,
    keyword: query.keyword.trim() || undefined,
    status: query.status === 'all' ? undefined : query.status,
    kb_type: query.kbType === 'all' ? undefined : query.kbType,
  })
  const pageData = knowledgeBases.data?.data
  const rows = pageData?.items ?? []
  const total = pageData?.total ?? 0
  const currentPage = pageData?.page ?? page
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const applyQuery = () => {
    setQuery({ keyword, status, kbType })
    setPage(1)
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    try {
      await deleteKb.mutateAsync({ kbId: deleting.id })
      refreshKb(queryClient, deleting.id)
      setDeleting(null)
    } catch (err) {
      // 有进行中任务 409 等：全局 mutation onError 兜底 toast，这里只防未捕获
      toast.error(apiErrorMessage(err))
    } finally {
      setDeleteBusy(false)
    }
  }

  const statusMeta = (value: string) => {
    if (value === 'ready') return { label: '就绪', tone: 'ok' }
    if (value === 'provisioning') return { label: '资源准备中', tone: 'info' }
    if (value === 'migrating') return { label: '迁移中', tone: 'warn' }
    if (value === 'draft') return { label: '待配置', tone: 'neutral' }
    if (value === 'error') return { label: '需处理', tone: 'err' }
    return { label: value || '未知', tone: 'neutral' }
  }

  if (knowledgeBases.isLoading) {
    return (
      <section>
        <div className="card"><div className="card-b">加载逻辑知识库…</div></div>
      </section>
    )
  }
  return (
    <section>
      <div className="kb-filterbar" role="search" aria-label="知识库筛选">
        <input
          className="input"
          aria-label="搜索知识库"
          placeholder="搜索名称、标签或描述"
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          onKeyDown={(event) => { if (event.key === 'Enter') applyQuery() }}
        />
        <select className="select" aria-label="筛选知识库状态" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="all">全部状态</option>
          <option value="ready">就绪</option>
          <option value="draft">待配置</option>
          <option value="provisioning">资源准备中</option>
          <option value="migrating">迁移中</option>
          <option value="error">需处理</option>
        </select>
        <select className="select" aria-label="筛选知识库类型" value={kbType} onChange={(event) => setKbType(event.target.value)}>
          <option value="all">全部类型</option>
          <option value="rag">RAG 检索</option>
        </select>
        <button type="button" className="btn" onClick={applyQuery}>筛选</button>
        <span className="kb-filter-result">共 {total} 个结果</span>
      </div>

      <div className="kb-grid">
        {rows.map((kb) => {
          const state = statusMeta(kb.status)
          const vectorAndEmbedding = [kb.embedding_model, kb.vector_store_name].filter(Boolean).join(' · ') || '待配置'
          const storageAndGraph = [kb.storage_name, kb.graph_store_name].filter(Boolean).join(' · ') || '待配置'
          return (
          <article
            className="card kb-card"
            key={kb.id}
            onClick={(e) => {
              if (e.target instanceof Element && e.target.closest('button, a, .dropdown')) return
              navigate(`/pipeline/kb/${kb.id}`)
            }}
          >
            <div className="card-b">
              <div className="spread">
                <div className="kb-thumb">
                  <KbCover seed={kb.id} name={kb.name} width={120} height={72} radius={10} />
                </div>
                <div className="kb-head-main">
                  <h3 className="truncate">{kb.name}</h3>
                  <span className={cn('badge', state.tone)}><span className="dot" />{state.label}</span>
                </div>
              </div>
              <div className="kb-tags">
                <span>RAG 检索</span>
                {kb.index_strategy === 'rag_hybrid' ? <span>混合检索</span> : null}
                {kb.graph_store_name ? <span>知识图谱</span> : null}
                {kb.status === 'draft' ? <span>待配置</span> : null}
              </div>
              <div className="kb-rule" />
              <dl className="kb-summary">
                <div><dt>嵌入 / 向量库</dt><dd title={vectorAndEmbedding}>{vectorAndEmbedding}</dd></div>
                <div><dt>文件 / 图数据库</dt><dd title={storageAndGraph}>{storageAndGraph}</dd></div>
                <div><dt>文档 / 可查询</dt><dd>{kb.document_count ?? 0} / {kb.status === 'ready' ? kb.document_count ?? 0 : 0}</dd></div>
              </dl>
            </div>
            <div className="kb-foot">
              <button className="btn sm" onClick={() => navigate(`/pipeline/kb/${kb.id}`)}>
                <ArrowRight className="ic-sm ic" />进入工作台
              </button>
              <button className="btn sm" onClick={() => setManageId(kb.id)}>管理配置</button>
              <button
                className="btn sm danger"
                aria-label={`删除知识库 ${kb.name}`}
                onClick={() => setDeleting(kb)}
              >
                <Trash2 className="ic-sm ic" />删除
              </button>
            </div>
          </article>
          )
        })}
        {knowledgeBases.isError ? (
          <div className="empty kb-grid-message">
            <div className="e-t">知识库列表加载失败</div>
            <p>{apiErrorMessage(knowledgeBases.error)}</p>
            <button className="btn sm" onClick={() => void knowledgeBases.refetch()}>重试</button>
          </div>
        ) : null}
        {!knowledgeBases.isError && total === 0 && !knowledgeBases.isLoading ? (
          <div className="empty kb-grid-message">
            <div className="e-t">暂无知识库</div>
            <p>先创建知识库，再到工作台的「管理知识库配置」绑定资源；首个可索引文档进入时懒建物理 Collection。</p>
          </div>
        ) : null}
      </div>

      {!knowledgeBases.isError && total > 0 ? (
        <PipelinePager
          page={currentPage}
          size={pageSize}
          total={total}
          onPage={setPage}
          info={`第 ${currentPage} / ${totalPages} 页 · 共 ${total} 个知识库`}
        />
      ) : null}

      {manageId != null ? (
        <KBSettingsDialog open onClose={() => setManageId(null)} kbId={manageId} />
      ) : null}

      <ConfirmDialog
        open={deleting != null}
        title="删除知识库"
        message={`将物理删除知识库「${deleting?.name ?? ''}」的全部数据：文档、版本、加工记录、向量集合、图谱数据与源文件，操作不可恢复。`}
        confirmLabel="删除知识库"
        busy={deleteBusy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
      />
    </section>
  )
}
