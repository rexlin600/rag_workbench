import { GitFork, Info, Play, Upload } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import type { ChunkPreviewResult, FileUploadResult, LibraryRef } from '@/api/generated/model'
import {
  getListPipelineDocumentsQueryKey,
  getListPipelineJobsQueryKey,
  useCreatePipelineJob,
  useListLoaderFileTypes,
  usePreviewChunkStrategy,
  useUploadPipelineFile,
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
import { PipelineChunkPreviewDiff } from '@/features/pipeline/components/PipelineChunkPreviewDiff'
import { PipelineConfigStep, PipelineDrawer } from '@/features/pipeline/components/PipelineShell'
import { PipelineExtChip } from '@/features/pipeline/components/PipelineDocStatus'
import { formatSizeText } from '@/features/pipeline/constants'
import { cn } from '@/lib/utils'

/** 上传文档抽屉：FileUploader 拖拽直传（multipart → file_id）+ 五步配置 + 提交 load 任务。
 * 契约口径：POST /pipeline/files/uploads 返回 file_id；POST /pipeline/jobs 以
 * job_type=load + params.file_id 触发加工（§7.2：JSON body 不承载二进制）。 */
export function PipelineUploadDrawer({
  open,
  onClose,
  libraryName,
  libraryRef,
}: {
  open: boolean
  onClose: () => void
  libraryName: string
  /** 组合库标识（契约 R2：LibraryRef 三元组替代 library_id） */
  libraryRef?: LibraryRef
}) {
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [upload, setUpload] = useState<FileUploadResult | null>(null)
  const [preview, setPreview] = useState<ChunkPreviewResult | null>(null)
  const [diffOpen, setDiffOpen] = useState(false)
  const [config, setConfig] = useState<PipelineConfigAll>(DEFAULT_PIPELINE_CONFIG)
  const [openSteps, setOpenSteps] = useState<Record<number, boolean>>({
    1: true,
    2: true,
    3: false,
    4: false,
    5: false,
  })

  // 稳定公共数据（loaders/分块策略）走 localStorage SWR：秒开 + 离线回退
  const loaders = useStableQuery(
    getListLoadersQueryKey({ size: 100 }),
    ({ signal }) => listLoaders({ size: 100 }, { signal }),
  ).data?.data?.items ?? []
  const strategies = useStableQuery(
    getListChunkStrategiesQueryKey({ size: 100 }),
    ({ signal }) => listChunkStrategies({ size: 100 }, { signal }),
  ).data?.data?.items ?? []
  const fileTypes = useListLoaderFileTypes().data?.data ?? []
  const uploadMutation = useUploadPipelineFile()
  const previewMutation = usePreviewChunkStrategy()
  const jobMutation = useCreatePipelineJob()

  const reset = () => {
    setFile(null)
    setUpload(null)
    setPreview(null)
    setDiffOpen(false)
    setConfig(DEFAULT_PIPELINE_CONFIG)
    setOpenSteps({ 1: true, 2: true, 3: false, 4: false, 5: false })
  }

  const close = () => {
    onClose()
    reset()
  }

  const handleFiles = (files: FileList | null) => {
    const picked = files?.[0]
    if (!picked) return
    setFile(picked)
    setUpload(null)
    setPreview(null)
    uploadMutation.mutate(
      { data: { file: picked, library: libraryRef } },
      {
        onSuccess: (res) => setUpload(res.data),
        onError: () => setUpload(null),
      },
    )
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragOver(false)
    handleFiles(e.dataTransfer.files)
  }

  const runPreview = () => {
    if (!upload?.file_id) return
    previewMutation.mutate(
      {
        data: {
          file_id: upload.file_id,
          chunk_strategy_params: {
            strategy_code: config.chunk.strategy || undefined,
            chunk_size: config.chunk.size,
            overlap: config.chunk.overlap,
            separator: config.chunk.separator,
          },
          max_examples: 3,
          sample_chars: 200,
        },
      },
      { onSuccess: (res) => setPreview(res.data) },
    )
  }

  const submit = () => {
    if (!upload?.file_id || !file) {
      toast.error('请先上传文件并等待校验通过')
      return
    }
    jobMutation.mutate(
      {
        data: {
          job_type: 'load',
          label: file.name,
          params: {
            file_id: upload.file_id,
            library: libraryName,
            library_ref: libraryRef,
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
          toast.success(`已提交处理：${file.name} · 排队解析中`)
          void queryClient.invalidateQueries({ queryKey: getListPipelineDocumentsQueryKey() })
          void queryClient.invalidateQueries({ queryKey: getListPipelineJobsQueryKey() })
          close()
        },
      },
    )
  }

  const step = (no: number) => ({
    open: openSteps[no] ?? false,
    onToggle: (v: boolean) => setOpenSteps((s) => ({ ...s, [no]: v })),
  })

  return (
    <>
      <PipelineDrawer
        open={open}
        onClose={close}
        title="上传文档"
        icon={<Upload className="ic-lg" style={{ color: 'var(--primary)' }} />}
        badges={<span className="badge neutral cur-kb" title={libraryName}>{libraryName}</span>}
        footer={
          <>
            <button className="btn" onClick={close}>
              取消
            </button>
            <button
              className="btn primary"
              disabled={!upload?.valid || jobMutation.isPending}
              onClick={submit}
            >
              <Play className="ic-sm ic" />
              开始处理
            </button>
          </>
        }
      >
        {/* ① 文件 */}
        <PipelineConfigStep no={1} title="文件" cnt={file ? `1 个 · ${formatSizeText(file.size)}` : undefined} {...step(1)}>
          <div
            className={cn('dropzone', dragOver && 'over')}
            role="button"
            tabIndex={0}
            aria-label="选择或拖入文件"
            onClick={() => fileInputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click()
            }}
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
          >
            <Upload className="ic" />
            <span>
              拖拽文件到此处，或点击选择
              {fileTypes.length > 0 && `（支持 ${fileTypes.slice(0, 8).join(' / ')}）`}
            </span>
            <span className="muted" style={{ fontSize: 12 }}>
              单文件 ≤ 200 MB
            </span>
            <input
              ref={fileInputRef}
              type="file"
              hidden
              accept={fileTypes.length > 0 ? fileTypes.map((t) => `.${t}`).join(',') : undefined}
              onChange={(e) => handleFiles(e.target.files)}
            />
          </div>
          {file && (
            <div className="file-row" style={{ marginTop: 10 }}>
              <PipelineExtChip name={file.name} />
              <div className="flex1">
                <b>{file.name}</b>
                <div className="muted" style={{ fontSize: 12 }}>
                  {formatSizeText(file.size)}
                  {upload ? ` · ${upload.file_type.toUpperCase()}` : ' · 上传中…'}
                </div>
              </div>
              {uploadMutation.isPending && <span className="badge neutral">校验中…</span>}
              {upload &&
                (upload.valid ? (
                  <span className="badge ok">
                    <span className="dot" />
                    校验通过
                  </span>
                ) : (
                  <span className="badge err">校验失败</span>
                ))}
            </div>
          )}
          {upload && !upload.valid && upload.reason && (
            <p className="err-c" style={{ fontSize: 12, marginTop: 6 }}>
              {upload.reason}
            </p>
          )}
          <span className="help" style={{ display: 'block', marginTop: 8 }}>
            上传走 POST /pipeline/files/uploads（multipart）返回 file_id，提交任务时以 file_id 引用
          </span>
        </PipelineConfigStep>

        {/* ② 解析配置 */}
        <PipelineConfigStep
          no={2}
          title="解析配置"
          cnt={parserCountText(config.parser, loaders)}
          {...step(2)}
        >
          <PipelineParserFields
            value={config.parser}
            onChange={(parser) => setConfig((c) => ({ ...c, parser }))}
            loaders={loaders}
          />
        </PipelineConfigStep>

        {/* ③ 切块配置 */}
        <PipelineConfigStep
          no={3}
          title="切块配置"
          cnt={chunkCountText(config.chunk, strategies)}
          {...step(3)}
        >
          <PipelineChunkFields
            value={config.chunk}
            onChange={(chunk) => setConfig((c) => ({ ...c, chunk }))}
            strategies={strategies}
          />
          <div className="row" style={{ marginTop: 10 }}>
            <button
              className="btn sm"
              disabled={!upload?.valid || previewMutation.isPending}
              onClick={runPreview}
            >
              预览切块
            </button>
            <button className="btn sm" disabled={!upload?.valid} onClick={() => setDiffOpen(true)}>
              <GitFork className="ic-sm ic" />
              策略对比
            </button>
            {preview && (
              <span className="num muted">
                预览 {preview.chunks.length} 块 · 全文共 {preview.total} 块
              </span>
            )}
          </div>
          {preview && (
            <div style={{ marginTop: 10 }}>
              {preview.warnings?.map((w) => (
                <div key={w} className="callout warn" style={{ marginBottom: 6, fontSize: 12 }}>
                  <Info className="ic-sm ic" />
                  <span>{w}</span>
                </div>
              ))}
              {preview.chunks.slice(0, 3).map((chunk, i) => (
                <article className="card chunk" key={i}>
                  <div className="c-h">
                    <b>预览 #{i + 1}</b>
                    <span>· {chunk.length} 字符</span>
                  </div>
                  <p>{chunk}</p>
                </article>
              ))}
            </div>
          )}
        </PipelineConfigStep>

        {/* ④ 嵌入与索引 */}
        <PipelineConfigStep
          no={4}
          title="嵌入与索引"
          cnt={embedCountText(config.embed)}
          {...step(4)}
        >
          <PipelineEmbedFields
            value={config.embed}
            onChange={(embed) => setConfig((c) => ({ ...c, embed }))}
          />
        </PipelineConfigStep>

        {/* ⑤ 图谱构建 */}
        <PipelineConfigStep
          no={5}
          title="图谱构建"
          cnt={graphCountText(config.graph)}
          {...step(5)}
        >
          <PipelineGraphFields
            value={config.graph}
            onChange={(graph) => setConfig((c) => ({ ...c, graph }))}
          />
        </PipelineConfigStep>
      </PipelineDrawer>

      {/* 策略对比（old=默认 512/128 · new=当前配置） */}
      <PipelineChunkPreviewDiff
        open={diffOpen}
        onClose={() => setDiffOpen(false)}
        fileId={upload?.file_id ?? ''}
        oldConfig={{ ...DEFAULT_PIPELINE_CONFIG.chunk, overlap: 128 }}
        newConfig={config.chunk}
      />
    </>
  )
}
