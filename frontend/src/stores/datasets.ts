import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { createDataset, listDatasets } from '@/api/datasets'
import type { Dataset, DatasetCreatePayload } from '@/types/api'
import { mockDatasets } from '@/utils/mock-data'

export const useDatasetStore = defineStore('datasets', () => {
  const datasets = ref<Dataset[]>([])
  const total = ref(0)
  const loading = ref(false)
  const usingMock = ref(false)

  const latestDatasets = computed(() => datasets.value.slice().sort((a, b) => {
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  }))

  async function fetchDatasets(page = 1, pageSize = 20) {
    loading.value = true
    try {
      const response = await listDatasets(page, pageSize)
      datasets.value = response.items
      total.value = response.total
      usingMock.value = false
    } catch {
      datasets.value = mockDatasets
      total.value = mockDatasets.length
      usingMock.value = true
    } finally {
      loading.value = false
    }
  }

  async function addDataset(payload: DatasetCreatePayload) {
    loading.value = true
    try {
      const created = await createDataset(payload)
      datasets.value = [created, ...datasets.value]
      total.value += 1
      usingMock.value = false
      return created
    } catch {
      const mockCreated: Dataset = {
        id: Date.now(),
        name: payload.name,
        description: payload.description ?? null,
        time_column: payload.time_column,
        target_columns: payload.target_columns,
        frequency: payload.frequency,
        status: 'uploaded',
        created_at: new Date().toISOString()
      }
      datasets.value = [mockCreated, ...datasets.value]
      total.value += 1
      usingMock.value = true
      return mockCreated
    } finally {
      loading.value = false
    }
  }

  return {
    datasets,
    total,
    loading,
    usingMock,
    latestDatasets,
    fetchDatasets,
    addDataset
  }
})
