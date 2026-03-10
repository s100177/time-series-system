<template>
  <div ref="chartRef" class="chart-host chart-host--small" />
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps<{
  losses: number[]
}>()

const chartRef = ref<HTMLDivElement | null>(null)
let chartInstance: echarts.ECharts | null = null

const option = computed<echarts.EChartsOption>(() => ({
  tooltip: { trigger: 'axis' },
  grid: {
    left: 16,
    right: 16,
    top: 24,
    bottom: 24,
    containLabel: true
  },
  xAxis: {
    type: 'category',
    data: props.losses.map((_, idx) => String(idx + 1)),
    name: 'Epoch'
  },
  yAxis: {
    type: 'value',
    name: 'Loss'
  },
  series: [
    {
      name: 'Loss',
      type: 'line',
      smooth: true,
      data: props.losses,
      lineStyle: {
        width: 3,
        color: '#d62828'
      },
      itemStyle: {
        color: '#d62828'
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
