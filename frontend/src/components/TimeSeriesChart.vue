<template>
  <div ref="chartRef" class="chart-host" />
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

import type { RealtimePredictionPoint, RealtimeSeriesPoint } from '@/types/api'

const props = defineProps<{
  history: RealtimeSeriesPoint[]
  predictions: RealtimePredictionPoint[]
  targetKey: string
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

const option = computed<echarts.EChartsOption>(() => {
  const historyXAxis = props.history.map((item) => item.timestamp)
  const predictionXAxis = props.predictions.map((item) => item.timestamp)
  const categories = [...historyXAxis, ...predictionXAxis]

  return {
    tooltip: {
      trigger: 'axis'
    },
    legend: {
      top: 0
    },
    dataZoom: [
      { type: 'inside', start: 0, end: 100 },
      { start: 0, end: 100 }
    ],
    grid: {
      left: 16,
      right: 16,
      top: 48,
      bottom: 56,
      containLabel: true
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: categories,
      axisLabel: {
        formatter: (value: string) => value.slice(11, 16)
      }
    },
    yAxis: {
      type: 'value',
      splitLine: {
        lineStyle: {
          color: 'rgba(20, 33, 61, 0.1)'
        }
      }
    },
    series: [
      {
        name: '真实值',
        type: 'line',
        smooth: true,
        data: [
          ...props.history.map((item) => item.values[props.targetKey] ?? Object.values(item.values)[0] ?? null),
          ...predictionXAxis.map(() => null)
        ],
        lineStyle: {
          width: 3,
          color: '#14213d'
        },
        itemStyle: {
          color: '#14213d'
        }
      },
      {
        name: '预测值',
        type: 'line',
        smooth: true,
        data: [...historyXAxis.map(() => null), ...props.predictions.map((item) => item.value)],
        lineStyle: {
          width: 3,
          color: '#f77f00'
        },
        itemStyle: {
          color: '#f77f00'
        }
      }
    ]
  }
})

function renderChart() {
  if (!chartRef.value) {
    return
  }

  chartInstance ??= echarts.init(chartRef.value)
  chartInstance.setOption(option.value)
}

function resizeChart() {
  chartInstance?.resize()
}

watch(option, async () => {
  await nextTick()
  renderChart()
})

onMounted(() => {
  renderChart()
  window.addEventListener('resize', resizeChart)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chartInstance?.dispose()
  chartInstance = null
})
</script>
