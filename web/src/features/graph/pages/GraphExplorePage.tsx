import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Braces, Download, Moon, MoreHorizontal, Network, RefreshCw, Settings2, Sun, Maximize2 } from 'lucide-react'
import { toast } from 'sonner'
import {
  getGetGraphEntityQueryKey,
  getGetGraphSubgraphQueryKey,
  getListGraphEntitiesQueryKey,
  useDeleteGraphEntity,
  useDeleteGraphRelation,
  useGetGraphEntity,
  useGetGraphStatus,
  createGraphVocabularyType,
  getListGraphVocabularyQueryKey,
  useGetGraphSubgraph,
  useListGraphEntities,
  useListGraphVocabulary,
  useMergeGraphEntities,
  useUpdateGraphEntity,
} from '@/api/generated/graph/graph'
import type { GetGraphSubgraphParams } from '@/api/generated/model'
import type { GraphEntity, GraphRelation, GraphSubgraph } from '@/api/generated/model'
import { G6Graph } from '@/features/graph/components/G6Graph'
import type { G6GraphApi } from '@/features/graph/components/G6Graph'
import { GraphFilterPanel } from '@/features/graph/components/GraphFilterPanel'
import { GraphEntityDetail } from '@/features/graph/components/GraphEntityDetail'
import { GraphSchemaDrawer } from '@/features/graph/components/GraphSchemaDrawer'
import { GraphConfirmDialog } from '@/features/graph/components/GraphConfirmDialog'
import {
  buildGraphML,
  downloadBlob,
  styleForType,
} from '@/features/graph/graphStyle'
import type { TypeStyle } from '@/features/graph/graphStyle'
import { useTheme } from '@/app/layout/ThemeProvider'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { formatNumber } from '@/lib/format'
import '@/features/graph/graph-explore.css'

/** 一次邻域展开的最大节点数（后端确定性采样上限）。 */
const MAX_NODES = 200

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return debounced
}

export interface GraphExploreViewProps {
  collection?: string
  libraryName?: string
  embedded?: boolean
  onSwitchToBuild?: () => void
}

