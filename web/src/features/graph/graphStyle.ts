/** 图谱类型样式 / 主题取色 / 导出工具（features/graph 域内共享）。 */

export interface TypeStyle {
  /** 十六进制色（画布无法读 CSS 变量，运行时从语义 token 解析） */
  color: string
  shape: 'circle' | 'rect'
}

/** 类型样式持久化（契约无颜色/形状字段，前端配置随 localStorage 记忆）。 */
const STYLE_KEY = 'grwb-graph-type-style'

export function loadTypeStyles(): Record<string, TypeStyle> {
  try {
    const raw = localStorage.getItem(STYLE_KEY)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    if (parsed && typeof parsed === 'object') return parsed as Record<string, TypeStyle>
  } catch {
    /* 隐私模式 / 坏数据忽略 */
  }
  return {}
}

export function saveTypeStyles(map: Record<string, TypeStyle>): void {
  try {
    localStorage.setItem(STYLE_KEY, JSON.stringify(map))
  } catch {
    /* 隐私模式忽略 */
  }
}

/** 读取语义 token 当前主题下的值。 */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

let ctxCache: CanvasRenderingContext2D | null | undefined

/** 任意 CSS 颜色 → hex（canvas 解析；环境不支持该语法时返回 fallback）。 */
export function toHex(color: string, fallback = '#6f6f6f'): string {
  try {
    if (ctxCache === undefined) {
      const cv = document.createElement('canvas')
      cv.width = 1
      cv.height = 1
      ctxCache = cv.getContext('2d')
    }
    if (!ctxCache) return fallback
    ctxCache.fillStyle = '#000000'
    ctxCache.fillStyle = color
    const parsed = ctxCache.fillStyle
    if (typeof parsed !== 'string' || !parsed.startsWith('#')) return fallback
    if (parsed.length === 7) return parsed
    if (parsed.length === 4) {
      return '#' + [...parsed.slice(1)].map((c) => c + c).join('')
    }
    return fallback
  } catch {
    return fallback
  }
}

/** 语义调色板（与原型图例一致：primary/info/warn/ok/muted-fg）。 */
export function palette(): string[] {
  return ['--primary', '--info', '--warn', '--ok', '--muted-fg'].map((v) => toHex(cssVar(v)))
}

export function styleForType(
  custom: Record<string, TypeStyle>,
  orderedTypes: string[],
  label: string,
): TypeStyle {
  const hit = custom[label]
  if (hit?.color && (hit.shape === 'circle' || hit.shape === 'rect')) return hit
  const idx = Math.max(orderedTypes.indexOf(label), hashIndex(label))
  const colors = palette()
  return { color: colors[idx % colors.length] ?? '#6f6f6f', shape: 'circle' }
}

export function hashIndex(label: string): number {
  let h = 0
  for (let i = 0; i < label.length; i++) h = (h * 31 + label.charCodeAt(i)) | 0
  return Math.abs(h)
}

/** 度数 → 节点尺寸（直径；原型 r 12–22 → 尺寸 26–46）。 */
export function sizeForDegree(degree: number): number {
  return Math.min(46, 26 + Math.round(Math.sqrt(Math.max(degree, 0)) * 4))
}

/** hex → rgba()（画布边线半透明用，color-mix 不可用于 canvas）。 */
export function hexToRgba(hex: string, alpha: number): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex)
  if (!m) return `rgba(128,128,128,${alpha})`
  const n = Number.parseInt(m[1], 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`
}

/** 两色按比例混合（selected 填充：primary 10% + card）。 */
export function mixHex(a: string, b: string, ratio: number): string {
  const parse = (hex: string) => {
    const m = /^#([0-9a-f]{6})$/i.exec(hex)
    return m ? [Number.parseInt(m[1].slice(0, 2), 16), Number.parseInt(m[1].slice(2, 4), 16), Number.parseInt(m[1].slice(4, 6), 16)] : null
  }
  const ca = parse(a)
  const cb = parse(b)
  if (!ca || !cb) return a
  const mix = ca.map((v, i) => Math.round(v * ratio + cb[i] * (1 - ratio)))
  return '#' + mix.map((v) => v.toString(16).padStart(2, '0')).join('')
}

/** 画布样式 token 快照（G6 创建/重建时解析，深浅主题切换触发重建）。 */
export interface GraphTokens {
  card: string
  foreground: string
  mutedFg: string
  primary: string
  border: string
  warn: string
}

export function graphTokens(): GraphTokens {
  return {
    card: toHex(cssVar('--card'), '#ffffff'),
    foreground: toHex(cssVar('--foreground'), '#262626'),
    mutedFg: toHex(cssVar('--muted-fg'), '#6f6f6f'),
    primary: toHex(cssVar('--primary'), '#c76542'),
    border: toHex(cssVar('--border'), '#dddddd'),
    warn: toHex(cssVar('--warn'), '#d97706'),
  }
}

/** 触发浏览器下载。 */
export function downloadBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export function escapeXml(s: string): string {
  return s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

/** 导出 GraphML（含类型与形状属性）。 */
export function buildGraphML(
  libraryName: string,
  nodes: { id: string; label: string; type: string; shape: string; degree: number }[],
  edges: { id: string; source: string; target: string; label?: string }[],
): string {
  const nodeXml = nodes
    .map(
      (n) =>
        `    <node id="${escapeXml(n.id)}"><data key="d_label">${escapeXml(n.label)}</data><data key="d_type">${escapeXml(n.type)}</data><data key="d_shape">${escapeXml(n.shape)}</data><data key="d_degree">${n.degree}</data></node>`,
    )
    .join('\n')
  const edgeXml = edges
    .map(
      (e) =>
        `    <edge id="${escapeXml(e.id)}" source="${escapeXml(e.source)}" target="${escapeXml(e.target)}"><data key="d_rel">${escapeXml(e.label ?? '')}</data></edge>`,
    )
    .join('\n')
  return `<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
  <key id="d_label" for="node" attr.name="label" attr.type="string"/>
  <key id="d_type" for="node" attr.name="type" attr.type="string"/>
  <key id="d_shape" for="node" attr.name="shape" attr.type="string"/>
  <key id="d_degree" for="node" attr.name="degree" attr.type="int"/>
  <key id="d_rel" for="edge" attr.name="relation" attr.type="string"/>
  <graph id="${escapeXml(libraryName)}" edgedefault="directed">
${nodeXml}
${edgeXml}
  </graph>
</graphml>`
}
