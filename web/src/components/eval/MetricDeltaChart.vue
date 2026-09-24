<template>
  <div class="delta-wrap">
    <Bar :data="chartData" :options="chartOptions" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Bar } from 'vue-chartjs'
import {
  Chart as ChartJS,
  BarElement,
  CategoryScale,
  LinearScale,
  Tooltip,
} from 'chart.js'

ChartJS.register(BarElement, CategoryScale, LinearScale, Tooltip)

const UP_COLOR = '#10b981'
const DOWN_COLOR = '#ef4444'

const props = defineProps<{
  labels: string[]
  /** 对比基准（较早一次运行）名称 */
  baselineLabel: string
  /** 当前（较新一次运行）名称 */
  currentLabel: string
  baselineValues: (number | null)[]
  currentValues: (number | null)[]
}>()

const deltas = computed<(number | null)[]>(() =>
  props.labels.map((_, i) => {
    const b = props.baselineValues[i]
    const c = props.currentValues[i]
    return b != null && c != null ? c - b : null
  })
)

const chartData = computed(() => ({
  labels: props.labels,
  datasets: [
    {
      label: '指标差值',
      data: deltas.value,
      backgroundColor: deltas.value.map(v => (v == null ? '#d1d5db' : v >= 0 ? UP_COLOR : DOWN_COLOR)),
      borderRadius: 4,
      maxBarThickness: 22,
      categoryPercentage: 0.7,
    },
  ],
}))

// x 轴关于 0 对称，保证升降幅度视觉可比
const symmetricBound = computed(() => {
  const mags = deltas.value.filter((v): v is number => v != null).map(Math.abs)
  const max = mags.length ? Math.max(...mags) : 0
  return Math.max(Math.ceil(max * 1.2 * 100) / 100, 0.02)
})

const fmt = (v: number | null) => (v == null ? '—' : (v > 0 ? '+' : '') + v.toFixed(3))

const chartOptions = computed(() => ({
  indexAxis: 'y' as const,
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        label: (ctx: any) => {
          const i = ctx.dataIndex as number
          const b = props.baselineValues[i]
          const c = props.currentValues[i]
          return [
            ` ${props.currentLabel}: ${c != null ? c.toFixed(3) : '—'}`,
            ` ${props.baselineLabel}: ${b != null ? b.toFixed(3) : '—'}`,
            ` 差值: ${fmt(ctx.raw as number | null)}`,
          ]
        },
      },
    },
  },
  scales: {
    x: {
      min: -symmetricBound.value,
      max: symmetricBound.value,
      ticks: {
        font: { size: 10 },
        callback: (v: any) => (typeof v === 'number' ? (v > 0 ? '+' : '') + v.toFixed(2) : v),
      },
      grid: {
        color: (ctx: any) => (ctx.tick?.value === 0 ? '#9ca3af' : '#f3f4f6'),
      },
    },
    y: {
      ticks: { font: { size: 11 } },
      grid: { display: false },
    },
  },
}))
</script>

<style scoped>
.delta-wrap {
  position: relative;
  height: 100%;
}
</style>