export function GraphExploreView({
  collection: collectionProp,
  libraryName: libraryNameProp,
  embedded = false,
  onSwitchToBuild,
}: GraphExploreViewProps = {}) {
  const { libraryId } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { theme, toggle } = useTheme()

  const collection = collectionProp ?? libraryId ?? searchParams.get('collection') ?? undefined
  const schemaMode = Boolean(libraryId)

  // ---- 页面状态 ----
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focusId, setFocusId] = useState<string | null>(null)
  const [hoverEdgeId, setHoverEdgeId] = useState<string | null>(null)
  const [subgraphRequest, setSubgraphRequest] = useState<GetGraphSubgraphParams | null>({})
  const [graphData, setGraphData] = useState<{ entities: GraphEntity[]; relations: GraphRelation[] }>({
    entities: [],
    relations: [],
  })
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set())
  const [relationFilter, setRelationFilter] = useState('')
  const [degMin, setDegMin] = useState('1')
  const [degMax, setDegMax] = useState('50')
  const [searchInput, setSearchInput] = useState('')
  const [schemaOpen, setSchemaOpen] = useState(schemaMode)
  const [starred, setStarred] = useState<Set<string>>(new Set())
  const [confirmDeleteEntity, setConfirmDeleteEntity] = useState(false)
  const [confirmDeleteRelation, setConfirmDeleteRelation] = useState<GraphRelation | null>(null)
  const apiRef = useRef<G6GraphApi | null>(null)

  // ---- 查询（唯一数据来源：generated hooks） ----
  const statusQ = useGetGraphStatus(collection ? { collection } : undefined)
  const ready = statusQ.data?.data.ready ?? false
  const libraryName = libraryNameProp || statusQ.data?.data.collection || collection || '默认图谱'
  const vocabQ = useListGraphVocabulary()
  const subgraphQ = useGetGraphSubgraph(
    subgraphRequest ? ({ ...subgraphRequest, ...(collection ? { graph_id: collection } : {}) } as any) : undefined,
    {
      query: { enabled: subgraphRequest !== null && ready },
    },
  )
  const trimmedQ = searchInput.trim()
  const debouncedQ = useDebounced(trimmedQ, 300)
  const searchQ = useListGraphEntities(
    debouncedQ ? { q: debouncedQ, page: 1, size: 20, ...(collection ? { graph_id: collection } : {}) } : undefined,
    {
      query: { enabled: debouncedQ.length > 0 },
    },
  )
  const detailQ = useGetGraphEntity(selectedId ?? '', { query: { enabled: Boolean(selectedId) } })

  // ---- 变更（纠偏编辑 / 合并 / 删除实体 / 删除关系） ----
  const invalidateGraph = useCallback(() => {
    void qc.invalidateQueries({ queryKey: getGetGraphSubgraphQueryKey() })
    void qc.invalidateQueries({ queryKey: getListGraphEntitiesQueryKey() })
  }, [qc])

  const updateMut = useUpdateGraphEntity()
  const mergeMut = useMergeGraphEntities()
  const deleteEntityMut = useDeleteGraphEntity()
  const deleteRelationMut = useDeleteGraphRelation()

  // ---- 子图累积（邻域展开增量合并，按 id 去重） ----
  const seenResponses = useRef(new WeakSet<object>())
  const knownIds = useRef(new Set<string>())
  useEffect(() => {
    const resp = subgraphQ.data
    if (!resp || seenResponses.current.has(resp)) return
    seenResponses.current.add(resp)
    const sub: GraphSubgraph = resp.data
    if (!sub || (!sub.entities?.length && !sub.relations?.length)) return
    const newEntities = (sub.entities || []).filter((e) => !knownIds.current.has(e.id))
    setGraphData((prev) => {
      const entityMap = new Map(prev.entities.map((e) => [e.id, e]))
      for (const e of sub.entities) entityMap.set(e.id, e)
      const edgeMap = new Map(prev.relations.map((r) => [r.id, r]))
      for (const r of sub.relations) edgeMap.set(r.id, r)
      return { entities: [...entityMap.values()], relations: [...edgeMap.values()] }
    })
    for (const e of sub.entities) knownIds.current.add(e.id)
    if (subgraphRequest?.entity_id && newEntities.length > 0) {
      toast.success(`已展开 ${newEntities.length} 个一度邻居 · 关联边高亮`)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subgraphQ.data])

  // ---- 派生 ----
  const degreeMap = useMemo(() => {
    const deg = new Map<string, number>()
    for (const r of graphData.relations) {
      deg.set(r.from_entity_id, (deg.get(r.from_entity_id) ?? 0) + 1)
      deg.set(r.to_entity_id, (deg.get(r.to_entity_id) ?? 0) + 1)
    }
    for (const e of graphData.entities) if (!deg.has(e.id)) deg.set(e.id, 0)
    return deg
  }, [graphData])

  const vocabItems = useMemo(() => vocabQ.data?.data ?? [], [vocabQ.data])

  // ── 类型样式（契约 R2 P1-10）：读词表 display_config 后端字段，默认色兜底 ──
  const typeStyles = useMemo(() => {
    const map: Record<string, TypeStyle> = {}
    for (const it of vocabItems) {
      const cfg = it.display_config
      if (cfg && cfg.color && (cfg.shape === 'circle' || cfg.shape === 'rect')) {
        map[it.label] = { color: cfg.color, shape: cfg.shape }
      }
    }
    return map
  }, [vocabItems])

  const orderedTypes = useMemo(() => {
    const set = new Set<string>()
    for (const it of vocabItems) if (it.kind === 'entity' && it.enabled) set.add(it.label)
    for (const e of graphData.entities) set.add(e.type)
    for (const k of Object.keys(typeStyles)) set.add(k)
    return [...set]
  }, [vocabItems, graphData, typeStyles])

  const resolvedStyle = useCallback(
    (label: string): TypeStyle => styleForType(typeStyles, orderedTypes, label),
    [typeStyles, orderedTypes],
  )

  const drawerTypeStyles = useMemo(
    () => Object.fromEntries(orderedTypes.map((l) => [l, resolvedStyle(l)])),
    [orderedTypes, resolvedStyle],
  )

  const typeRows = useMemo(() => {
    const counts = new Map<string, number>()
    for (const e of graphData.entities) counts.set(e.type, (counts.get(e.type) ?? 0) + 1)
    return orderedTypes.map((label) => {
      const style = resolvedStyle(label)
      return {
        label,
        color: style.color,
        shape: style.shape,
        count: counts.get(label) ?? 0,
        checked: !hiddenTypes.has(label),
      }
    })
  }, [orderedTypes, graphData, hiddenTypes, resolvedStyle])

  const relationTypes = useMemo(() => {
    const set = new Set<string>()
    for (const it of vocabItems) if (it.kind === 'relation' && it.enabled) set.add(it.label)
    for (const r of graphData.relations) set.add(r.type)
    return [...set].sort((a, b) => a.localeCompare(b, 'zh-CN'))
  }, [vocabItems, graphData])

  const minDeg = Number.parseInt(degMin, 10)
  const maxDeg = Number.parseInt(degMax, 10)
  const degLo = Number.isNaN(minDeg) ? 0 : Math.max(minDeg, 0)
  const degHi = Number.isNaN(maxDeg) ? Number.MAX_SAFE_INTEGER : maxDeg

  const nodeDim = useMemo(() => {
    const dim = new Set<string>()
    for (const e of graphData.entities) {
      const deg = degreeMap.get(e.id) ?? 0
      if (hiddenTypes.has(e.type) || deg < degLo || deg > degHi) dim.add(e.id)
    }
    return dim
  }, [graphData, degreeMap, hiddenTypes, degLo, degHi])

  const g6Nodes = useMemo(
    () =>
      graphData.entities.map((e) => {
        const style = resolvedStyle(e.type)
        return {
          id: e.id,
          label: e.name,
          type: e.type,
          color: style.color,
          shape: style.shape,
          degree: degreeMap.get(e.id) ?? 0,
        }
      }),
    [graphData, degreeMap, resolvedStyle],
  )

  const nodeIdSet = useMemo(() => new Set(graphData.entities.map((e) => e.id)), [graphData])
  const g6Edges = useMemo(
    () =>
      graphData.relations
        .filter((r) => nodeIdSet.has(r.from_entity_id) && nodeIdSet.has(r.to_entity_id))
        .map((r) => ({ id: r.id, source: r.from_entity_id, target: r.to_entity_id, label: r.type })),
    [graphData.relations, nodeIdSet],
  )
  const g6EdgeIds = useMemo(() => new Set(g6Edges.map((e) => e.id)), [g6Edges])

  const dimmedEdgeIds = useMemo(() => {
    const dim: string[] = []
    for (const e of g6Edges) {
      if (relationFilter && e.label !== relationFilter) dim.push(e.id)
      else if (nodeDim.has(e.source) || nodeDim.has(e.target)) dim.push(e.id)
    }
    return dim
  }, [g6Edges, relationFilter, nodeDim])

  const highlightEdgeIds = useMemo(() => {
    const ids = selectedId ? g6Edges.filter((e) => e.source === selectedId || e.target === selectedId).map((e) => e.id) : []
    if (hoverEdgeId && g6EdgeIds.has(hoverEdgeId) && !ids.includes(hoverEdgeId)) ids.push(hoverEdgeId)
    return ids
  }, [g6Edges, selectedId, hoverEdgeId, g6EdgeIds])

  const matchedNodeIds = useMemo(() => {
    const q = trimmedQ.toLowerCase()
    if (!q) return []
    return graphData.entities
      .filter((e) => e.name.toLowerCase().includes(q) || e.aliases.some((a) => a.toLowerCase().includes(q)))
      .map((e) => e.id)
  }, [trimmedQ, graphData])

  // 详情（优先接口实时数据，回退画布累积副本）
  const selectedEntity = detailQ.data?.data ?? graphData.entities.find((e) => e.id === selectedId) ?? null
  const entityName = useCallback((id: string) => graphData.entities.find((e) => e.id === id)?.name ?? id, [graphData])

  const relationRows = useMemo(() => {
    if (!selectedId) return []
    return graphData.relations
      .filter((r) => r.from_entity_id === selectedId || r.to_entity_id === selectedId)
      .map((r) =>
        r.from_entity_id === selectedId
          ? { relation: r, dir: '→' as const, otherId: r.to_entity_id, otherName: r.to_name ?? entityName(r.to_entity_id) }
          : { relation: r, dir: '←' as const, otherId: r.from_entity_id, otherName: r.from_name ?? entityName(r.from_entity_id) },
      )
  }, [selectedId, graphData.relations, entityName])

  // 首个样本到达后自动选中度数最大节点（对齐原型：默认聚焦中心节点）
  const autoSelected = useRef(false)
  useEffect(() => {
    if (selectedId || autoSelected.current || graphData.entities.length === 0) return
    autoSelected.current = true
    const top = [...graphData.entities].sort((a, b) => (degreeMap.get(b.id) ?? 0) - (degreeMap.get(a.id) ?? 0))[0]
    if (top) setSelectedId(top.id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphData])

  // ---- 交互 ----
  const expandNode = useCallback((id: string) => {
    if (!id) return
    setSubgraphRequest({ entity_id: id, hops: 1 })
  }, [])

  const locateEntity = useCallback(
    (entity: GraphEntity) => {
      setSelectedId(entity.id)
      setFocusId(entity.id)
      if (!knownIds.current.has(entity.id)) expandNode(entity.id)
    },
    [expandNode],
  )

  const onSearchEnter = useCallback(() => {
    if (!trimmedQ) {
      toast.error('请先输入搜索词')
      return
    }
    const results = searchQ.data?.data.items ?? []
    const local = matchedNodeIds.length ? graphData.entities.find((e) => e.id === matchedNodeIds[0]) : undefined
    const first = results[0] ?? local
    if (!first) {
      toast.error('未找到匹配实体')
      return
    }
    locateEntity(first)
    toast.success(`已定位：${first.name}`)
  }, [trimmedQ, searchQ.data, matchedNodeIds, graphData.entities, locateEntity])

  const toggleType = useCallback((label: string, checked: boolean) => {
    setHiddenTypes((prev) => {
      const next = new Set(prev)
      if (checked) next.delete(label)
      else next.add(label)
      return next
    })
    toast.success(`已${checked ? '显示' : '隐藏'}「${label}」类型实体`)
  }, [])

  // 应用样式：display_config 经词表 upsert 持久化到后端（跨设备一致），词表 invalidate 后图例随 display_config 重算
  const applyStyles = useCallback(
    (draft: Record<string, TypeStyle>) => {
      const items = vocabItems
      const jobs: Promise<unknown>[] = []
      for (const label of Object.keys(draft)) {
        const d = draft[label]
        const item = items.find((it) => it.label === label)
        const cur = item?.display_config
        // 与后端现状一致的项跳过，减少无谓写入
        if (cur && cur.color === d.color && cur.shape === d.shape) continue
        jobs.push(
          createGraphVocabularyType({
            kind: item?.kind ?? 'entity',
            label,
            collection_name: item?.collection_name ?? collection ?? '',
            description: item?.description ?? null,
            origin: item?.origin ?? 'manual',
            enabled: item?.enabled ?? true,
            display_config: { color: d.color, shape: d.shape },
          }),
        )
      }
      if (jobs.length === 0) {
        toast.success('Schema 已应用 · 类型样式已更新，图例与说明已同步')
        return
      }
      Promise.all(jobs)
        .then(() => {
          void qc.invalidateQueries({ queryKey: getListGraphVocabularyQueryKey() })
          toast.success('Schema 已应用 · 类型颜色/形状已保存到词表')
        })
        .catch(() => toast.error('类型样式保存失败，请重试'))
    },
    [vocabItems, orderedTypes, collection, qc],
  )

  const exportPNG = useCallback(async () => {
    const dataUrl = await apiRef.current?.exportPNG()
    if (!dataUrl) {
      toast.error('画布导出失败')
      return
    }
    downloadBlob(`graph-${libraryName}.png`, dataUrlToBlob(dataUrl))
    toast.success(`已导出画布 PNG → graph-${libraryName}.png`)
  }, [libraryName])

  const exportGraphML = useCallback(() => {
    const xml = buildGraphML(
      libraryName,
      g6Nodes.map((n) => ({ id: n.id, label: n.label, type: n.type, shape: n.shape, degree: n.degree })),
      g6Edges,
    )
    downloadBlob(`graph-${libraryName}.graphml`, new Blob([xml], { type: 'application/xml;charset=utf-8' }))
    toast.success(`已导出 GraphML · graph-${libraryName}.graphml`)
  }, [libraryName, g6Nodes, g6Edges])

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) {
      void document.exitFullscreen()
      return
    }
    if (document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(() => toast.error('当前环境不支持全屏'))
    } else {
      toast.error('当前环境不支持全屏')
    }
  }, [])

  const toggleStar = useCallback(() => {
    if (!selectedEntity) return
    const was = starred.has(selectedEntity.id)
    setStarred((prev) => {
      const next = new Set(prev)
      if (was) next.delete(selectedEntity.id)
      else next.add(selectedEntity.id)
      return next
    })
    toast.success(
      was
        ? `已取消收藏实体：${selectedEntity.name}`
        : `已收藏实体：${selectedEntity.name} · 出现于 ${selectedEntity.sources.length} 个分块`,
    )
  }, [selectedEntity, starred])

  const askFromEntity = useCallback(() => {
    if (!selectedEntity) return
    const q = `请以实体「${selectedEntity.name}」为起点：`
    toast.success(`已带入实体「${selectedEntity.name}」为提问起点 · 正在跳转问答`)
    navigate({ pathname: '/workbench/chat', search: `?q=${encodeURIComponent(q)}` })
  }, [selectedEntity, navigate])

  const editSave = useCallback(
    (form: { name: string; type: string; aliases: string; description: string }) => {
      if (!selectedEntity) return
      const id = selectedEntity.id
      updateMut.mutate(
        {
          id,
          data: {
            name: form.name,
            type: form.type,
            aliases: form.aliases.split(/[·,，]/).map((s) => s.trim()).filter(Boolean),
            description: form.description,
          },
        },
        {
          onSuccess: () => {
            toast.success('实体已纠偏更新')
            void qc.invalidateQueries({ queryKey: getGetGraphEntityQueryKey(id) })
            invalidateGraph()
          },
        },
      )
    },
    [selectedEntity, updateMut, qc, invalidateGraph],
  )

  const mergeEntity = useCallback(
    (mergedEntityId: string) => {
      if (!selectedEntity) return
      mergeMut.mutate(
        { id: selectedEntity.id, data: { merged_entity_id: mergedEntityId } },
        {
          onSuccess: (resp) => {
            toast.success(`已合并：${resp.data.merged} → ${resp.data.survivor.name}`)
            knownIds.current.delete(mergedEntityId)
            setGraphData((prev) => ({
              entities: prev.entities
                .filter((e) => e.id !== mergedEntityId)
                .map((e) => (e.id === resp.data.survivor.id ? resp.data.survivor : e)),
              relations: prev.relations,
            }))
            invalidateGraph()
          },
        },
      )
    },
    [selectedEntity, mergeMut, invalidateGraph],
  )

  const deleteEntity = useCallback(() => {
    if (!selectedEntity) return
    const id = selectedEntity.id
    const name = selectedEntity.name
    deleteEntityMut.mutate(
      { id },
      {
        onSuccess: () => {
          toast.success(`已删除实体：${name}`)
          knownIds.current.delete(id)
          setGraphData((prev) => ({
            entities: prev.entities.filter((e) => e.id !== id),
            relations: prev.relations.filter((r) => r.from_entity_id !== id && r.to_entity_id !== id),
          }))
          setSelectedId(null)
          invalidateGraph()
        },
      },
    )
  }, [selectedEntity, deleteEntityMut, invalidateGraph])

  const deleteRelation = useCallback(
    (relation: GraphRelation) => {
      deleteRelationMut.mutate(
        { id: relation.id },
        {
          onSuccess: () => {
            toast.success(`已删除关系：${relation.type}`)
            setGraphData((prev) => ({ ...prev, relations: prev.relations.filter((r) => r.id !== relation.id) }))
            invalidateGraph()
          },
        },
      )
    },
    [deleteRelationMut, invalidateGraph],
  )

  // ---- 视图态 ----
  const statusPending = statusQ.isPending
  const showEmpty = !statusPending && !ready

  const toolbarActions = (
    <div className="actions" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
      <button
        type="button"
        className="btn"
        onClick={() => {
          setSchemaOpen(true)
          if (collection) navigate(`/graph/schema/${encodeURIComponent(collection)}`, { replace: true })
        }}
      >
        <Braces className="ic ic-sm" aria-hidden />
        Schema 管理
      </button>
      <button
        type="button"
        className="btn"
        onClick={() => {
          apiRef.current?.reLayout()
          toast.success('力导布局已刷新')
        }}
      >
        <RefreshCw className="ic ic-sm" aria-hidden />
        刷新布局
      </button>
      <button type="button" className="btn" onClick={() => void exportPNG()}>
        <Download className="ic ic-sm" aria-hidden />
        导出
      </button>
      {/* R2-D: 下拉轮子换 shadcn DropdownMenu */}
      <DropdownMenu>
        <DropdownMenuTrigger className="btn icon" title="更多" aria-label="更多操作">
          <MoreHorizontal className="ic" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="menu min-w-[10rem]">
          <DropdownMenuItem className="item cursor-pointer" onSelect={exportGraphML}>
            <Braces className="ic ic-sm" aria-hidden />
            导出 GraphML
          </DropdownMenuItem>
          <DropdownMenuItem className="item cursor-pointer" onSelect={toggleFullscreen}>
            <Maximize2 className="ic ic-sm" aria-hidden />
            全屏画布
          </DropdownMenuItem>
          <DropdownMenuSeparator className="sep" />
          <DropdownMenuItem
            className="item cursor-pointer"
            onSelect={() => {
              try {
                localStorage.setItem('grwb-graph-layout', 'force-2x')
              } catch {
                /* 隐私模式忽略 */
              }
              toast.success('布局偏好已保存：力导 · 下次进入自动应用')
            }}
          >
            <Settings2 className="ic ic-sm" aria-hidden />
            默认布局设置
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {!embedded && (
        <button
          type="button"
          className="btn ghost icon"
          onClick={toggle}
          title="切换 Light / Dark"
          aria-label="切换 Light / Dark"
        >
          {theme === 'dark' ? <Sun className="ic" aria-hidden /> : <Moon className="ic" aria-hidden />}
        </button>
      )}
    </div>
  )

  const contentBody = (
    <>
      {statusPending ? (
        <div style={{ padding: 24 }}>
          <div className="skeleton" style={{ height: embedded ? 'calc(100vh - 280px)' : 'calc(100vh - 120px)', minHeight: 480 }} />
        </div>
      ) : showEmpty ? (
        <div className="empty" style={{ minHeight: 420, height: embedded ? 'calc(100vh - 280px)' : 'calc(100vh - 53px)' }}>
          <div className="e-ic">
            <Network className="ic ic-lg" aria-hidden />
          </div>
          <div className="e-t">{libraryName} 尚未构建图谱</div>
          <p>
            {embedded
              ? '当前知识库尚未生成实体与拓扑关系网络。可前往「图谱构建」页签对入库文档发起抽取。'
              : '先在知识库完成文档解析与图谱构建，再回到这里探索实体与关系网络。'}
          </p>
          {embedded && onSwitchToBuild ? (
            <button type="button" className="btn primary" onClick={onSwitchToBuild}>
              前往图谱构建
            </button>
          ) : (
            <Link className="btn primary" to="/pipeline/libraries">
              前往知识库
            </Link>
          )}
        </div>
      ) : (
        <div
          className="tri-g"
          style={
            embedded
              ? {
                  height: 'calc(100vh - 275px)',
                  minHeight: 620,
                  border: '1px solid var(--border)',
                  borderRadius: 'var(--radius)',
                  overflow: 'hidden',
                }
              : undefined
          }
        >
          <GraphFilterPanel
            searchValue={searchInput}
            onSearchChange={setSearchInput}
            onSearchEnter={onSearchEnter}
            searchLoading={searchQ.isFetching}
            searchResults={searchQ.data?.data.items ?? []}
            onPickResult={locateEntity}
            typeRows={typeRows}
            onToggleType={toggleType}
            relationTypes={relationTypes}
            relationFilter={relationFilter}
            onRelationFilter={setRelationFilter}
            degMin={degMin}
            degMax={degMax}
            onDegMin={setDegMin}
            onDegMax={setDegMax}
          />

          <div className="canvas-wrap">
            <div className="card hud">
              <span className="num">
                节点 {formatNumber(statusQ.data?.data.entity_count ?? graphData.entities.length, 0)} · 边{' '}
                {formatNumber(statusQ.data?.data.relation_count ?? graphData.relations.length, 0)} · 渲染{' '}
                {graphData.entities.length}（采样 ≤{MAX_NODES}）
              </span>
              <span className="muted">点击实体查看详情 · 双击展开邻居 · 滚轮缩放 · 拖拽平移</span>
              {subgraphQ.isFetching ? <span className="muted">子图加载中…</span> : null}
            </div>
            <G6Graph
              nodes={g6Nodes}
              edges={g6Edges}
              onNodeClick={setSelectedId}
              onExpand={expandNode}
              selectedId={selectedId}
              dimmedNodeIds={[...nodeDim]}
              dimmedEdgeIds={dimmedEdgeIds}
              highlightEdgeIds={highlightEdgeIds}
              matchedNodeIds={matchedNodeIds}
              focusId={focusId}
              onApiReady={(api) => {
                apiRef.current = api
              }}
            />
          </div>

          <GraphEntityDetail
            entity={selectedEntity}
            updatedAt={detailQ.dataUpdatedAt ? new Date(detailQ.dataUpdatedAt).toISOString() : null}
            relationRows={relationRows}
            starred={selectedEntity ? starred.has(selectedEntity.id) : false}
            onToggleStar={toggleStar}
            onExpand={() => selectedId && expandNode(selectedId)}
            onAskFromEntity={askFromEntity}
            onSelectOther={(id) => {
              setSelectedId(id)
              if (!knownIds.current.has(id)) expandNode(id)
            }}
            onRelHover={setHoverEdgeId}
            onEditSave={editSave}
            editing={updateMut.isPending}
            onMerge={mergeEntity}
            onDelete={() => setConfirmDeleteEntity(true)}
            onDeleteRelation={setConfirmDeleteRelation}
          />
        </div>
      )}
    </>
  )

  const overlays = (
    <>
      <GraphSchemaDrawer
        open={schemaOpen}
        onClose={() => setSchemaOpen(false)}
        collection={collection}
        libraryName={libraryName}
        typeStyles={drawerTypeStyles}
        onApplyStyles={applyStyles}
      />

      <GraphConfirmDialog
        open={confirmDeleteEntity}
        title="删除实体"
        message={`确定删除实体「${selectedEntity?.name ?? ''}」？其关联关系将一并移除，来源分块不受影响。`}
        onConfirm={deleteEntity}
        onClose={() => setConfirmDeleteEntity(false)}
      />
      <GraphConfirmDialog
        open={confirmDeleteRelation !== null}
        title="删除关系"
        message={`确定删除关系「${confirmDeleteRelation?.type ?? ''}」（${confirmDeleteRelation ? entityName(confirmDeleteRelation.from_entity_id) : ''} → ${confirmDeleteRelation ? entityName(confirmDeleteRelation.to_entity_id) : ''}）？`}
        onConfirm={() => {
          if (confirmDeleteRelation) deleteRelation(confirmDeleteRelation)
        }}
        onClose={() => setConfirmDeleteRelation(null)}
      />
    </>
  )

  if (embedded) {
    return (
      <div className="kb-graph-explore-tab" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>图谱探索</h2>
              {ready ? (
                <span className="status ok" style={{ fontSize: 11.5, padding: '1px 7px' }}>
                  图谱已就绪
                </span>
              ) : (
                <span className="status" style={{ fontSize: 11.5, padding: '1px 7px' }}>
                  未就绪
                </span>
              )}
            </div>
            <p className="sub" style={{ marginTop: 4, fontSize: 12.5 }}>
              基于当前知识库「{libraryName}」的领域实体与拓扑网络交互探索；支持节点下钻、关系高亮与实体纠偏。
            </p>
          </div>
          {toolbarActions}
        </div>
        {contentBody}
        {overlays}
      </div>
    )
  }

  return (
    <div className="app-page">
      <header className="page-head">
        <div className="spread">
          <div>
            <div className="breadcrumb">
              <span>工作台</span>
              <span>/</span>
              图谱探索<span>/</span>
              <b style={{ color: 'var(--foreground)' }}>{libraryName}</b>
            </div>
            <h1>图谱探索</h1>
            <div className="muted" style={{ fontSize: 12.5, marginTop: 2 }}>
              {libraryName}
            </div>
          </div>
          {toolbarActions}
        </div>
      </header>

      <main className="content flush">
        {contentBody}
      </main>

      {overlays}
    </div>
  )
}

export function Component() {
  return <GraphExploreView />
}

/** dataURL → Blob（导出 PNG 用）。 */
function dataUrlToBlob(dataUrl: string): Blob {
  const [head, body] = dataUrl.split(',')
  const mime = /:(.*?);/.exec(head)?.[1] ?? 'image/png'
  const bin = atob(body)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  return new Blob([bytes], { type: mime })
}
