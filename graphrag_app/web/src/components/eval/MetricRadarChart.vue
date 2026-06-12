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

const props = withDefaults(defineProps<{
  values: (number | null)[]
  title?: string
}>(), {})

const LABELS = ['Faithfulness', 'Answer\nRelevancy', 'Context\nPrecision', 'Context\nRecall', 'Answer\nCorrectness']

const chartData = computed(() => ({
  labels: LABELS,
  datasets: [{
    label: '评测得分',
    data: props.values.map(v => v ?? 0),
    backgroundColor: 'rgba(99,102,241,0.15)',
    borderColor: '#6366f1',
    pointBackgroundColor: '#6366f1',
    pointRadius: 4,
    borderWidth: 2,
  }],
}))

const chartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        label: (ctx: any) => ` ${(ctx.raw as number).toFixed(3)}`,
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
  height: 220px;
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
