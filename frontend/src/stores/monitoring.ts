import { defineStore } from 'pinia'
import { ref } from 'vue'

import type { MonitoringMetric, TaskStatusItem } from '@/types/api'
import { mockMonitoringMetrics, mockTaskStatuses } from '@/utils/mock-data'

export const useMonitoringStore = defineStore('monitoring', () => {
  const metrics = ref<MonitoringMetric[]>(mockMonitoringMetrics)
  const tasks = ref<TaskStatusItem[]>(mockTaskStatuses)
  const series = ref(
    Array.from({ length: 24 }, (_, index) => ({
      time: `${String(index).padStart(2, '0')}:00`,
      latency: 70 + Math.round(Math.sin(index / 4) * 12 + index * 0.8),
      throughput: 1600 + Math.round(Math.cos(index / 5) * 120 + index * 25)
    }))
  )

  function refreshDashboard() {
    metrics.value = metrics.value.map((metric) => ({
      ...metric,
      trend: Number((metric.trend + (Math.random() * 2 - 1)).toFixed(1))
    }))
    tasks.value = tasks.value.map((task, index) => ({
      ...task,
      progress: Math.min(100, task.status === 'running' ? task.progress + 4 + index : task.progress),
      status: task.status === 'running' && task.progress > 92 ? 'success' : task.status,
      updated_at: new Date().toISOString()
    }))
  }

  return {
    metrics,
    tasks,
    series,
    refreshDashboard
  }
})
