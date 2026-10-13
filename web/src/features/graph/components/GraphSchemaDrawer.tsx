// R2-D: 已迁移 shadcn 标准件
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Braces, Check, GitFork, Info, Network, Pencil, Plus, Trash2, X } from 'lucide-react'
import { toast } from 'sonner'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  getListGraphVocabularyQueryKey,
  useCreateGraphVocabularyType,
  useDeleteGraphVocabularyType,
  useGetGraphVocabularyDefaults,
  useListGraphVocabulary,
  useSetGraphVocabularyTypeStatus,
} from '@/api/generated/graph/graph'
import type { GraphVocabularyItem } from '@/api/generated/model'
import type { TypeStyle } from '@/features/graph/graphStyle'
import { GraphConfirmDialog } from '@/features/graph/components/GraphConfirmDialog'

/** Schema 管理抽屉（/graph/schema/:libraryId 态默认展开）：词表实体/关系类型 CRUD、observed→promoted、颜色/形状配置。 */

interface GraphSchemaDrawerProps {
  open: boolean
  onClose: () => void
  collection?: string
  libraryName: string
  typeStyles: Record<string, TypeStyle>
  onApplyStyles: (styles: Record<string, TypeStyle>) => void
}

function statusPillClass(item: GraphVocabularyItem): string {
  if (item.status === 'promoted') return 'pill custom'
  return 'pill gray'
}

