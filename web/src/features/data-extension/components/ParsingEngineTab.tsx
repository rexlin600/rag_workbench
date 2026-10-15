/**
 * 解析引擎 Tab（数据与扩展 · 扩展引擎）：按引擎类型打包展示——
 * 一个类型一张卡片（名称/描述/状态聚合，一行 3 个），点击卡片进入该类型
 * 实例详情（启停/编辑/删除）；远程类型可在详情内注册实例（预选类型）。
 * 内置类型随服务按 loader 注册表自动灌入，仅启停/详情，不可删改。
 */
import { ArrowLeft, ChevronRight, Eye, PlugZap, Power, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  useDeleteParsingEngine,
  useListParsingEngines,
  useListParsingEngineTypes,
  useSetParsingEngineStatus,
} from '@/api/generated/model-management/model-management'
import type { ParsingEngineView } from '@/api/generated/model'
import { confirmDelete, EnabledBadge, OpLink, ToolbarSearch } from '@/components/mgmt-bits'
import { cn } from '@/lib/utils'

const ENGINE_TYPE_LABELS: Record<string, string> = {
  builtin: '内置引擎',
  mineru: 'MinerU',
  paddleocr_vl: 'PaddleOCR-VL',
  opendataloader: 'OpenDataLoader',
  cloud_http: '云解析服务',
}

/** 引擎类型目录条目（/parsing-engines/types，extra 字段透传）。 */
type EngineTypeEntry = {
  type: string
  display_name?: string
  description?: string
  runtime_ready?: boolean
}

type TypeCard = EngineTypeEntry & { instances: ParsingEngineView[] }

/** 全量拉取上限：引擎类型仅数个、实例量级小（内置 16 + 少量远程），一次取齐后客户端分组。 */
const FETCH_ALL_SIZE = 100

function formatExtensions(row: ParsingEngineView): string {
  const exts = (row.supported_formats ?? [])
    .map((f) => String((f as Record<string, unknown>).extension ?? ''))
    .filter(Boolean)
  return exts.length ? exts.map((e) => `.${e}`).join(' ') : '—'
}

/** 实例名词语：内置类型按 loader 注册表逐解析方式建行，远程类型为部署实例。 */
function instanceNoun(type: string): string {
  return type === 'builtin' ? '解析方式' : '实例'
}

