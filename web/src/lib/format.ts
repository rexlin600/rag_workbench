/** 数字/价格/时长/相对时间格式化（方案 A lib/format.ts）。
 * 价格口径（契约 R2 修订）：目录 cost 为原币 /1M tokens（currency 标注 USD/CNY），无换算。 */

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toLocaleString('zh-CN', { maximumFractionDigits: digits })
}

/** /1M tokens 单价直出展示（契约 CatalogModelCost 口径；currency 区分 $ / ¥）。 */
export function formatPricePerMillion(
  perMillion: number | null | undefined,
  currency: string | null | undefined = 'USD',
): string {
  const symbol = (currency || 'USD') === 'CNY' ? '¥' : '$'
  if (perMillion === null || perMillion === undefined) return '—'
  if (perMillion === 0) return `${symbol}0`
  if (perMillion < 0.01) return `<${symbol}0.01`
  return `${symbol}${perMillion.toLocaleString('en-US', { maximumFractionDigits: 2 })}`
}

export function formatCost(cost: number | null | undefined): string {
  if (cost === null || cost === undefined) return '—'
  if (cost === 0) return '$0'
  if (cost < 0.01) return '<$0.01'
  return `$${cost.toLocaleString('en-US', { maximumFractionDigits: 4 })}`
}

/** 相对时间：刚刚 / N 分钟前 / N 小时前 / 昨天 / N 天前 / 超过 30 天落日期。 */
export function formatRelativeTime(input: string | Date | null | undefined): string {
  if (!input) return '—'
  const date = typeof input === 'string' ? new Date(input) : input
  if (Number.isNaN(date.getTime())) return '—'
  const diffMs = Date.now() - date.getTime()
  const minutes = Math.floor(diffMs / 60_000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days === 1) return '昨天'
  if (days <= 30) return `${days} 天前`
  return formatDate(date)
}

/** 本地日期时间（D8：出参 UTC ISO，前端本地化显示）。 */
export function formatDate(input: string | Date | null | undefined): string {
  if (!input) return '—'
  const date = typeof input === 'string' ? new Date(input) : input
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('zh-CN', { hour12: false })
}

/** 秒 → 人类可读时长（ms 级任务耗时）。 */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return '—'
  if (seconds < 1) return `${Math.round(seconds * 1000)}ms`
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const minutes = Math.floor(seconds / 60)
  const rest = Math.round(seconds % 60)
  if (minutes < 60) return `${minutes}m${rest}s`
  const hours = Math.floor(minutes / 60)
  return `${hours}h${minutes % 60}m`
}

/** 分数显示（RAGAS 指标等）：null → —。 */
export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return value.toFixed(3)
}

/** 字节数。 */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(value >= 100 || unit === 0 ? 0 : 1)} ${units[unit]}`
}
