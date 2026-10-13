import { Info, Lock, Play, RotateCw } from 'lucide-react'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { DocumentStatus } from '@/api/generated/model'
import {
  getListPipelineDocumentsQueryKey,
  getListPipelineJobsQueryKey,
  useCreatePipelineJob,
  listLoaders,
  getListLoadersQueryKey,
  listChunkStrategies,
  getListChunkStrategiesQueryKey,
} from '@/api/generated/pipeline/pipeline'
import { useStableQuery } from '@/hooks/useStableQuery'
import {
  DEFAULT_PIPELINE_CONFIG,
  PipelineChunkFields,
  PipelineEmbedFields,
  PipelineGraphFields,
  PipelineParserFields,
  chunkCountText,
  embedCountText,
  graphCountText,
  parserCountText,
  type PipelineConfigAll,
} from '@/features/pipeline/components/PipelineConfigForm'
import { PipelineConfigStep, PipelineDrawer } from '@/features/pipeline/components/PipelineShell'
import {
  DOC_STATUS_LABEL,
  STAGE_LABEL,
  docSizeSubline,
  formatSizeText,
  rerunJobType,
  rerunStageName,
  rerunStep,
} from '@/features/pipeline/constants'

/** 重跑抽屉（原型 knowledge-base #drawer-rerun / document-detail #drawer-rerun）：
 * 五步手风琴，当前阶段之前的步骤锁定（不可展开、参数 disabled）；
 * 提交 = useCreatePipelineJob（job_type = 重跑起始阶段，params.clean_downstream
 * = true 表示完成后覆盖该阶段及后续产出，各阶段仅保留最新一份）。 */