export function ParsingEngineTab({
  onOpenDrawer,
}: {
  onOpenDrawer: (editing: ParsingEngineView | null, defaultType?: string) => void
}) {
  const queryClient = useQueryClient()
  const [q, setQ] = useState('')
  const [selectedType, setSelectedType] = useState<string | null>(null)

  const typesQuery = useListParsingEngineTypes()
  const catalog: EngineTypeEntry[] = useMemo(
    () => (Array.isArray(typesQuery.data?.data) ? typesQuery.data.data : []),
    [typesQuery.data],
  )
  const list = useListParsingEngines({ page: 1, size: FETCH_ALL_SIZE })
  const rows = useMemo(() => list.data?.data?.items ?? [], [list.data])

  const del = useDeleteParsingEngine()
  const setEnabled = useSetParsingEngineStatus()

  /* 卡片 = 类型目录 ∪ 实例中出现过的类型（目录缺失/滞后兜底，目录顺序优先） */
  const cards = useMemo<TypeCard[]>(() => {
    const byType = new Map<string, ParsingEngineView[]>()
    for (const r of rows) {
      const arr = byType.get(r.engine_type) ?? []
      arr.push(r)
      byType.set(r.engine_type, arr)
    }
    const seen = new Set<string>()
    const result: TypeCard[] = catalog.map((t) => {
      seen.add(t.type)
      return { ...t, instances: byType.get(t.type) ?? [] }
    })
    for (const [type, instances] of byType) {
      if (!seen.has(type)) {
        result.push({ type, instances, display_name: ENGINE_TYPE_LABELS[type] ?? type })
      }
    }
    return result
  }, [catalog, rows])

  const active = cards.find((c) => c.type === selectedType) ?? null

  const toggle = (r: ParsingEngineView) =>
    setEnabled.mutate(
      { id: r.id, data: { enabled: r.enabled === false } },
      {
        onSuccess: () => {
          toast.success(`已${r.enabled === false ? '启用' : '停用'}：${r.display_name || r.engine_name}`)
          void queryClient.invalidateQueries({ queryKey: ['/api/v1/parsing-engines'] })
        },
      },
    )

  /* ---- 类型详情视图（点击卡片进入）---- */
  if (active) {
    const isBuiltin = active.type === 'builtin'
    const filtered = active.instances.filter((r) =>
      q ? `${r.engine_name} ${r.display_name ?? ''}`.toLowerCase().includes(q.toLowerCase()) : true,
    )
    return (
      <section>
        <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
          <button type="button" className="btn sm" onClick={() => { setSelectedType(null); setQ('') }}>
            <ArrowLeft className="ic ic-sm" />
            返回类型列表
          </button>
          <div className="cell-main" style={{ fontSize: 14, fontWeight: 600 }}>
            {active.display_name || ENGINE_TYPE_LABELS[active.type] || active.type}
          </div>
          <span className="badge neutral">
            {active.instances.length} 个{instanceNoun(active.type)}
          </span>
          <span className="spacer" />
          {active.instances.length ? (
            <ToolbarSearch value={q} onChange={setQ} placeholder="按引擎名筛选" />
          ) : null}
          {!isBuiltin ? (
            <button type="button" className="btn primary" onClick={() => onOpenDrawer(null, active.type)}>
              <Plus className="ic ic-sm" />
              注册{active.display_name || '解析引擎'}实例
            </button>
          ) : null}
        </div>

        {active.runtime_ready === false ? (
          <div className="callout info" style={{ marginTop: 'var(--sp-3)', padding: '8px 12px', fontSize: '12.5px' }}>
            该引擎类型的解析执行接线尚未接入：可先注册并测试可达性，接入后即可在加工管线中选择。
          </div>
        ) : null}

        <div className="table-wrap" style={{ marginTop: 'var(--sp-3)' }}>
          {filtered.length ? (
            <table className="tbl">
              <thead>
                <tr>
                  <th>解析方式 / 实例</th>
                  <th>支持格式 / 地址</th>
                  <th>状态</th>
                  <th style={{ width: 210 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <div className="cell-main">
                        {r.display_name || r.engine_name}
                        {r.is_builtin ? <span className="badge neutral" style={{ marginLeft: 6 }}>内置</span> : null}
                      </div>
                      <div className="cell-sub mono truncate" style={{ maxWidth: 230 }}>{r.engine_name}</div>
                    </td>
                    <td className="mono truncate" style={{ maxWidth: 260 }}>
                      {r.is_builtin ? formatExtensions(r) : r.base_url || '—'}
                    </td>
                    <td>
                      <EnabledBadge on={r.enabled !== false} />
                    </td>
                    <td>
                      <div className="row wrap" style={{ gap: 8 }}>
                        <OpLink
                          title={r.is_builtin ? '详情' : '编辑'}
                          icon={r.is_builtin ? <Eye className="ic ic-sm" /> : <Pencil className="ic ic-sm" />}
                          label={r.is_builtin ? '详情' : '编辑'}
                          onClick={() => onOpenDrawer(r)}
                        />
                        <OpLink
                          title={r.enabled === false ? '启用' : '停用'}
                          icon={<Power className="ic ic-sm" />}
                          label={r.enabled === false ? '启用' : '停用'}
                          disabled={setEnabled.isPending}
                          onClick={() => toggle(r)}
                        />
                        {r.is_builtin ? null : (
                          <OpLink
                            danger
                            title="删除"
                            icon={<Trash2 className="ic ic-sm" />}
                            label="删除"
                            onClick={() => {
                              if (!confirmDelete(r.engine_name)) return
                              del.mutate({ id: r.id }, {
                                onSuccess: () => {
                                  toast.success(`已删除：${r.engine_name}`)
                                  void queryClient.invalidateQueries({ queryKey: ['/api/v1/parsing-engines'] })
                                },
                              })
                            }}
                          />
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="empty">
              <div className="e-ic">
                <Search className="ic" />
              </div>
              {active.instances.length ? (
                <>
                  <div className="e-t">无匹配的引擎实例</div>
                  <p>换个关键词试试。</p>
                </>
              ) : (
                <>
                  <div className="e-t">尚未注册实例</div>
                  <p>该类型支持多套部署（同类型实例名唯一），注册并测试连通后即可在加工管线中选择。</p>
                  {!isBuiltin ? (
                    <button type="button" className="btn primary" onClick={() => onOpenDrawer(null, active.type)}>
                      <Plus className="ic ic-sm" />
                      注册{active.display_name || '解析引擎'}实例
                    </button>
                  ) : null}
                </>
              )}
            </div>
          )}
        </div>
      </section>
    )
  }

  /* ---- 类型卡片视图（默认）：一个类型一张卡片，一行 3 个 ---- */
  return (
    <section>
      <div className="toolbar" style={{ marginTop: 'var(--sp-4)' }}>
        <span className="muted" style={{ fontSize: 12.5 }}>按类型打包展示，点击卡片查看该类型实例详情</span>
        <span className="spacer" />
        <button type="button" className="btn primary" onClick={() => onOpenDrawer(null)}>
          <Plus className="ic ic-sm" />
          注册解析引擎
        </button>
      </div>

      <div className="pe-grid" style={{ marginTop: 'var(--sp-4)' }}>
        {cards.map((c) => {
          const total = c.instances.length
          const enabled = c.instances.filter((r) => r.enabled !== false).length
          return (
            <button
              key={c.type}
              type="button"
              className={cn('pe-card', total === 0 && 'unset')}
              onClick={() => setSelectedType(c.type)}
            >
              <div className="row" style={{ alignItems: 'center', gap: 8 }}>
                <span className="name">{c.display_name || ENGINE_TYPE_LABELS[c.type] || c.type}</span>
                {c.type === 'builtin' ? <span className="badge neutral">内置</span> : null}
                <span className="spacer" />
                <ChevronRight className="ic ic-sm" style={{ color: 'var(--muted-fg)' }} />
              </div>
              <p className="desc">{c.description || '—'}</p>
              <div className="status">
                {total === 0 ? (
                  <span className="badge neutral">未注册</span>
                ) : enabled === 0 ? (
                  <EnabledBadge on={false} />
                ) : enabled === total ? (
                  <EnabledBadge on={true} />
                ) : (
                  <span className="badge warn">
                    <span className="dot" />
                    部分停用
                  </span>
                )}
                <span>
                  {total === 0
                    ? '尚未注册实例'
                    : enabled === total
                      ? `全部启用 · ${total} 个${instanceNoun(c.type)}`
                      : `${enabled}/${total} 启用`}
                </span>
              </div>
            </button>
          )
        })}
      </div>

      {cards.length === 0 ? (
        <div className="table-wrap">
          <div className="empty">
            <div className="e-ic">
              <PlugZap className="ic" />
            </div>
            <div className="e-t">暂无解析引擎</div>
            <p>内置解析方式随服务注册；也可注册 MinerU / PaddleOCR-VL 等远程引擎。</p>
          </div>
        </div>
      ) : null}
    </section>
  )
}
