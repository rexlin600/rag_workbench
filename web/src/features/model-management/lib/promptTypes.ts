/**
 * 提示词模板类型元数据（draft Prompt schema：template_type 为整数编码）。
 * 标签与后端唯一权威来源对齐，勿在前端另行发明编码：
 * - 名称字典：foundation/domains/ai_config/schemas/dto/prompt_template_dto.py TEMPLATE_TYPE_CHOICES（1-20）
 * - 参数契约：foundation/utils/template_params.py TEMPLATE_TYPE_SPECS（含 22 图谱关键词）
 * 未知编码回退灰色胶囊（显示「类型 N」），列表仍可见、可筛选（按模板名搜索）。
 */

export interface PromptTypeMeta {
  /** 契约 template_type 编码 */
  code: number
  /** 前端标识（URL 筛选值） */
  key: string
  label: string
  cls: 'blue' | 'violet' | 'green' | 'orange' | 'gray' | 'cyan' | 'rose'
}

export const PROMPT_TYPES: PromptTypeMeta[] = [
  { code: 1, key: 'rag', label: 'RAG查询', cls: 'blue' },
  { code: 2, key: 'plan', label: '规划检索', cls: 'green' },
  { code: 3, key: 'hyde', label: 'HyDE', cls: 'cyan' },
  { code: 4, key: 'rerank', label: '重排序', cls: 'rose' },
  { code: 5, key: 'summary', label: '内容摘要', cls: 'orange' },
  { code: 6, key: 'expand', label: '查询扩展', cls: 'cyan' },
  { code: 7, key: 'decompose', label: '查询分解', cls: 'violet' },
  { code: 8, key: 'code_qa', label: '编程问答', cls: 'blue' },
  { code: 9, key: 'translate', label: '文本翻译', cls: 'green' },
  { code: 10, key: 'refine', label: '答案精炼', cls: 'orange' },
  { code: 11, key: 'format', label: '格式转换', cls: 'gray' },
  { code: 12, key: 'intent', label: '意图识别', cls: 'violet' },
  { code: 13, key: 'doc_classify', label: '文档分级', cls: 'gray' },
  { code: 14, key: 'optimize', label: '提示词优化', cls: 'rose' },
  { code: 15, key: 'compress', label: '上下文压缩', cls: 'cyan' },
  { code: 16, key: 'direct', label: '直接生成', cls: 'blue' },
  { code: 17, key: 'profile', label: '用户画像提炼', cls: 'violet' },
  { code: 18, key: 'memory', label: '长期记忆抽取', cls: 'green' },
  { code: 19, key: 'graph_extract', label: '图谱抽取', cls: 'rose' },
  { code: 20, key: 'ragas', label: 'RAGAS评测', cls: 'orange' },
  { code: 22, key: 'graph_keyword', label: '图谱关键词', cls: 'violet' },
]

const BY_CODE = new Map(PROMPT_TYPES.map((t) => [t.code, t]))

export function promptTypeMeta(code: number | null | undefined): PromptTypeMeta {
  if (code === null || code === undefined) return PROMPT_TYPES[0]
  return BY_CODE.get(code) ?? { code, key: `type-${code}`, label: `类型 ${code}`, cls: 'gray' }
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
