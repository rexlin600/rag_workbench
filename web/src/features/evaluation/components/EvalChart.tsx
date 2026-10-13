/** echarts 封装：init/dispose/resize + 主题色取自 CSS 变量（不硬编码颜色）。 */
import { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import { cn } from '@/lib/utils'

function cssVar(name: string): string {
  if (typeof window === 'undefined') return '#888'
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return v || '#888'
}

export const CHART_COLORS = {
  primary: () => cssVar('--primary'),
  info: () => cssVar('--info'),
  warn: () => cssVar('--warn'),
  ok: () => cssVar('--ok'),
  muted: () => cssVar('--muted-fg'),
  border: () => cssVar('--border'),
  card: () => cssVar('--card'),
}

export function EvalChart({
  option,
  height = 260,
  className,
  ariaLabel,
}: {
  option: echarts.EChartsOption
  height?: number
  className?: string
  ariaLabel?: string
}) {
  const hostRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<echarts.ECharts | null>(null)

  useEffect(() => {
    if (!hostRef.current) return
    const chart = echarts.init(hostRef.current)
    chartRef.current = chart
    const ro = new ResizeObserver(() => chart.resize())
    ro.observe(hostRef.current)
    return () => {
      ro.disconnect()
      chart.dispose()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    chartRef.current?.setOption(option, true)
  }, [option])

  return (
    <div
      ref={hostRef}
      role="img"
      aria-label={ariaLabel}
      className={cn('w-full', className)}
      style={{ height }}
    />
  )
}
