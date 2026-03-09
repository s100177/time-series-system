import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { createModel, listModelCatalog, listModels } from '@/api/models'
import { createTrainingJob } from '@/api/predictions'
import type {
  Model,
  ModelCatalogItem,
  ModelCreatePayload,
  TrainAcceptedData,
  TrainingRequestPayload
} from '@/types/api'
import { mockModelCatalog, mockModels } from '@/utils/mock-data'

export const useModelStore = defineStore('models', () => {
  const models = ref<Model[]>([])
  const catalog = ref<ModelCatalogItem[]>([])
  const loading = ref(false)
  const usingMock = ref(false)

  const modelOptions = computed(() => models.value.map((model) => ({
    label: `${model.model_name} (${model.version_no})`,
    value: model.id
  })))

  async function fetchCatalog() {
    try {
      catalog.value = await listModelCatalog()
      usingMock.value = false
    } catch {
      catalog.value = mockModelCatalog
      usingMock.value = true
    }
  }

  async function fetchModels() {
    loading.value = true
    try {
      models.value = await listModels()
      usingMock.value = false
    } catch {
      models.value = mockModels
      usingMock.value = true
    } finally {
      loading.value = false
    }
  }

  async function addModel(payload: ModelCreatePayload) {
    loading.value = true
    try {
      const created = await createModel(payload)
      models.value = [created, ...models.value]
      usingMock.value = false
      return created
    } catch {
      const mockCreated: Model = {
        id: Date.now(),
        model_name: payload.model_name,
        model_type: payload.model_type,
        version_no: payload.version_no,
        status: 'registered',
        train_config: payload.train_config,
        created_at: new Date().toISOString()
      }
      models.value = [mockCreated, ...models.value]
      usingMock.value = true
      return mockCreated
    } finally {
      loading.value = false
    }
  }

  async function submitTraining(payload: TrainingRequestPayload): Promise<TrainAcceptedData> {
    try {
      return await createTrainingJob(payload)
    } catch {
      usingMock.value = true
      return {
        task_id: `train_${Date.now()}`,
        status: 'queued',
        model_id: payload.model_id,
        dataset_id: payload.dataset_id
      }
    }
  }

  return {
    models,
    catalog,
    loading,
    usingMock,
    modelOptions,
    fetchCatalog,
    fetchModels,
    addModel,
    submitTraining
  }
})
