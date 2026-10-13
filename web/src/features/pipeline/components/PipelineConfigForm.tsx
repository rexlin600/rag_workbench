import type {
  ChunkStrategyView,
  LoaderView,
} from '@/api/generated/model'
import { cn } from '@/lib/utils'

/* 上传 / 重跑抽屉共用的配置表单（原型 knowledge-base #drawer-upload 与
 * #drawer-rerun 的 ②③④⑤ 节表单体直译；disabled = 该步骤锁定）。 */

export interface PipelineParserConfig {
  loader: string
  language: string
  ocr: boolean
}

export interface PipelineChunkConfig {
  strategy: string
  size: number
  overlap: number
  separator: string
}

export interface PipelineEmbedConfig {
  model: string
  store: string
  reindex: boolean
}

export interface PipelineGraphConfig {
  enabled: boolean
  entityTypes: string[]
}

export interface PipelineConfigAll {
  parser: PipelineParserConfig
  chunk: PipelineChunkConfig
  embed: PipelineEmbedConfig
  graph: PipelineGraphConfig
}

export const DEFAULT_PIPELINE_CONFIG: PipelineConfigAll = {
  parser: { loader: '', language: '中英混合', ocr: true },
  chunk: { strategy: '', size: 512, overlap: 64, separator: '\\n\\n' },
  embed: { model: 'bge-m3', store: 'Milvus', reindex: true },
  graph: { enabled: false, entityTypes: ['人物', '组织', '产品'] },
}

export const ENTITY_TYPE_OPTIONS = ['人物', '组织', '产品', '技术术语', '指标']

export function parserCountText(c: PipelineParserConfig, loaders: LoaderView[]): string {
  const loader = loaders.find((l) => l.loader_code === c.loader)
  return `${loader?.display_name ?? (c.loader || '默认')} · ${c.ocr ? 'OCR 开' : 'OCR 关'}`
}

export function chunkCountText(c: PipelineChunkConfig, strategies: ChunkStrategyView[]): string {
  const strategy = strategies.find((s) => s.strategy_code === c.strategy)
  return `${strategy?.display_name ?? '递归'} · ${c.size} / ${c.overlap}`
}

export function embedCountText(c: PipelineEmbedConfig): string {
  return `${c.model} · ${c.store}`
}

export function graphCountText(c: PipelineGraphConfig): string {
  return c.enabled ? `开 · 抽取实体并入图谱` : `关 · 仅向量检索`
}

/* ---------------- ② 解析配置 ---------------- */
export function PipelineParserFields({
  value,
  onChange,
  disabled,
  loaders,
}: {
  value: PipelineParserConfig
  onChange: (v: PipelineParserConfig) => void
  disabled?: boolean
  loaders: LoaderView[]
}) {
  return (
    <>
      <div className="form-2col">
        <div className="field">
          <span className="label">解析器</span>
          <select
            className="select"
            value={value.loader}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, loader: e.target.value })}
          >
            {loaders.length === 0 && <option value="">默认（按文件类型自动）</option>}
            {loaders.map((l) => (
              <option key={l.loader_code} value={l.loader_code}>
                {l.display_name}
              </option>
            ))}
          </select>
          <span className="help">加载器来自 /loaders（契约 G5），按文件类型自动匹配</span>
        </div>
        <div className="field">
          <span className="label">语言</span>
          <select
            className="select"
            value={value.language}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, language: e.target.value })}
          >
            <option>中英混合</option>
            <option>中文</option>
            <option>英文</option>
          </select>
        </div>
      </div>
      <div className="spread" style={{ padding: '2px 0', marginBottom: 0 }}>
        <span style={{ fontSize: 13, fontWeight: 500 }}>
          OCR 增强
          <small className="muted" style={{ display: 'block', fontSize: 12, fontWeight: 400 }}>
            扫描件 / 图片型 PDF 启用文字识别
          </small>
        </span>
        <input
          type="checkbox"
          className="switch"
          role="switch"
          checked={value.ocr}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, ocr: e.target.checked })}
        />
      </div>
    </>
  )
}

