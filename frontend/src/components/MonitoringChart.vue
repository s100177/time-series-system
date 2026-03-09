<template>
  <div ref="chartRef" class="chart-host chart-host--small" />
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps<{
  source: Array<{
    time: string
    latency: number
    throughput: number
  }>
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

function renderChart() {
  if (!chartRef.value) {
    return
  }

  chartInstance ??= echarts.init(chartRef.value)
  chartInstance.setOption({
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    grid: {
      left: 12,
      right: 12,
      top: 40,
      bottom: 12,
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: props.source.map((item) => item.time)
    },
    yAxis: [
      { type: 'value', name: 'Latency(ms)' },
      { type: 'value', name: 'Req/min' }
    ],
    series: [
      {
        name: '延迟',
        type: 'bar',
        data: props.source.map((item) => item.latency),
        itemStyle: { color: '#d62828' }
      },
      {
        name: '吞吐',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        data: props.source.map((item) => item.throughput),
        lineStyle: { color: '#003049', width: 3 },
        itemStyle: { color: '#003049' }
      }
    ]
  })
}

function resizeChart() {
  chartInstance?.resize()
}

watch(
  () => props.source,
  async () => {
    await nextTick()
    renderChart()
  },
  { deep: true }
)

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
