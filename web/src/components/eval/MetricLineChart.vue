<template>
  <div class="chart-wrap">
    <div v-if="title" class="chart-title">{{ title }}</div>
    <Line :data="chartData" :options="chartOptions" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler
)

interface Dataset {
  label: string
  data: (number | null)[]
  color?: string
}

const MAX_VISIBLE = 20

const props = withDefaults(defineProps<{
  labels: string[]
  datasets: Dataset[]
  title?: string
  yMax?: number
  yMin?: number
  yStep?: number
  /** 精确刻度值（不等距时使用），优先级高于自动刻度 */
  yTicks?: number[]
  /** 按数据范围自动推导 y 轴范围与步长（默认开启；指标为 [0,1] 分数，范围夹在 0–1） */
  yAuto?: boolean
}>(), {
  yMax: 1,
  yMin: 0,
  yStep: 0.2,
  yAuto: true,
})

// Heckbert nice-number 刻度：以数据实际范围推导直观步长（约 5~6 条刻度）
const autoScale = computed(() => {
  if (!props.yAuto || props.yTicks?.length) return null
  const vals = props.datasets.flatMap(ds => ds.data.filter((v): v is number => v != null))
  if (!vals.length) return null
  const dMin = Math.min(...vals)
  const dMax = Math.max(...vals)
  if (dMin === dMax) {
    const lo = Math.max(0, Number((dMin - 0.05).toFixed(2)))
    const hi = Math.min(1, Number((dMax + 0.05).toFixed(2)))
    return { min: lo, max: hi, ticks: [lo, hi] }
  }
  const niceNum = (x: number, round: boolean) => {
    const exp = Math.floor(Math.log10(x))
    const base = Math.pow(10, exp)
    const f = x / base
    const nf = round
      ? (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10)
      : (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10)
    return nf * base
  }
  const step = niceNum(niceNum(dMax - dMin, false) / 5, true)
  const lo = Math.max(0, Number((Math.floor(dMin / step) * step).toFixed(2)))
  let hi = Math.min(1, Number((Math.ceil(dMax / step) * step).toFixed(2)))
  if (hi < dMax) hi = 1
  const i0 = Math.round(lo / step)
  const i1 = Math.round(hi / step)
  const ticks: number[] = []
  for (let i = i0; i <= i1; i++) ticks.push(Number((i * step).toFixed(2)))
  return { min: lo, max: hi, ticks }
})

const yTicksExact = computed<number[] | null>(() => {
  if (props.yTicks?.length) return props.yTicks
  return autoScale.value?.ticks ?? null
})

const COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

// 截取最近 MAX_VISIBLE 条
const visibleCount = computed(() => Math.min(props.labels.length, MAX_VISIBLE))
const slicedLabels = computed(() => props.labels.slice(-visibleCount.value))
const slicedDatasets = computed(() =>
  props.datasets.map(ds => ({ ...ds, data: ds.data.slice(-visibleCount.value) }))
)

const chartData = computed(() => ({
  labels: slicedLabels.value,
  datasets: slicedDatasets.value.map((ds, i) => ({
    label: ds.label,
    data: ds.data,
    borderColor: ds.color ?? COLORS[i % COLORS.length],
    backgroundColor: (ds.color ?? COLORS[i % COLORS.length]) + '22',
    borderWidth: 1.5,
    tension: 0.3,
    fill: false,
    spanGaps: true,
    pointRadius: slicedLabels.value.length > 12 ? 2 : 4,
    pointHoverRadius: 5,
  })),
}))

const chartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: {
    legend: { position: 'bottom' as const, labels: { boxWidth: 12, font: { size: 11 } } },
    tooltip: {
      mode: 'index' as const,
      intersect: false,
      callbacks: {
        label: (ctx: any) => {
          const v = ctx.raw as number | null
          return ` ${ctx.dataset.label}: ${v != null ? v.toFixed(3) : '—'}`
        },
      },
    },
  },
  scales: {
    x: {
      ticks: {
        font: { size: 11 },
        // 名称横向展示，放不下时由 autoSkip 自动抽稀
        maxRotation: 0,
        minRotation: 0,
        autoSkip: true,
        maxTicksLimit: 15,
      },
      grid: { display: false },
    },
    y: {
      min: autoScale.value?.min ?? props.yMin,
      max: autoScale.value?.max ?? props.yMax,
      ticks: {
        font: { size: 11 },
        stepSize: props.yStep,
        // 消除 0.05 步长的浮点尾数（如 0.6500000000000001）
        callback: (v: any) => Number(Number(v).toFixed(2)).toString(),
      },
      grid: { color: '#f0f0f0' },
      // 精确刻度（自动推导或外部指定），保证网格线与标签一一对应
      ...(yTicksExact.value
        ? { afterBuildTicks: (axis: any) => { axis.ticks = yTicksExact.value!.map(v => ({ value: v })) } }
        : {}),
    },
  },
}))
</script>

<style scoped>
.chart-wrap {
  position: relative;
  height: 100%;
}
.chart-title {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--c-text-2, #6b7280);
  margin-bottom: 6px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
</style>
