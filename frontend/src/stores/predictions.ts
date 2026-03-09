import { defineStore } from 'pinia'
import { ref } from 'vue'

import { createPrediction } from '@/api/predictions'
import type { PredictionAcceptedData, PredictionPoint, PredictionRequestPayload } from '@/types/api'
import { mockPredictionSeries } from '@/utils/mock-data'

export interface PredictionChartData {
  history: PredictionPoint[]
  forecast: PredictionPoint[]
}

export const usePredictionStore = defineStore('predictions', () => {
  const loading = ref(false)
  const latestTask = ref<PredictionAcceptedData | null>(null)
  const chartData = ref<PredictionChartData>(mockPredictionSeries())
  const usingMock = ref(true)

  async function submitPrediction(payload: PredictionRequestPayload) {
    loading.value = true
    try {
      latestTask.value = await createPrediction(payload)
      chartData.value = mockPredictionSeries()
      usingMock.value = false
      return latestTask.value
    } catch {
      latestTask.value = {
        task_id: `predict_${Date.now()}`,
        status: 'queued',
        model_id: payload.model_id
      }
      chartData.value = mockPredictionSeries()
      usingMock.value = true
      return latestTask.value
    } finally {
      loading.value = false
    }
  }

  return {
    loading,
    latestTask,
    chartData,
    usingMock,
    submitPrediction
  }
})
