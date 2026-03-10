<template>
  <div ref="chartRef" class="chart-host chart-host--small" />
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps<{
  points: Array<{ ts: string; value: number }>
  title?: string
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

const option = computed<echarts.EChartsOption>(() => ({
  title: props.title ? { text: props.title, left: 8, top: 6, textStyle: { fontSize: 12 } } : undefined,
  tooltip: { trigger: 'axis' },
  dataZoom: [
    { type: 'inside', start: 0, end: 100 },
    { start: 0, end: 100 }
  ],
  grid: {
    left: 16,
    right: 16,
    top: props.title ? 40 : 20,
    bottom: 52,
    containLabel: true
  },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: props.points.map((item) => item.ts),
    axisLabel: {
      formatter: (value: string) => value.slice(5, 16)
    }
  },
  yAxis: {
    type: 'value'
  },
  series: [
    {
      type: 'line',
      smooth: true,
      data: props.points.map((item) => item.value),
      lineStyle: {
        width: 2,
        color: '#0077b6'
      },
      itemStyle: {
        color: '#0077b6'
      },
      areaStyle: {
        color: 'rgba(0, 119, 182, 0.12)'
      }
    }
  ]
}))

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
