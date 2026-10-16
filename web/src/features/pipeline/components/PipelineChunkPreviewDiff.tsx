import { CircleCheck, CircleX, GitFork, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { ChunkPreviewResult } from '@/api/generated/model'
import { usePreviewChunkStrategy } from '@/api/generated/pipeline/pipeline'
import { PipelineDrawer } from '@/features/pipeline/components/PipelineShell'
import { chunkBoundaryOk } from '@/features/pipeline/constants'

/** 切块策略对比配置（策略代码 + 尺寸 / 重叠 / 分隔符）。
 * 原Pipeline PipelineConfigForm 已随 /loaders、/chunk/strategies 目录端点退役删除，
 * 预览对比仅需这四个字段，就地定义。 */
export interface PipelineChunkConfig {
  strategy: string
  size: number
  overlap: number
  separator: string
}

/** 策略对比预览（原型 document-detail #dlg-diff 直译）：
 * old/new 两种切块策略各预览一块，边界 mark 标注「句中截断（err）/ 句末完整（ok）」。
 * 数据来自 POST /chunk/strategies/previews（同一 file_id 跑两次对比）。 */
export function PipelineChunkPreviewDiff({
  open,
  onClose,
  fileId,
  oldConfig,
  newConfig,
}: {
  open: boolean
  onClose: () => void
  fileId: string
  oldConfig: PipelineChunkConfig
  newConfig: PipelineChunkConfig
}) {
  const [oldResult, setOldResult] = useState<ChunkPreviewResult | null>(null)
  const [newResult, setNewResult] = useState<ChunkPreviewResult | null>(null)
  const previewOld = usePreviewChunkStrategy()
  const previewNew = usePreviewChunkStrategy()

  useEffect(() => {
    if (!open || !fileId) return
    setOldResult(null)
    setNewResult(null)
    const params = (c: PipelineChunkConfig) => ({
      file_id: fileId,
      chunk_strategy_params: {
        strategy_code: c.strategy || undefined,
        chunk_size: c.size,
        overlap: c.overlap,
        separator: c.separator,
      },
      max_examples: 1,
      sample_chars: 320,
    })
    previewOld.mutate({ data: params(oldConfig) }, { onSuccess: (res) => setOldResult(res.data) })
    previewNew.mutate({ data: params(newConfig) }, { onSuccess: (res) => setNewResult(res.data) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, fileId])

  const loading = previewOld.isPending || previewNew.isPending

  return (
    <PipelineDrawer
      open={open}
      onClose={onClose}
      title="策略对比预览"
      wide
      icon={<GitFork className="ic-sm ic" />}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            关闭
          </button>
        </>
      }
    >
      <div className="drawer-h" style={{ padding: '0 0 12px', borderBottom: 0 }}>
        <div className="seg">
          <button type="button">原策略 {oldConfig.size}/{oldConfig.overlap}</button>
          <button type="button" className="on">
            新策略 {newConfig.size}/{newConfig.overlap}
          </button>
        </div>
        <span className="num muted">
          {oldResult && newResult
            ? `块数 ${oldResult.total} → ${newResult.total}`
            : loading
              ? '预览生成中…'
              : ''}
        </span>
      </div>

      <div className="cmp">
        <div>
          <div className="blk-tag">
            <b>原策略</b>
            <span className="num">
              {oldConfig.size}/{oldConfig.overlap}
            </span>
          </div>
          <div className="callout info">
            <p>
              {oldResult?.chunks?.[0] ? (
                <DiffMark text={oldResult.chunks[0]} ok={chunkBoundaryOk(oldResult.chunks[0])} />
              ) : (
                '暂无预览数据'
              )}
            </p>
          </div>
          {oldResult?.chunks?.[0] && (
            <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
              {chunkBoundaryOk(oldResult.chunks[0]) ? (
                <>
                  <CircleCheck className="ic-sm ic" style={{ color: 'var(--ok)', verticalAlign: -2 }} />{' '}
                  边界对齐句末 → 块语义完整
                </>
              ) : (
                <>
                  <CircleX className="ic-sm ic" style={{ color: 'var(--destructive)', verticalAlign: -2 }} />{' '}
                  句子被截断 → 语义不完整的块进入嵌入，召回质量下降
                </>
              )}
            </p>
          )}
        </div>
        <div>
          <div className="blk-tag">
            <b>新策略</b>
            <span className="num">
              {newConfig.size}/{newConfig.overlap}
            </span>
          </div>
          <div className="callout info">
            <p>
              {newResult?.chunks?.[0] ? (
                <DiffMark text={newResult.chunks[0]} ok={chunkBoundaryOk(newResult.chunks[0])} />
              ) : (
                '暂无预览数据'
              )}
            </p>
          </div>
          {newResult?.chunks?.[0] && (
            <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
              {chunkBoundaryOk(newResult.chunks[0]) ? (
                <>
                  <CircleCheck className="ic-sm ic" style={{ color: 'var(--ok)', verticalAlign: -2 }} />{' '}
                  边界对齐句末 → 块语义完整
                </>
              ) : (
                <>
                  <CircleX className="ic-sm ic" style={{ color: 'var(--destructive)', verticalAlign: -2 }} />{' '}
                  句子被截断 → 语义不完整的块进入嵌入，召回质量下降
                </>
              )}
            </p>
          )}
        </div>
      </div>

      <div className="callout warn" style={{ marginTop: 16 }}>
        <TriangleAlert className="ic" style={{ color: 'var(--warn)', marginTop: 2 }} />
        <span>
          重新切块将级联触发<b>重新嵌入</b>与<b>索引重建</b>，旧产出随重跑清空。任务支持断点续跑，可在链路分析查看进度与心跳。
        </span>
      </div>
    </PipelineDrawer>
  )
}

/** 边界 mark：err = 句中截断（红），ok = 句末完整（绿）。 */
function DiffMark({ text, ok }: { text: string; ok: boolean }) {
  const head = text.slice(0, Math.max(1, text.length - 12))
  const tail = text.slice(Math.max(1, text.length - 12))
  return (
    <>
      ……{head}
      <mark className={ok ? 'mark-ok' : 'mark-err'}>{tail}</mark>
      {!ok && <span className="mono err-c">▌边界落在句中</span>}
    </>
  )
}
