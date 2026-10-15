// R2-D: 已迁移 shadcn 标准件（局部 overlay 锁滚动改由 Radix Dialog 接管）
/** DatasetsPage — /eval/datasets（?edit=:id 直达条目管理）。
 *  原型 eval-datasets.html 两态：数据集列表 → 条目管理（文件导入维护 + 状态筛选 + 模板下载）。
 *  题号由系统生成（#id，只读）；条目「无效」为 raw_extra.invalid 布尔口径，运行评测时跳过。 */
import { useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Database,
  Download,
  EyeOff,
  Info,
  List,
  LoaderCircle,
  Pencil,
  Plus,
  RefreshCw,
  Upload,
} from 'lucide-react'
import {
  downloadEvalSetTemplate,
  useAddEvalSetItemsWithFormData,
  useAddEvalSetItemsWithJson,
  useCreateEvalSetWithFormData,
  useCreateEvalSetWithJson,
  useDeleteEvalSet,
  useDeleteEvalSetItem,
  useListEvalSetItems,
  useListEvalSets,
} from '@/api/generated/eval/eval'
import type { AxiosResponse } from 'axios'
import type { EvalSetItemResp, EvalSetResp } from '@/api/generated/model'
import { FileDropzone } from '@/components/FileDropzone'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { formatDate, formatRelativeTime } from '@/lib/format'
import { parseEvalItemsText, unwrap, type ImportParseResult } from '../lib'
import {
  EvalConfirmDialog,
  EvalDialog,
  EvalDrawer,
  EvalEmpty,
  EvalPager,
} from '../components/EvalBits'

const SETS_KEY = ['/api/v1/eval/sets']
const setItemsKey = (setId: number) => [`/api/v1/eval/sets/${setId}/items`]

/** 题目状态筛选口径（与后端 listEvalSetItems ?status= 枚举一致）。 */
type ItemStatusFilter = 'all' | 'valid' | 'invalid'

/** 模板下载（generated downloadEvalSetTemplate → Blob 保存）。 */
async function saveTemplate() {
  try {
    const resp: AxiosResponse<Blob> = await downloadEvalSetTemplate()
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = 'eval-set-template.jsonl'
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    toast.success('已下载题集模板 eval-set-template.jsonl')
  } catch {
    toast.error('模板下载失败，请稍后重试')
  }
}