/* ---------------- ③ 切块配置 ---------------- */
export function PipelineChunkFields({
  value,
  onChange,
  disabled,
  strategies,
}: {
  value: PipelineChunkConfig
  onChange: (v: PipelineChunkConfig) => void
  disabled?: boolean
  strategies: ChunkStrategyView[]
}) {
  return (
    <>
      <div className="field">
        <span className="label">策略</span>
        <select
          className="select"
          value={value.strategy}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, strategy: e.target.value })}
        >
          {strategies.length === 0 && <option value="">递归字符（默认）</option>}
          {strategies.map((s) => (
            <option key={s.strategy_code} value={s.strategy_code}>
              {s.display_name}
            </option>
          ))}
        </select>
        <span className="help">策略清单来自 /chunk/strategies（契约 G4）</span>
      </div>
      <div className="form-2col">
        <div className="field">
          <span className="label">块大小 size</span>
          <input
            className="input"
            inputMode="numeric"
            type="number"
            min={64}
            max={8192}
            value={value.size}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, size: Number(e.target.value) || 0 })}
          />
        </div>
        <div className="field">
          <span className="label">重叠 overlap</span>
          <input
            className="input"
            inputMode="numeric"
            type="number"
            min={0}
            max={512}
            value={value.overlap}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, overlap: Number(e.target.value) || 0 })}
          />
        </div>
      </div>
      <div className="field" style={{ marginBottom: 0 }}>
        <span className="label">分隔符</span>
        <input
          className="input mono"
          value={value.separator}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, separator: e.target.value })}
        />
      </div>
    </>
  )
}

/* ---------------- ④ 嵌入与索引 ---------------- */
export function PipelineEmbedFields({
  value,
  onChange,
  disabled,
}: {
  value: PipelineEmbedConfig
  onChange: (v: PipelineEmbedConfig) => void
  disabled?: boolean
}) {
  return (
    <>
      <div className="form-2col">
        <div className="field">
          <span className="label">嵌入模型</span>
          <select
            className="select"
            value={value.model}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, model: e.target.value })}
          >
            <option>bge-m3</option>
            <option>text-embedding-3-small</option>
            <option>Qwen3-Embedding</option>
          </select>
        </div>
        <div className="field">
          <span className="label">向量库</span>
          <select
            className="select"
            value={value.store}
            disabled={disabled}
            onChange={(e) => onChange({ ...value, store: e.target.value })}
          >
            <option>Milvus</option>
            <option>Qdrant</option>
            <option>pgvector</option>
          </select>
        </div>
      </div>
      <div className="spread" style={{ padding: '2px 0', marginBottom: 0 }}>
        <span style={{ fontSize: 13, fontWeight: 500 }}>
          重建索引
          <small className="muted" style={{ display: 'block', fontSize: 12, fontWeight: 400 }}>
            覆盖该文档既有向量后重建 collection 索引
          </small>
        </span>
        <input
          type="checkbox"
          className="switch"
          role="switch"
          checked={value.reindex}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, reindex: e.target.checked })}
        />
      </div>
    </>
  )
}

/* ---------------- ⑤ 图谱构建 ---------------- */
export function PipelineGraphFields({
  value,
  onChange,
  disabled,
}: {
  value: PipelineGraphConfig
  onChange: (v: PipelineGraphConfig) => void
  disabled?: boolean
}) {
  const toggleType = (type: string) => {
    const has = value.entityTypes.includes(type)
    onChange({
      ...value,
      entityTypes: has
        ? value.entityTypes.filter((t) => t !== type)
        : [...value.entityTypes, type],
    })
  }
  return (
    <>
      <div className="spread" style={{ padding: '2px 0' }}>
        <span style={{ fontSize: 13, fontWeight: 500 }}>
          {value.enabled ? '抽取实体并入图谱' : '仅向量检索'}
          <small className="muted" style={{ display: 'block', fontSize: 12, fontWeight: 400 }}>
            默认关闭：跳过图谱阶段直接进入已完成；开启后抽取实体关系并入知识图谱
          </small>
        </span>
        <input
          type="checkbox"
          className="switch"
          role="switch"
          checked={value.enabled}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, enabled: e.target.checked })}
        />
      </div>
      <div
        style={{
          marginTop: 10,
          opacity: value.enabled ? undefined : '.5',
          pointerEvents: value.enabled && !disabled ? undefined : 'none',
        }}
      >
        <span className="label">实体类型</span>
        <div className="row wrap">
          {ENTITY_TYPE_OPTIONS.map((type) => (
            <span
              key={type}
              className={cn('chip', value.entityTypes.includes(type) && 'on')}
              role="button"
              tabIndex={0}
              onClick={() => toggleType(type)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') toggleType(type)
              }}
            >
              {type}
            </span>
          ))}
        </div>
      </div>
    </>
  )
}
