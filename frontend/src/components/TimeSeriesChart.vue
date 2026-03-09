<template>
  <div ref="chartRef" class="chart-host" />
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

import type { PredictionPoint } from '@/types/api'

const props = defineProps<{
  history: PredictionPoint[]
  forecast: PredictionPoint[]
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

const option = computed<echarts.EChartsOption>(() => {
  const historyXAxis = props.history.map((item) => item.ts)
  const forecastXAxis = props.forecast.map((item) => item.ts)
  const categories = [...historyXAxis, ...forecastXAxis]

  return {
    tooltip: {
      trigger: 'axis'
    },
    legend: {
      top: 0
    },
    grid: {
      left: 16,
      right: 16,
      top: 48,
      bottom: 16,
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
        name: '历史值',
        type: 'line',
        smooth: true,
        data: [
          ...props.history.map((item) => item.values.actual ?? Object.values(item.values)[0]),
          ...forecastXAxis.map(() => null)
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
        data: [
          ...historyXAxis.map(() => null),
          ...props.forecast.map((item) => item.values.forecast ?? Object.values(item.values)[0])
        ],
        lineStyle: {
          width: 3,
          color: '#f77f00'
        },
        itemStyle: {
          color: '#f77f00'
        }
      },
      {
        name: '上界',
        type: 'line',
        smooth: true,
        symbol: 'none',
        data: [...historyXAxis.map(() => null), ...props.forecast.map((item) => item.values.upper ?? null)],
        lineStyle: {
          width: 1,
          type: 'dashed',
          color: '#fcbf49'
        }
      },
      {
        name: '下界',
        type: 'line',
        smooth: true,
        symbol: 'none',
        areaStyle: {
          color: 'rgba(252, 191, 73, 0.15)'
        },
        data: [...historyXAxis.map(() => null), ...props.forecast.map((item) => item.values.lower ?? null)],
        lineStyle: {
          width: 1,
          type: 'dashed',
          color: '#fcbf49'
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