/* ================= 题目编辑弹窗（紧凑：题号只读 · 问题/参考答案两行 · 元数据默认折叠） ================= */
function ItemEditDialog({
  open,
  onClose,
  item,
  onSave,
  busy,
}: {
  open: boolean
  onClose: () => void
  item?: EvalSetItemResp
  onSave: (v: { question: string; ground_truth: string; raw_extra?: Record<string, unknown> }) => void
  busy?: boolean
}) {
  const [question, setQuestion] = useState('')
  const [groundTruth, setGroundTruth] = useState('')
  const [meta, setMeta] = useState('')
  const [metaErr, setMetaErr] = useState('')
  const [metaOpen, setMetaOpen] = useState(false)
  const lastKey = useRef<string | null>(null)

  const key = `${item?.id ?? 'new'}:${open}`
  if (key !== lastKey.current) {
    lastKey.current = key
    setQuestion(item?.question ?? '')
    setGroundTruth(item?.ground_truth ?? '')
    setMeta(item?.raw_extra ? JSON.stringify(item.raw_extra, null, 2) : '')
    setMetaErr('')
    setMetaOpen(false)
  }

  const invalid = Boolean(item?.raw_extra && (item.raw_extra as Record<string, unknown>).invalid)
  const metaKeys = useMemo(() => Object.keys(item?.raw_extra ?? {}), [item])

  const submit = () => {
    if (!question.trim() || !groundTruth.trim()) {
      toast.error('问题与参考答案均为必填')
      return
    }
    let rawExtra: Record<string, unknown> | undefined
    if (meta.trim()) {
      try {
        const parsed: unknown = JSON.parse(meta)
        if (parsed !== null && typeof parsed === 'object' && !Array.isArray(parsed)) {
          rawExtra = parsed as Record<string, unknown>
        } else {
          setMetaErr('元数据必须是 JSON 对象（{}）')
          return
        }
      } catch {
        setMetaErr('元数据 JSON 解析失败')
        return
      }
    }
    onSave({ question: question.trim(), ground_truth: groundTruth.trim(), raw_extra: rawExtra })
  }

  const formatMeta = () => {
    if (!meta.trim()) return
    try {
      setMeta(JSON.stringify(JSON.parse(meta) as unknown, null, 2))
      setMetaErr('')
    } catch {
      setMetaErr('元数据 JSON 解析失败')
    }
  }

  return (
    <EvalDialog
      open={open}
      onClose={onClose}
      wide
      title={`编辑题目 #${item?.id ?? ''}`}
      badge={
        <span className={`badge ${invalid ? 'neutral' : 'ok'}`} title={invalid ? '运行评测时跳过' : '参与运行评测'}>
          {invalid ? '无效' : '有效'}
        </span>
      }
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="button" className="btn primary" disabled={busy} onClick={submit}>
            {busy ? <LoaderCircle className="ic ic-sm ic-spin" /> : <Check className="ic ic-sm" />}
            保存
          </button>
        </>
      }
    >
      <div className="row" style={{ gap: 8, marginBottom: 10 }}>
        <label className="label" style={{ marginBottom: 0 }}>题号</label>
        <span className="chip mono">#{item?.id ?? '—'}</span>
        <span className="help" style={{ margin: 0 }}>由系统生成，不可修改</span>
      </div>
      <div className="field" style={{ marginBottom: 10 }}>
        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
          <label className="label" htmlFor="item-question" style={{ marginBottom: 0 }}>问题<span className="req">*</span></label>
          <span className="help" style={{ margin: 0 }}>{question.length} 字</span>
        </div>
        <textarea
          className="textarea"
          id="item-question"
          style={{ minHeight: 64, lineHeight: 1.55 }}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="如：GraphRAG 的社区摘要分几层？"
        />
      </div>
      <div className="field" style={{ marginBottom: 10 }}>
        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
          <label className="label" htmlFor="item-gt" style={{ marginBottom: 0 }}>参考答案<span className="req">*</span></label>
          <span className="help" style={{ margin: 0 }}>{groundTruth.length} 字</span>
        </div>
        <textarea
          className="textarea"
          id="item-gt"
          style={{ minHeight: 80, lineHeight: 1.55 }}
          value={groundTruth}
          onChange={(e) => setGroundTruth(e.target.value)}
          placeholder="评测判分依据的黄金答案"
        />
      </div>
      <div className="field" style={{ marginBottom: 0 }}>
        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
          <button
            type="button"
            className="op-link"
            aria-expanded={metaOpen}
            onClick={() => setMetaOpen((v) => !v)}
          >
            <ChevronDown
              className="ic ic-sm"
              style={{ transform: metaOpen ? 'none' : 'rotate(-90deg)', transition: 'transform .12s' }}
            />
            元数据（raw_extra · JSON）
            {metaKeys.length > 0 ? <span className="badge neutral">{metaKeys.length} 个字段</span> : null}
          </button>
          {metaOpen ? (
            <button type="button" className="btn ghost sm" disabled={!meta.trim()} title="按 JSON 格式缩进排版" onClick={formatMeta}>
              格式化
            </button>
          ) : null}
        </div>
        {metaOpen ? (
          <>
            <textarea
              className={`textarea mono${metaErr ? ' err' : ''}`}
              id="item-meta"
              aria-label="元数据（raw_extra · JSON）"
              style={{ minHeight: 116, lineHeight: 1.5 }}
              value={meta}
              onChange={(e) => { setMeta(e.target.value); setMetaErr('') }}
              placeholder={'可选 · 如 {\n  "reference": "doc12#c87",\n  "tag": "表格追问"\n}'}
              spellCheck={false}
            />
            {metaErr ? <div className="err-msg">{metaErr}</div> : <div className="help">参考分块定位、标签等附加信息；标记「无效」由列表操作维护</div>}
          </>
        ) : (
          <div className="row wrap" style={{ gap: 4 }}>
            {metaKeys.slice(0, 6).map((k) => (
              <span key={k} className="chip mono" style={{ fontSize: 11 }}>{k}</span>
            ))}
            {metaKeys.length > 6 ? <span className="help" style={{ margin: 0 }}>+{metaKeys.length - 6} …</span> : null}
            {metaKeys.length === 0 ? <span className="help" style={{ margin: 0 }}>无附加字段 · 展开后可编辑</span> : null}
          </div>
        )}
      </div>
    </EvalDialog>
  )
}