export function GraphSchemaDrawer({ open, onClose, collection, libraryName, typeStyles, onApplyStyles }: GraphSchemaDrawerProps) {
  const qc = useQueryClient()
  const vocabQ = useListGraphVocabulary()
  const defaultsQ = useGetGraphVocabularyDefaults()
  const createMut = useCreateGraphVocabularyType()
  const deleteMut = useDeleteGraphVocabularyType()
  const statusMut = useSetGraphVocabularyTypeStatus()

  const [draft, setDraft] = useState<Record<string, TypeStyle>>(typeStyles)
  const [adding, setAdding] = useState<'entity' | 'relation' | null>(null)
  const [addLabel, setAddLabel] = useState('')
  const [renaming, setRenaming] = useState<{ item: GraphVocabularyItem; label: string } | null>(null)
  const [confirmDel, setConfirmDel] = useState<GraphVocabularyItem | null>(null)
  const [initializing, setInitializing] = useState(false)

  useEffect(() => {
    if (open) setDraft(typeStyles)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 打开时同步最新已应用配置
  }, [open])

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: getListGraphVocabularyQueryKey() })
  }

  const items = (vocabQ.data?.data ?? []).filter((it) => !collection || !it.collection_name || it.collection_name === collection)
  const entityItems = items.filter((it) => it.kind === 'entity')
  const relationItems = items.filter((it) => it.kind === 'relation')
  const defaults = defaultsQ.data?.data ?? []

  const styleOf = (label: string): TypeStyle =>
    draft[label] ?? { color: 'var(--muted-fg)', shape: 'circle' }

  const setDraftStyle = (label: string, patch: Partial<TypeStyle>) => {
    setDraft((d) => ({ ...d, [label]: { ...styleOf(label), ...patch } }))
  }

  const handleAdd = (kind: 'entity' | 'relation') => {
    const label = addLabel.trim()
    if (!label) return
    createMut.mutate(
      { data: { kind, label, collection_name: collection ?? '', enabled: true, origin: 'manual' } },
      {
        onSuccess: () => {
          toast.success(`已新增${kind === 'entity' ? '实体' : '关系'}类型「${label}」`)
          setAdding(null)
          setAddLabel('')
          invalidate()
        },
      },
    )
  }

  const handleRename = () => {
    if (!renaming) return
    const { item, label } = renaming
    const next = label.trim()
    if (!next || next === item.label) {
      setRenaming(null)
      return
    }
    // upsert 以 (collection, kind, label) 为键：改名 = 新建 + 删旧
    createMut.mutate(
      {
        data: {
          kind: item.kind,
          label: next,
          collection_name: item.collection_name ?? collection ?? '',
          description: item.description ?? null,
          enabled: item.enabled,
        },
      },
      {
        onSuccess: () => {
          if (item.id != null) {
            deleteMut.mutate({ typeId: item.id }, { onSuccess: invalidate })
          } else {
            invalidate()
          }
          toast.success(`类型已重命名：「${item.label}」→「${next}」`)
          setRenaming(null)
        },
      },
    )
  }

  const handleDelete = (item: GraphVocabularyItem) => {
    if (item.id == null) {
      toast.info('该词条来自全局预设，无独立 ID，未删除')
      setConfirmDel(null)
      return
    }
    deleteMut.mutate(
      { typeId: item.id },
      {
        onSuccess: () => {
          toast.success(`已删除类型「${item.label}」`)
          invalidate()
        },
      },
    )
    setConfirmDel(null)
  }

  const handleToggle = (item: GraphVocabularyItem, on: boolean) => {
    if (on) {
      if (item.id == null) {
        toast.info('该词条无独立 ID，无法提升')
        return
      }
      if (item.status === 'observed') {
        statusMut.mutate(
          { typeId: item.id, data: { status: 'promoted' } },
          {
            onSuccess: () => {
              toast.success(`已提升「${item.label}」：observed → promoted`)
              invalidate()
            },
          },
        )
      } else {
        toast.success(`已启用「${item.label}」`)
      }
    } else {
      // 契约仅提供 observed→promoted；停用暂无对应操作
      toast.info('当前契约未提供停用操作（仅 observed → promoted）')
    }
  }

  const initializeDefaults = async () => {
    if (defaults.length === 0) return
    setInitializing(true)
    try {
      await Promise.all(
        defaults.map((d) =>
          createMut.mutateAsync({
            data: {
              kind: d.kind,
              label: d.label,
              description: d.description ?? null,
              collection_name: collection ?? '',
              origin: d.origin || 'default',
              enabled: d.enabled,
            },
          }),
        ),
      )
      toast.success(`已写入默认词表（${defaults.length} 项）`)
      invalidate()
    } catch {
      toast.error('默认词表写入失败，请重试')
    } finally {
      setInitializing(false)
    }
  }

  if (!open) return null

  const renderRenameOrLabel = (item: GraphVocabularyItem) => {
    if (renaming?.item === item) {
      return (
        <div className="row" style={{ gap: 6 }}>
          <input
            className="input"
            style={{ width: 120 }}
            value={renaming.label}
            aria-label="类型名"
            onChange={(e) => setRenaming((r) => (r ? { ...r, label: e.target.value } : r))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleRename()
              if (e.key === 'Escape') setRenaming(null)
            }}
          />
          <button className="btn sm primary" onClick={handleRename}>
            <Check className="ic ic-sm" aria-hidden />
          </button>
          <button className="btn sm ghost" onClick={() => setRenaming(null)}>
            <X className="ic ic-sm" aria-hidden />
          </button>
        </div>
      )
    }
    const color = styleOf(item.label).color
    const isVar = color.startsWith('var(')
    return (
      <span className="row" style={{ gap: 6 }}>
        <span
          className={statusPillClass(item)}
          style={isVar ? undefined : { color, background: `color-mix(in oklab, ${color} 10%, var(--card))`, borderColor: color }}
        >
          {item.label}
        </span>
        {item.status === 'observed' ? <span className="badge warn">observed</span> : null}
      </span>
    )
  }

  const entityTable = (
    <div className="table-wrap" style={{ marginBottom: 20 }}>
      <table className="tbl">
        <thead>
          <tr>
            <th style={{ width: 36 }}>#</th>
            <th>类型名</th>
            <th style={{ width: 64 }}>颜色</th>
            <th style={{ width: 96 }}>形状</th>
            <th className="num">属性数</th>
            <th className="num">别名数</th>
            <th>启用</th>
            <th style={{ width: 118 }}>操作</th>
          </tr>
        </thead>
        <tbody>
          {adding === 'entity' ? (
            <tr>
              <td className="num muted">+</td>
              <td className="cell-main">
                <input
                  className="input"
                  style={{ width: 120 }}
                  placeholder="新类型"
                  aria-label="新实体类型名"
                  value={addLabel}
                  onChange={(e) => setAddLabel(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleAdd('entity')
                    if (e.key === 'Escape') setAdding(null)
                  }}
                />
              </td>
              <td colSpan={5} />
              <td>
                <div className="row">
                  <button className="btn sm primary" onClick={() => handleAdd('entity')}>
                    <Plus className="ic ic-sm" aria-hidden />
                    添加
                  </button>
                  <button className="btn sm ghost" onClick={() => setAdding(null)}>
                    取消
                  </button>
                </div>
              </td>
            </tr>
          ) : null}
          {entityItems.map((item, i) => (
            <tr key={`${item.kind}-${item.label}-${item.id ?? 'x'}`}>
              <td className="num muted">{i + 1}</td>
              <td className="cell-main">{renderRenameOrLabel(item)}</td>
              <td>
                <input
                  type="color"
                  className="color-input"
                  value={styleOf(item.label).color.startsWith('var(') ? '#6f6f6f' : styleOf(item.label).color}
                  aria-label={`类型颜色 · ${item.label}`}
                  onChange={(e) => setDraftStyle(item.label, { color: e.target.value })}
                />
              </td>
              <td>
                <select
                  className="select"
                  style={{ width: 80 }}
                  aria-label={`形状 · ${item.label}`}
                  value={styleOf(item.label).shape}
                  onChange={(e) => setDraftStyle(item.label, { shape: e.target.value as TypeStyle['shape'] })}
                >
                  <option value="circle">圆形</option>
                  <option value="rect">方形</option>
                </select>
              </td>
              <td className="num">{(item.source_hint as unknown[] | undefined)?.length ?? 0}</td>
              <td className="num">{(item.examples as unknown[] | undefined)?.length ?? 0}</td>
              <td>
                <input
                  type="checkbox"
                  className="switch"
                  checked={item.enabled}
                  aria-label={`启用实体类型 ${item.label}`}
                  onChange={(e) => handleToggle(item, e.target.checked)}
                />
              </td>
              <td>
                <div className="row">
                  <button
                    className="btn ghost icon sm"
                    title="行内改名"
                    aria-label={`重命名 ${item.label}`}
                    onClick={() => setRenaming({ item, label: item.label })}
                  >
                    <Pencil className="ic ic-sm" aria-hidden />
                  </button>
                  <button
                    className="btn ghost icon sm"
                    title="删除类型"
                    aria-label={`删除 ${item.label}`}
                    onClick={() => setConfirmDel(item)}
                  >
                    <Trash2 className="ic ic-sm" aria-hidden />
                  </button>
                </div>
              </td>
            </tr>
          ))}
          {entityItems.length === 0 && adding !== 'entity' ? (
            <tr>
              <td colSpan={8} className="muted" style={{ textAlign: 'center', padding: 16 }}>
                暂无实体类型词表
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  )

  const relationTable = (
    <div className="table-wrap" style={{ marginBottom: 18 }}>
      <table className="tbl">
        <thead>
          <tr>
            <th style={{ width: 36 }}>#</th>
            <th>类型名</th>
            <th className="num">属性数</th>
            <th className="num">别名数</th>
            <th>启用</th>
            <th style={{ width: 96 }}>操作</th>
          </tr>
        </thead>
        <tbody>
          {adding === 'relation' ? (
            <tr>
              <td className="num muted">+</td>
              <td className="cell-main">
                <input
                  className="input"
                  style={{ width: 120 }}
                  placeholder="新关系"
                  aria-label="新关系类型名"
                  value={addLabel}
                  onChange={(e) => setAddLabel(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleAdd('relation')
                    if (e.key === 'Escape') setAdding(null)
                  }}
                />
              </td>
              <td colSpan={3} />
              <td>
                <div className="row">
                  <button className="btn sm primary" onClick={() => handleAdd('relation')}>
                    <Plus className="ic ic-sm" aria-hidden />
                    添加
                  </button>
                  <button className="btn sm ghost" onClick={() => setAdding(null)}>
                    取消
                  </button>
                </div>
              </td>
            </tr>
          ) : null}
          {relationItems.map((item, i) => (
            <tr key={`${item.kind}-${item.label}-${item.id ?? 'x'}`}>
              <td className="num muted">{i + 1}</td>
              <td className="cell-main">{renderRenameOrLabel(item)}</td>
              <td className="num">{(item.source_hint as unknown[] | undefined)?.length ?? 0}</td>
              <td className="num">{(item.examples as unknown[] | undefined)?.length ?? 0}</td>
              <td>
                <input
                  type="checkbox"
                  className="switch"
                  checked={item.enabled}
                  aria-label={`启用关系类型 ${item.label}`}
                  onChange={(e) => handleToggle(item, e.target.checked)}
                />
              </td>
              <td>
                <div className="row">
                  <button
                    className="btn ghost icon sm"
                    title="行内改名"
                    aria-label={`重命名 ${item.label}`}
                    onClick={() => setRenaming({ item, label: item.label })}
                  >
                    <Pencil className="ic ic-sm" aria-hidden />
                  </button>
                  <button
                    className="btn ghost icon sm"
                    title="删除关系"
                    aria-label={`删除 ${item.label}`}
                    onClick={() => setConfirmDel(item)}
                  >
                    <Trash2 className="ic ic-sm" aria-hidden />
                  </button>
                </div>
              </td>
            </tr>
          ))}
          {relationItems.length === 0 && adding !== 'relation' ? (
            <tr>
              <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 16 }}>
                暂无关系类型词表
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  )

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        aria-label="图谱 Schema 管理"
        className="flex w-[min(760px,94vw)] flex-col gap-0 border-l border-border bg-card p-0 text-card-foreground shadow-pop sm:max-w-[min(760px,94vw)]"
      >
        <SheetHeader className="drawer-h flex-row items-center gap-2.5 border-b border-border px-[18px] py-3.5 pr-12">
          <Braces className="ic ic-sm" aria-hidden />
          <div className="min-w-0 flex-1">
            <SheetTitle className="row text-[15px] leading-snug" style={{ gap: 8 }}>
              图谱 Schema · {libraryName}
              <code>graph_schema_type</code>
            </SheetTitle>
            <SheetDescription style={{ fontSize: 12 }}>实体 / 关系类型定义：颜色 · 形状 · 属性 · 启用，应用后同步图例</SheetDescription>
          </div>
        </SheetHeader>
        <div className="drawer-b flex-1 overflow-y-auto p-[18px]">
          {items.length === 0 && defaults.length > 0 ? (
            <div className="callout info" style={{ marginBottom: 14 }}>
              <Info className="ic" style={{ color: 'var(--info)', marginTop: 2 }} aria-hidden />
              <span>
                当前作用域还没有词表，可一键写入默认词表（{defaults.length} 项）。
                <button className="op-link" style={{ marginLeft: 6 }} disabled={initializing} onClick={() => void initializeDefaults()}>
                  {initializing ? '写入中…' : '一键初始化'}
                </button>
              </span>
            </div>
          ) : null}

          <div className="spread" style={{ marginBottom: 8 }}>
            <div className="row" style={{ gap: 6 }}>
              <Network className="ic ic-sm" aria-hidden />
              <h4 style={{ margin: 0 }}>实体类型</h4>
            </div>
            <button
              className="btn sm"
              onClick={() => {
                setAdding('entity')
                setAddLabel('')
              }}
            >
              <Plus className="ic ic-sm" aria-hidden />
              添加类型
            </button>
          </div>
          {entityTable}

          <div className="spread" style={{ marginBottom: 8 }}>
            <div className="row" style={{ gap: 6 }}>
              <GitFork className="ic ic-sm" aria-hidden />
              <h4 style={{ margin: 0 }}>关系类型</h4>
            </div>
            <button
              className="btn sm"
              onClick={() => {
                setAdding('relation')
                setAddLabel('')
              }}
            >
              <Plus className="ic ic-sm" aria-hidden />
              添加类型
            </button>
          </div>
          {relationTable}

          <div className="callout info">
            <Info className="ic" style={{ color: 'var(--info)', marginTop: 2 }} aria-hidden />
            <span>Schema 变更不追溯已有图数据，重新构建图谱后生效。</span>
          </div>
        </div>
        <div className="drawer-f mt-auto flex justify-end gap-2 border-t border-border px-[18px] py-3">
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button
            className="btn primary"
            onClick={() => {
              onApplyStyles(draft)
              onClose()
            }}
          >
            <Check className="ic ic-sm" aria-hidden />
            应用变更
          </button>
        </div>
        <GraphConfirmDialog
          open={confirmDel !== null}
          title="删除类型"
          message={`确定删除类型「${confirmDel?.label ?? ''}」？已抽取的实体不受影响，但新构建将不再使用该类型。`}
          onConfirm={() => {
            if (confirmDel) handleDelete(confirmDel)
          }}
          onClose={() => setConfirmDel(null)}
        />
      </SheetContent>
    </Sheet>
  )
}
