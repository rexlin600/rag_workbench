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
  fullLabels?: string[]  // tooltip 全名，与 data 对应
  color?: string
}

const MAX_VISIBLE = 20

const props = withDefaults(defineProps<{
  labels: string[]
  datasets: Dataset[]
  title?: string
  yMax?: number
}>(), {
  yMax: 1,
})

const COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

// 截取最近 MAX_VISIBLE 条
const visibleCount = computed(() => Math.min(props.labels.length, MAX_VISIBLE))
const slicedLabels = computed(() => props.labels.slice(-visibleCount.value))
const slicedDatasets = computed(() =>
  props.datasets.map(ds => ({ ...ds, data: ds.data.slice(-visibleCount.value) }))
)

const rotate = computed(() => slicedLabels.value.length > 6 ? 40 : 0)

const chartData = computed(() => ({
  labels: slicedLabels.value,
  datasets: slicedDatasets.value.map((ds, i) => ({
    label: ds.label,
    data: ds.data,
    borderColor: ds.color ?? COLORS[i % COLORS.length],
    backgroundColor: (ds.color ?? COLORS[i % COLORS.length]) + '22',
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
        maxRotation: rotate.value,
        minRotation: rotate.value,
        autoSkip: true,
        maxTicksLimit: 15,
      },
      grid: { display: false },
    },
    y: {
      min: 0,
      max: props.yMax,
      ticks: { font: { size: 11 }, stepSize: 0.2 },
      grid: { color: '#f0f0f0' },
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
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2, #6b7280);
  margin-bottom: 6px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
</style>
