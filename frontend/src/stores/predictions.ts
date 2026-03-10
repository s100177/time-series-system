import { defineStore } from 'pinia'
import { ref } from 'vue'

import { realtime } from '@/api/predictions'
import type { RealtimePredictPayload, RealtimePredictResult } from '@/types/api'

export const usePredictionStore = defineStore('predictions', () => {
  const loading = ref(false)
  const latestResult = ref<RealtimePredictResult | null>(null)

  async function submitPrediction(payload: RealtimePredictPayload) {
    loading.value = true
    try {
      latestResult.value = await realtime(payload)
      return latestResult.value
    } finally {
      loading.value = false
    }
  }

  return {
    loading,
    latestResult,
    submitPrediction
  }
})
