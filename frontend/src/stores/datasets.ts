import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { listDatasets } from '@/api/datasets'
import type { Dataset } from '@/types/api'

export const useDatasetStore = defineStore('datasets', () => {
  const datasets = ref<Dataset[]>([])
  const total = ref(0)
  const loading = ref(false)

  const latestDatasets = computed(() => {
    return datasets.value.slice().sort((a, b) => {
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    })
  })

  async function fetchDatasets(page = 1, pageSize = 20) {
    loading.value = true
    try {
      const response = await listDatasets({ page, page_size: pageSize })
      datasets.value = response.items
      total.value = response.total
    } finally {
      loading.value = false
    }
  }

  return {
    datasets,
    total,
    loading,
    latestDatasets,
    fetchDatasets
  }
})
