<template>
  <div ref="chartRef" class="chart-host chart-host--medium" />
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

import type { ModelVersionCompareItem } from '@/types/api'

const props = defineProps<{
  models: ModelVersionCompareItem[]
  primaryMetric: string
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

const chartOption = computed<echarts.EChartsOption>(() => {
  const metricNames = ['mse', 'mae', 'mape', 'rmse']
  const seriesData = metricNames.map((metric) => {
    return {
      name: metric.toUpperCase(),
      type: 'bar',
      data: props.models.map((m) => m.metrics[metric] ?? 0),
      emphasis: {
        focus: 'series'
      }
    }
  })

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' }
    },
    legend: {
      data: metricNames.map((m) => m.toUpperCase()),
      top: 0
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      top: 60,
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: props.models.map((m) => `${m.model_name}\n(v${m.version_no})`),
      axisLabel: {
        rotate: 0,
        interval: 0
      }
    },
    yAxis: {
      type: 'value',
      name: 'Metric Value'
    },
    series: seriesData
  }
})

function renderChart() {
  if (!chartRef.value) {
    return
  }

  chartInstance ??= echarts.init(chartRef.value)
  chartInstance.setOption(chartOption.value)
}

function resizeChart() {
  chartInstance?.resize()
}

watch(chartOption, async () => {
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

<style scoped lang="scss">
.chart-host {
  width: 100%;
  min-height: 350px;
}

.chart-host--medium {
  min-height: 400px;
}
</style>