/* ================= 页面 ================= */
export function Component() {
  const [searchParams, setSearchParams] = useSearchParams()
  const editId = Number(searchParams.get('edit')) || null
  const qc = useQueryClient()

  /* ---- 态 1 · 数据集列表 ---- */
  const [listPage, setListPage] = useState(1)
  const [listSize, setListSize] = useState(20)
  const setsQuery = useListEvalSets({ page: listPage, size: listSize })
  const sets = useMemo(() => unwrap(setsQuery.data)?.items ?? [], [setsQuery.data])

  const [drawerNew, setDrawerNew] = useState(false)
  const [dlgUpload, setDlgUpload] = useState(false)
  const [editTarget, setEditTarget] = useState<EvalSetResp | null>(null)
  const [delTarget, setDelTarget] = useState<EvalSetResp | null>(null)
  const [newName, setNewName] = useState('')
  const [newDesc, setNewDesc] = useState('')

  const [upName, setUpName] = useState('')
  const [upDesc, setUpDesc] = useState('')
  const [upFile, setUpFile] = useState<File | null>(null)
  const [upParse, setUpParse] = useState<ImportParseResult | null>(null)
  const editingSet = useMemo(() => sets.find((s) => s.id === editTarget?.id) ?? editTarget, [sets, editTarget])

  /* ---- 态 2 · 条目管理 ---- */
  const curSet = useMemo(() => sets.find((s) => s.id === editId) ?? null, [sets, editId])
  const [itemPage, setItemPage] = useState(1)
  const [itemSize, setItemSize] = useState(20)
  const [itemStatus, setItemStatus] = useState<ItemStatusFilter>('all')
  const itemsQuery = useListEvalSetItems(
    editId ?? 0,
    { page: itemPage, size: itemSize, status: itemStatus },
    { query: { enabled: editId != null } },
  )
  const itemPageData = unwrap(itemsQuery.data)
  const items = itemPageData?.items ?? []
  const itemTotal = itemPageData?.total ?? curSet?.item_count ?? 0

  const [dlgImport, setDlgImport] = useState(false)
  const [impFile, setImpFile] = useState<File | null>(null)
  const [impParse, setImpParse] = useState<ImportParseResult | null>(null)
  const [impMsg, setImpMsg] = useState<{ text: string; ok: boolean } | null>(null)
  const [itemEdit, setItemEdit] = useState<EvalSetItemResp | null>(null)
  const [delItem, setDelItem] = useState<EvalSetItemResp | null>(null)
  const [invalidItem, setInvalidItem] = useState<EvalSetItemResp | null>(null)

  /* ---- mutations ---- */
  const invalidateSets = () => {
    void qc.invalidateQueries({ queryKey: SETS_KEY })
    if (editId != null) void qc.invalidateQueries({ queryKey: setItemsKey(editId) })
  }
  const createJson = useCreateEvalSetWithJson()
  const createForm = useCreateEvalSetWithFormData()
  const deleteSet = useDeleteEvalSet()
  const addJson = useAddEvalSetItemsWithJson()
  const addForm = useAddEvalSetItemsWithFormData()
  const deleteItem = useDeleteEvalSetItem()

  /* ---- 态 1 行为 ---- */
  const enterItems = (id: number) => {
    setItemPage(1)
    setItemStatus('all')
    setSearchParams({ edit: String(id) }, { replace: false })
  }
  const backToList = () => {
    setSearchParams({}, { replace: true })
  }
  const closeImport = () => {
    setDlgImport(false)
    setImpFile(null)
    setImpParse(null)
    setImpMsg(null)
  }
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: SETS_KEY })
    if (editId != null) void qc.invalidateQueries({ queryKey: setItemsKey(editId) })
  }

  const saveNewSet = async () => {
    if (!newName.trim()) {
      toast.error('名称必填：同一工作区内唯一')
      return
    }
    try {
      const resp = await createJson.mutateAsync({ data: { name: newName.trim(), description: newDesc.trim() || null } })
      const created = resp.data
      toast.success(`已创建数据集「${created?.name ?? newName.trim()}」· 点击数据集名称进入题目管理`)
      setDrawerNew(false)
      setNewName('')
      setNewDesc('')
      invalidateSets()
    } catch {
      toast.error('创建数据集失败（重名会被阻断）')
    }
  }

  const loadUpFile = (f: File | null) => {
    setUpFile(f)
    if (!f) {
      setUpParse(null)
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      const parsed = parseEvalItemsText(String(reader.result ?? ''))
      setUpParse(parsed)
      if (!upName.trim()) setUpName(f.name.replace(/\.[^.]+$/, '').trim())
    }
    reader.readAsText(f)
  }

  const uploadCreate = async () => {
    if (!upFile) {
      toast.error('请先选择 .jsonl / .csv 文件（可先下载模板）')
      return
    }
    const name = upName.trim() || upFile.name.replace(/\.[^.]+$/, '').trim() || '未命名数据集'
    try {
      const resp = await createForm.mutateAsync({
        data: { file: upFile, name, description: upDesc.trim() || `上传创建 · ${upParse?.okCount ?? ''}${upParse?.okCount ? ' 条题目' : '由文件解析'}`.trim() || null },
      })
      toast.success(`已创建「${resp.data?.name ?? name}」· 文件题目已导入`)
      setDlgUpload(false)
      setUpFile(null); setUpParse(null); setUpName(''); setUpDesc('')
      invalidateSets()
    } catch {
      toast.error('上传创建失败，请检查文件格式')
    }
  }

  const removeSet = async () => {
    if (!delTarget) return
    try {
      await deleteSet.mutateAsync({ setId: delTarget.id })
      toast.success(`已删除数据集「${delTarget.name}」`)
      setDelTarget(null)
      invalidateSets()
    } catch {
      toast.error('删除数据集失败')
    }
  }

  /* ---- 态 2 行为 ---- */
  const loadImpFile = (f: File | null) => {
    setImpFile(f)
    setImpMsg(null)
    if (!f) {
      setImpParse(null)
      return
    }
    const reader = new FileReader()
    reader.onload = () => setImpParse(parseEvalItemsText(String(reader.result ?? '')))
    reader.readAsText(f)
  }

  const startImport = async () => {
    if (!editId || !impFile) {
      toast.error('请先选择或拖入 .jsonl / .csv 文件（可先下载模板）')
      return
    }
    try {
      const resp = await addForm.mutateAsync({ setId: editId, data: { file: impFile } })
      const added = resp.data?.added ?? 0
      if (added > 0) {
        toast.success(`成功导入 ${added} 条题目`)
        closeImport()
        invalidateSets()
      } else {
        setImpMsg({ text: '导入失败：服务端未解析到有效题目行', ok: false })
      }
    } catch {
      setImpMsg({ text: '导入失败：请检查文件格式（支持 .jsonl / .csv）', ok: false })
    }
  }

  const saveItem = async (v: { question: string; ground_truth: string; raw_extra?: Record<string, unknown> }) => {
    if (!editId || !itemEdit) return
    const orig = itemEdit
    try {
      // 契约暂无单题 update 接口：delete + re-add 实现「改」；外部题号等导入字段原样保留
      await deleteItem.mutateAsync({ setId: editId, itemId: orig.id })
      await addJson.mutateAsync({
        setId: editId,
        data: {
          items: [{
            question: v.question,
            ground_truth: v.ground_truth,
            external_id: orig.external_id ?? null,
            raw_extra: { ...(orig.raw_extra ?? {}), ...(v.raw_extra ?? {}) },
          }],
        },
      })
      toast.success('题目已保存')
      setItemEdit(null)
      invalidateSets()
    } catch {
      toast.error('题目保存失败')
    }
  }

  const removeItem = async () => {
    if (!editId || !delItem) return
    try {
      await deleteItem.mutateAsync({ setId: editId, itemId: delItem.id })
      toast.success(`已删除题目 #${delItem.id}`)
      setDelItem(null)
      invalidateSets()
    } catch {
      toast.error('删除题目失败')
    }
  }

  /** 确认后标记无效：delete + re-add 保留原字段，写 raw_extra.invalid。 */
  const confirmInvalid = async () => {
    if (!editId || !invalidItem) return
    const item = invalidItem
    try {
      await deleteItem.mutateAsync({ setId: editId, itemId: item.id })
      await addJson.mutateAsync({
        setId: editId,
        data: {
          items: [{
            question: item.question,
            ground_truth: item.ground_truth,
            external_id: item.external_id ?? null,
            raw_extra: { ...(item.raw_extra ?? {}), invalid: true } as Record<string, unknown>,
          }],
        },
      })
      toast.success('已标记无效（运行评测时跳过）')
      setInvalidItem(null)
      invalidateSets()
    } catch {
      toast.error('标记失败，请重试')
    }
  }

  /** 恢复有效：低风险操作，直接执行（无需二次确认）。 */
  const restoreItem = async (item: EvalSetItemResp) => {
    if (!editId) return
    try {
      await deleteItem.mutateAsync({ setId: editId, itemId: item.id })
      const rest = { ...(item.raw_extra ?? {}) } as Record<string, unknown>
      delete rest.invalid
      await addJson.mutateAsync({
        setId: editId,
        data: {
          items: [{
            question: item.question,
            ground_truth: item.ground_truth,
            external_id: item.external_id ?? null,
            raw_extra: rest as Record<string, unknown>,
          }],
        },
      })
      toast.success('已恢复有效')
      invalidateSets()
    } catch {
      toast.error('恢复失败，请重试')
    }
  }

  /* ================= 渲染 ================= */
  return (
    <main className="page">
      <div className="page-head">
        <div className="spread">
          <div>
            {editId == null ? (
              <div className="breadcrumb"><span>评测分析</span><span>/</span>数据集</div>
            ) : (
              <div className="breadcrumb">
                <button type="button" className="btn ghost sm" style={{ marginRight: 2 }} onClick={backToList}>
                  <svg className="ic ic-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round"><path d="m15 18-6-6 6-6" /></svg>
                  返回数据集
                </button>
                <span>评测分析</span><span>/</span>
                <a href="/eval/datasets" onClick={(e) => { e.preventDefault(); backToList() }}>数据集</a>
                <span>/</span><b style={{ color: 'var(--foreground)' }}>{curSet?.name ?? `#${editId}`} · 题目</b>
              </div>
            )}
            <h1>{editId == null ? '数据集' : '题目管理'}</h1>
            {editId == null ? (
              <p className="muted" style={{ margin: '3px 0 0', fontSize: '12.5px' }}>管理及导入 RAG 系统的离线黄金测试集，用作后续模型效果自动化评估</p>
            ) : (
              <p className="mono muted" style={{ margin: '2px 0 0', fontSize: 12 }}>
                <span>#{editId}</span> · <span>{curSet?.name ?? '—'}</span> · 共 <span className="num">{itemTotal}</span> 题
              </p>
            )}
          </div>
          <div className="actions">
            {editId == null ? (
              <>
                <button type="button" className="btn" onClick={refresh} disabled={setsQuery.isFetching}>
                  <RefreshCw className={`ic${setsQuery.isFetching ? ' ic-spin' : ''}`} />
                  刷新
                </button>
                <button type="button" className="btn primary" onClick={() => { setNewName(''); setNewDesc(''); setDrawerNew(true) }}>
                  <Plus className="ic" />
                  新建数据集
                </button>
                <button type="button" className="btn" onClick={() => { setUpName(''); setUpDesc(''); loadUpFile(null); setDlgUpload(true) }}>
                  <Upload className="ic" />
                  上传创建
                </button>
              </>
            ) : (
              <button type="button" className="btn" onClick={refresh} disabled={itemsQuery.isFetching}>
                <RefreshCw className={`ic${itemsQuery.isFetching ? ' ic-spin' : ''}`} />
                刷新
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="content">
        {editId == null ? (
          /* ============ 态 1 · 数据集列表 ============ */
          <section>
            {setsQuery.isLoading ? (
              <div className="card row" style={{ padding: '34px 16px', justifyContent: 'center', gap: 8, color: 'var(--muted-fg)', fontSize: 13 }}>
                <LoaderCircle className="ic ic-spin" />
                加载中...
              </div>
            ) : sets.length === 0 ? (
              <div className="card">
                <EvalEmpty
                  title="暂无数据集"
                  hint="点击右上角「新建数据集」或「上传创建」导入 .jsonl / .csv 黄金测试集"
                  icon={<Database className="ic" />}
                />
              </div>
            ) : (
              <>
                <div className="table-wrap">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th style={{ minWidth: 200 }}>数据集</th>
                        <th className="num" style={{ width: 88 }}>题目数</th>
                        <th style={{ minWidth: 220 }}>描述</th>
                        <th style={{ width: 130 }}>创建时间</th>
                        <th style={{ width: 130 }}>操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sets.map((s) => (
                        <tr key={s.id} data-ds-id={s.id}>
                          <td>
                            <span
                              className="cell-main"
                              style={{ cursor: 'pointer', color: 'inherit' }}
                              title="进入题目管理页"
                              onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--primary)')}
                              onMouseLeave={(e) => (e.currentTarget.style.color = 'inherit')}
                              onClick={() => enterItems(s.id)}
                            >
                              {s.name}
                            </span>
                            <div className="cell-sub mono">#{s.id}</div>
                          </td>
                          <td className="num">{s.item_count}</td>
                          <td>
                            <span className="truncate" style={{ display: 'block', maxWidth: 280 }}>{s.description || '—'}</span>
                          </td>
                          <td className="num" title={s.created_at ? formatDate(s.created_at) : undefined}>{s.created_at ? formatRelativeTime(s.created_at) : '—'}</td>
                          <td>
                            <div className="row" style={{ gap: 4, flexWrap: 'nowrap' }}>
                              <button type="button" className="op-link" title="查看题目" onClick={() => enterItems(s.id)}>
                                <List className="ic ic-sm" />
                                题目
                              </button>
                              <button type="button" className="op-link" title="编辑（更新接口待后端排期）" onClick={() => setEditTarget(s)}>
                                <Pencil className="ic ic-sm" />
                                编辑
                              </button>
                              <button type="button" className="op-link danger" title="删除数据集" onClick={() => setDelTarget(s)}>
                                <svg className="ic ic-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" /></svg>
                                删除
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <EvalPager
                  page={listPage}
                  size={listSize}
                  total={unwrap(setsQuery.data)?.total ?? sets.length}
                  onPage={setListPage}
                  onSize={(s) => { setListSize(s); setListPage(1) }}
                />
              </>
            )}
          </section>
        ) : (
          /* ============ 态 2 · 题目管理 ============ */
          <section>
            <div className="toolbar">
              <Select
                value={itemStatus}
                onValueChange={(v) => { setItemStatus(v as ItemStatusFilter); setItemPage(1) }}
              >
                <SelectTrigger className="h-[30px] w-[128px]" aria-label="题目状态筛选">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">全部状态</SelectItem>
                  <SelectItem value="valid">有效</SelectItem>
                  <SelectItem value="invalid">无效</SelectItem>
                </SelectContent>
              </Select>
              <span className="muted" style={{ fontSize: 12 }}>无效题目在运行评测时跳过</span>
              <span className="spacer" />
              <button
                type="button"
                className="btn primary"
                title="上传 .jsonl / .csv 文件导入题目"
                onClick={() => { loadImpFile(null); setDlgImport(true) }}
              >
                <Upload className="ic" />
                导入题目
              </button>
            </div>

            {itemsQuery.isLoading ? (
              <div className="card row" style={{ padding: '34px 16px', justifyContent: 'center', gap: 8, color: 'var(--muted-fg)', fontSize: 13 }}>
                <LoaderCircle className="ic ic-spin" />
                加载中...
              </div>
            ) : items.length === 0 ? (
              <div className="card">
                <EvalEmpty
                  title={itemStatus === 'all' ? '暂无题目' : itemStatus === 'valid' ? '暂无有效题目' : '暂无无效题目'}
                  hint={itemStatus === 'all' ? '点击右上角「导入题目」上传 .jsonl / .csv 文件维护数据集条目' : '切换到「全部状态」查看其他题目'}
                  icon={<List className="ic" />}
                />
              </div>
            ) : (
              <div className="table-wrap">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th style={{ width: 76 }} title="由系统生成，不可修改">题号</th>
                      <th style={{ width: '46%', minWidth: 260 }}>问题</th>
                      <th style={{ width: '38%', minWidth: 200 }}>参考答案</th>
                      <th style={{ width: 132 }}>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((it) => {
                      const invalid = Boolean(it.raw_extra && (it.raw_extra as Record<string, unknown>).invalid)
                      return (
                        <tr key={it.id} data-invalid={invalid || undefined}>
                          <td className="nowrap"><span className="num">#{it.id}</span></td>
                          <td>
                            <div className="row" style={{ minWidth: 0 }}>
                              {invalid ? (
                                <span className="badge neutral" style={{ flex: 'none' }} title="运行评测时跳过">
                                  <EyeOff className="ic ic-sm" style={{ width: 11, height: 11 }} />
                                  无效
                                </span>
                              ) : null}
                              <span
                                className="line-clamp-2"
                                style={{ flex: 1, minWidth: 0, wordBreak: 'break-word' }}
                                title={it.question || '未命名问题'}
                              >
                                {it.question || '未命名问题'}
                              </span>
                            </div>
                          </td>
                          <td>
                            <span
                              className="line-clamp-2"
                              style={{ wordBreak: 'break-word' }}
                              title={it.ground_truth || undefined}
                            >
                              {it.ground_truth || '—'}
                            </span>
                          </td>
                          <td>
                            <div className="row" style={{ gap: 4, flexWrap: 'nowrap' }}>
                              <button type="button" className="op-link" title="编辑题目" onClick={() => setItemEdit(it)}>
                                <Pencil className="ic ic-sm" />
                                编辑
                              </button>
                              {invalid ? (
                                <button type="button" className="op-link" title="恢复有效" onClick={() => void restoreItem(it)}>
                                  <Check className="ic ic-sm" />
                                  恢复
                                </button>
                              ) : (
                                <button type="button" className="op-link" title="标记无效（需确认）" onClick={() => setInvalidItem(it)}>
                                  <AlertTriangle className="ic ic-sm" />
                                  无效
                                </button>
                              )}
                              <button type="button" className="op-link danger" title="删除题目" onClick={() => setDelItem(it)}>
                                <svg className="ic ic-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" /></svg>
                                删除
                              </button>
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <EvalPager
              page={itemPage}
              size={itemSize}
              total={itemTotal}
              onPage={setItemPage}
              onSize={(s) => { setItemSize(s); setItemPage(1) }}
            />
          </section>
        )}
      </div>

      {/* ---- 新建数据集抽屉 ---- */}
      <EvalDrawer
        open={drawerNew}
        onClose={() => setDrawerNew(false)}
        title="数据集信息"
        badge={<span className="badge neutral mono">自动生成 ID</span>}
        icon={<Database className="ic" />}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setDrawerNew(false)}>取消</button>
            <button type="button" className="btn primary" disabled={createJson.isPending} onClick={() => void saveNewSet()}>
              {createJson.isPending ? <LoaderCircle className="ic ic-sm ic-spin" /> : <Check className="ic ic-sm" />}
              保存
            </button>
          </>
        }
      >
        <div className="field">
          <label className="label" htmlFor="ds-name">名称<span className="req">*</span></label>
          <input className="input" id="ds-name" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="如：产品FAQ问答对" />
          <div className="help">同一工作区内唯一；重名将阻断保存</div>
        </div>
        <div className="field">
          <label className="label" htmlFor="ds-desc">描述</label>
          <textarea className="textarea" id="ds-desc" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="用途、来源与校验方式，便于团队复用" />
        </div>
      </EvalDrawer>

      {/* ---- 上传创建数据集弹窗 ---- */}
      <EvalDialog
        open={dlgUpload}
        onClose={() => setDlgUpload(false)}
        title="上传创建数据集"
        icon={<Upload className="ic ic-sm" />}
        footer={
          <>
            <button type="button" className="btn ghost" onClick={saveTemplate}>
              <Download className="ic" />
              下载模板
            </button>
            <span className="flex1" />
            <button type="button" className="btn" onClick={() => setDlgUpload(false)}>取消</button>
            <button type="button" className="btn primary" disabled={createForm.isPending} onClick={() => void uploadCreate()}>
              {createForm.isPending ? <LoaderCircle className="ic ic-sm ic-spin" /> : <Upload className="ic ic-sm" />}
              上传并创建
            </button>
          </>
        }
      >
        <div className="field" style={{ marginBottom: 14 }}>
          <label className="label" htmlFor="up-name">数据集名称</label>
          <input className="input" id="up-name" value={upName} onChange={(e) => setUpName(e.target.value)} placeholder="留空则使用文件名" />
          <div className="help">同一工作区内唯一；留空时以文件名（去扩展名）命名</div>
        </div>
        <div className="field" style={{ marginBottom: 14 }}>
          <label className="label" htmlFor="up-desc">描述</label>
          <textarea className="textarea" id="up-desc" rows={2} style={{ minHeight: 52 }} value={upDesc} onChange={(e) => setUpDesc(e.target.value)} placeholder="用途、来源与校验方式（可选）" />
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label className="label">题目文件</label>
          <FileDropzone
            file={upFile}
            onFile={loadUpFile}
            title="点击选择或拖拽文件到此处"
            hint="支持 .jsonl（每行一题）/ .csv；文件行数将作为初始题目数"
            fileExtra={upParse ? `${Math.max(upParse.okCount, 1)} 行` : undefined}
          />
        </div>
      </EvalDialog>

      {/* ---- 编辑数据集弹窗（契约暂无 update 接口：只读提示） ---- */}
      <EvalDialog
        open={!!editingSet}
        onClose={() => setEditTarget(null)}
        title="编辑数据集"
        footer={
          <>
            <button type="button" className="btn" onClick={() => setEditTarget(null)}>取消</button>
            <button type="button" className="btn primary" disabled title="更新接口待后端排期（契约缺 PUT /eval/sets/{id}）">
              保存（待排期）
            </button>
          </>
        }
      >
        <div className="field" style={{ marginBottom: 14 }}>
          <label className="label" htmlFor="ds-edit-name">数据集名称<span className="req">*</span></label>
          <input className="input" id="ds-edit-name" defaultValue={editingSet?.name ?? ''} placeholder="数据集名称" disabled />
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label className="label" htmlFor="ds-edit-desc">描述</label>
          <textarea className="textarea" id="ds-edit-desc" rows={2} style={{ minHeight: 52 }} defaultValue={editingSet?.description ?? ''} disabled />
        </div>
        <div className="callout warn" style={{ marginTop: 12 }}>
          <Info className="ic" style={{ color: 'var(--warn)', flex: 'none', marginTop: 2 }} />
          <div className="flex1">数据集更新接口待后端排期（当前契约仅有创建 / 删除 / 条目维护），暂不支持改名与改描述。</div>
        </div>
      </EvalDialog>

      {/* ---- 导入题目弹窗（中间仅统一上传组件；左下模板 / 右下取消 + 导入） ---- */}
      <EvalDialog
        open={dlgImport}
        onClose={closeImport}
        title="导入题目"
        icon={<Upload className="ic ic-sm" />}
        footer={
          <>
            <button type="button" className="btn ghost" onClick={saveTemplate}>
              <Download className="ic" />
              下载模板
            </button>
            <span className="flex1" />
            <button type="button" className="btn" onClick={closeImport}>取消</button>
            <button
              type="button"
              className="btn primary"
              disabled={!impFile || addForm.isPending}
              title={impFile ? '上传文件到服务端解析导入' : '请先选择或拖入文件'}
              onClick={() => void startImport()}
            >
              {addForm.isPending ? <LoaderCircle className="ic ic-sm ic-spin" /> : <Upload className="ic ic-sm" />}
              上传并导入
            </button>
          </>
        }
      >
        <FileDropzone
          file={impFile}
          onFile={loadImpFile}
          title="点击选择或拖拽文件到此处"
          hint="支持 .jsonl（每行一题）/ .csv；题号由系统生成；解析失败行自动跳过"
          fileExtra={impParse ? `可解析 ${impParse.okCount} 条${impParse.failCount > 0 ? ` · 失败 ${impParse.failCount}` : ''}` : undefined}
        />
        {impParse && impParse.failCount > 0 ? (
          <div className="err-c" style={{ fontSize: 12, marginTop: 8 }}>
            失败 {impParse.failCount} 条 · 行号 {impParse.errorLines.slice(0, 8).join('、')}{impParse.errorLines.length > 8 ? '…' : ''}
          </div>
        ) : null}
        {impMsg ? (
          <div
            className={`imp-msg ${impMsg.ok ? 'ok' : 'err'}`}
            style={{ marginTop: 8, fontSize: 12, fontWeight: 500, color: impMsg.ok ? 'var(--ok)' : 'var(--destructive)' }}
          >
            {impMsg.text}
          </div>
        ) : null}
      </EvalDialog>

      {/* ---- 删除数据集确认 ---- */}
      <EvalConfirmDialog
        open={!!delTarget}
        onClose={() => setDelTarget(null)}
        onConfirm={() => void removeSet()}
        title="删除数据集"
        confirmText="确认删除"
        danger
        busy={deleteSet.isPending}
      >
        将删除数据集「<b className="mono">{delTarget?.name}</b>」及其全部 {delTarget?.item_count ?? 0} 条题目，该操作不可撤销。
      </EvalConfirmDialog>

      {/* ---- 删除题目确认 ---- */}
      <EvalConfirmDialog
        open={!!delItem}
        onClose={() => setDelItem(null)}
        onConfirm={() => void removeItem()}
        title="删除题目"
        confirmText="确认删除"
        danger
        busy={deleteItem.isPending}
      >
        将删除题目「<b>{delItem?.question}</b>」，该操作不可撤销。
      </EvalConfirmDialog>

      {/* ---- 标记无效确认（避免误操作；恢复有效无需确认） ---- */}
      <EvalConfirmDialog
        open={!!invalidItem}
        onClose={() => setInvalidItem(null)}
        onConfirm={() => void confirmInvalid()}
        title="标记无效"
        confirmText="标记无效"
        busy={deleteItem.isPending || addJson.isPending}
      >
        将把题目「<b>{invalidItem?.question}</b>」标记为无效，运行评测时跳过该题；可随时在列表中恢复。
      </EvalConfirmDialog>

      {/* ---- 题目编辑 ---- */}
      <ItemEditDialog
        open={!!itemEdit}
        onClose={() => setItemEdit(null)}
        item={itemEdit ?? undefined}
        onSave={(v) => void saveItem(v)}
        busy={addJson.isPending || deleteItem.isPending}
      />
    </main>
  )
}