export function PipelineRerunDrawer({
  open,
  onClose,
  doc,
}: {
  open: boolean
  onClose: () => void
  doc: DocumentStatus | null
}) {
  const queryClient = useQueryClient()
  const [config, setConfig] = useState<PipelineConfigAll>(DEFAULT_PIPELINE_CONFIG)
  const [openSteps, setOpenSteps] = useState<Record<number, boolean>>({})

  // 稳定公共数据（loaders/分块策略）走 localStorage SWR：秒开 + 离线回退
  const loaders = useStableQuery(
    getListLoadersQueryKey({ size: 100 }),
    ({ signal }) => listLoaders({ size: 100 }, { signal }),
  ).data?.data?.items ?? []
  const strategies = useStableQuery(
    getListChunkStrategiesQueryKey({ size: 100 }),
    ({ signal }) => listChunkStrategies({ size: 100 }, { signal }),
  ).data?.data?.items ?? []
  const jobMutation = useCreatePipelineJob()

  if (!doc) return null

  const curStep = rerunStep(doc)
  const stage = rerunJobType(doc)
  const isFailed = doc.status === 'failed'

  const close = () => {
    onClose()
    setOpenSteps({})
  }

  const submit = () => {
    jobMutation.mutate(
      {
        data: {
          job_type: stage,
          label: `${doc.file_name} · 自${rerunStageName(doc)}重跑`,
          params: {
            document_id: doc.id,
            clean_downstream: true,
            library_id: doc.library_id,
            loader: config.parser.loader || undefined,
            language: config.parser.language,
            ocr: config.parser.ocr,
            chunk_strategy: config.chunk.strategy || undefined,
            chunk_size: config.chunk.size,
            chunk_overlap: config.chunk.overlap,
            chunk_separator: config.chunk.separator,
            embedding_model: config.embed.model,
            vector_store: config.embed.store,
            reindex: config.embed.reindex,
            build_graph: config.graph.enabled,
            entity_types: config.graph.enabled ? config.graph.entityTypes : [],
          },
        },
      },
      {
        onSuccess: () => {
          toast.success(
            `已自「${rerunStageName(doc)}」重跑：${doc.file_name} · 完成后覆盖该阶段及后续产出`,
          )
          void queryClient.invalidateQueries({ queryKey: getListPipelineDocumentsQueryKey() })
          void queryClient.invalidateQueries({ queryKey: getListPipelineJobsQueryKey() })
          close()
        },
      },
    )
  }

  /** 步骤 props：idx < 当前步骤 → 锁定；idx === 当前步骤 → 默认展开。 */
  const stepProps = (no: number) => {
    const locked = no < curStep
    return {
      locked,
      open: openSteps[no] ?? no === curStep,
      onToggle: (v: boolean) => setOpenSteps((s) => ({ ...s, [no]: v })),
      lockText: no === 1 ? '已完成 · 源文件锁定' : '已完成 · 参数锁定',
    }
  }

  return (
    <PipelineDrawer
      open={open}
      onClose={close}
      title={`重跑 · ${doc.file_name} · 自${rerunStageName(doc)}起`}
      icon={<RotateCw className="ic-sm ic" />}
      badges={
        <span className="badge info">
          {isFailed ? `失败 · 自${rerunStageName(doc)}阶段重跑` : `当前到达态：${DOC_STATUS_LABEL[doc.status]}`}
        </span>
      }
      wide
      footer={
        <>
          <span className="muted" style={{ fontSize: 12, marginRight: 'auto', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
            <Info className="ic-sm ic" />
            完成后将覆盖该阶段及后续产出 · 各阶段仅保留最新一份
          </span>
          <button className="btn" onClick={close}>
            取消
          </button>
          <button className="btn primary" disabled={jobMutation.isPending} onClick={submit}>
            <Play className="ic-sm ic" />
            从{rerunStageName(doc)}重跑
          </button>
        </>
      }
    >
      <div className="callout info" style={{ marginBottom: 14 }}>
        <Info className="ic" style={{ color: 'var(--info)' }} />
        <span>
          从当前阶段起重跑该阶段与后续阶段，完成后覆盖后续产出物（clean_downstream，同阶段产出仅保留最新一份）。当前到达态：
          <b>{isFailed ? `失败 · ${rerunStageName(doc)}阶段` : DOC_STATUS_LABEL[doc.status]}</b> · 目标文档：
          <b>{doc.file_name}</b>
        </span>
      </div>

      {/* ① 文件（恒锁定：重跑不更换源文件） */}
      <PipelineConfigStep no={1} title="文件" cnt="源文件锁定" {...stepProps(1)}>
        <div className="file-row">
          <Lock className="ic" style={{ color: 'var(--muted-fg)' }} />
          <div className="flex1">
            <b>{doc.file_name}</b>
            <div className="muted" style={{ fontSize: 12 }}>
              {docSizeSubline(doc)} · 重跑不更换源文件，仅复跑处理链路
            </div>
          </div>
          <span className="badge neutral">
            <Lock className="ic-sm ic" />
            锁定
          </span>
        </div>
      </PipelineConfigStep>

      {/* ② 解析配置 */}
      <PipelineConfigStep
        no={2}
        title="解析配置"
        cnt={parserCountText(config.parser, loaders)}
        {...stepProps(2)}
      >
        <PipelineParserFields
          value={config.parser}
          onChange={(parser) => setConfig((c) => ({ ...c, parser }))}
          disabled={curStep > 2}
          loaders={loaders}
        />
      </PipelineConfigStep>

      {/* ③ 切块配置 */}
      <PipelineConfigStep
        no={3}
        title="切块配置"
        cnt={chunkCountText(config.chunk, strategies)}
        {...stepProps(3)}
      >
        <PipelineChunkFields
          value={config.chunk}
          onChange={(chunk) => setConfig((c) => ({ ...c, chunk }))}
          disabled={curStep > 3}
          strategies={strategies}
        />
      </PipelineConfigStep>

      {/* ④ 嵌入与索引（嵌入/索引共用一节） */}
      <PipelineConfigStep
        no={4}
        title="嵌入与索引"
        cnt={embedCountText(config.embed)}
        {...stepProps(4)}
      >
        <PipelineEmbedFields
          value={config.embed}
          onChange={(embed) => setConfig((c) => ({ ...c, embed }))}
          disabled={curStep > 4}
        />
      </PipelineConfigStep>

      {/* ⑤ 图谱构建 */}
      <PipelineConfigStep
        no={5}
        title="图谱构建"
        cnt={graphCountText(config.graph)}
        {...stepProps(5)}
      >
        <PipelineGraphFields
          value={config.graph}
          onChange={(graph) => setConfig((c) => ({ ...c, graph }))}
          disabled={curStep > 5}
        />
        <span className="help" style={{ display: 'block', marginTop: 8 }}>
          重跑起点：{STAGE_LABEL[stage]}（job_type = {stage}）· 提交后通过任务轮询跟踪进度
        </span>
      </PipelineConfigStep>

      <p className="muted" style={{ fontSize: 12, marginTop: 10 }}>
        文件 {formatSizeText(doc.size_bytes)}
        {doc.page_count != null ? ` · ${doc.page_count} 页` : ''} · 文档 ID {doc.id}
      </p>
    </PipelineDrawer>
  )
}
