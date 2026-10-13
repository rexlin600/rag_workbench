/**
 * 提示词模板类型元数据（draft Prompt schema：template_type 为 1-30 的整数编码，
 * 前端按 1-10 映射原型 prompt-templates.html 的 10 类型胶囊；未知编码回退灰色胶囊）。
 */

export interface PromptTypeMeta {
  /** 契约 template_type 编码 */
  code: number
  /** 前端标识（URL 筛选值） */
  key: string
  label: string
  cls: 'blue' | 'violet' | 'green' | 'orange' | 'gray' | 'cyan' | 'rose'
  /** 该类型需同时维护用户提示词（系统 + 用户双段） */
  duo: boolean
}

export const PROMPT_TYPES: PromptTypeMeta[] = [
  { code: 1, key: 'rag', label: 'RAG 问答', cls: 'blue', duo: true },
  { code: 2, key: 'intent', label: '意图路由', cls: 'violet', duo: false },
  { code: 3, key: 'plan', label: '检索规划', cls: 'green', duo: false },
  { code: 4, key: 'rewrite', label: '查询改写', cls: 'cyan', duo: false },
  { code: 5, key: 'scoring', label: '评分准则', cls: 'orange', duo: false },
  { code: 6, key: 'extract', label: '抽取模板', cls: 'rose', duo: false },
  { code: 7, key: 'graph', label: '图谱摘要', cls: 'violet', duo: false },
  { code: 8, key: 'rerank', label: '重排说明', cls: 'rose', duo: false },
  { code: 9, key: 'table', label: '表格问答', cls: 'blue', duo: true },
  { code: 10, key: 'guide', label: '用户引导', cls: 'gray', duo: false },
]

const BY_CODE = new Map(PROMPT_TYPES.map((t) => [t.code, t]))

export function promptTypeMeta(code: number | null | undefined): PromptTypeMeta {
  if (code === null || code === undefined) return PROMPT_TYPES[9]
  return BY_CODE.get(code) ?? { code, key: `type-${code}`, label: `类型 ${code}`, cls: 'gray', duo: false }
}

/** 语言编码：1=中文 2=英文 3=多语言（draft Prompt schema language 字段）。 */
export function promptLanguageLabel(language: number | null | undefined): string {
  switch (language) {
    case 1:
      return '中文'
    case 2:
      return 'English'
    case 3:
      return '多语言'
    default:
      return '中文'
  }
}

/** 从提示词文本提取 {{var}} 变量（保序去重）。 */
export function extractTemplateVars(...texts: Array<string | null | undefined>): string[] {
  const out: string[] = []
  for (const text of texts) {
    if (!text) continue
    for (const m of text.match(/\{\{[^}]+\}\}/g) ?? []) {
      if (!out.includes(m)) out.push(m)
    }
  }
  return out
}

/** 模板标识码：模板名 → 合法 template_code（小写、非字母数字转 -，截 64）。 */
export function slugifyTemplateCode(name: string): string {
  const code = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fa5]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return (code || 'template').slice(0, 64)
}

/** 版本号自增：v3 → v4（非 v 前缀回退 v2）。 */
export function nextVersion(version: string | null | undefined): string {
  const m = (version ?? '').match(/v(\d+)/i)
  return m ? `v${Number.parseInt(m[1], 10) + 1}` : 'v2'
}
