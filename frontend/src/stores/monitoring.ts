import { defineStore } from 'pinia'
import { ref } from 'vue'

import { listTasks } from '@/api/tasks'
import type { TaskItem } from '@/types/api'

export const useMonitoringStore = defineStore('monitoring', () => {
  const tasks = ref<TaskItem[]>([])
  const loading = ref(false)

  async function refreshDashboard() {
    loading.value = true
    try {
      const response = await listTasks({ page: 1, page_size: 20, sort_by: 'created_at', sort_order: 'desc' })
      tasks.value = response.items
    } finally {
      loading.value = false
    }
  }

  return {
    loading,
    tasks,
    refreshDashboard
  }
})
