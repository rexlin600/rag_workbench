<template>
  <div class="radar-wrap">
    <div v-if="title" class="chart-title">{{ title }}</div>
    <Radar :data="chartData" :options="chartOptions" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Radar } from 'vue-chartjs'
import {
  Chart as ChartJS,
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend,
} from 'chart.js'

ChartJS.register(RadialLinearScale, PointElement, LineElement, Filler, Tooltip, Legend)

export interface RadarDataset {
  label: string
  values: (number | null)[]
  color?: string
}

const LABELS = [
  ['忠实度', 'Faithfulness'],
  ['答案相关性', 'Ans Relevancy'],
  ['上下文精确率', 'Ctx Precision'],
  ['上下文召回率', 'Ctx Recall'],
  ['答案正确性', 'Ans Correctness'],
]
const PALETTE = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#3b82f6']

const props = defineProps<{
  datasets: RadarDataset[]
  title?: string
}>()

const chartData = computed(() => ({
  labels: LABELS,
  datasets: props.datasets.map((ds, i) => {
    const c = ds.color ?? PALETTE[i % PALETTE.length]
    return {
      label: ds.label,
      data: ds.values.map(v => v ?? 0),
      backgroundColor: c + '28',
      borderColor: c,
      pointBackgroundColor: c,
      pointRadius: 4,
      borderWidth: 2,
    }
  }),
}))

const chartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: props.datasets.length > 1,
      position: 'bottom' as const,
      labels: { boxWidth: 10, font: { size: 11 } },
    },
    tooltip: {
      callbacks: {
        label: (ctx: any) => ` ${ctx.dataset.label}: ${(ctx.raw as number).toFixed(3)}`,
      },
    },
  },
  scales: {
    r: {
      min: 0,
      max: 1,
      ticks: { stepSize: 0.2, font: { size: 10 }, backdropColor: 'transparent' },
      pointLabels: { font: { size: 11 } },
      grid: { color: '#e5e7eb' },
      angleLines: { color: '#e5e7eb' },
    },
  },
}))
</script>

<style scoped>
.radar-wrap {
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
