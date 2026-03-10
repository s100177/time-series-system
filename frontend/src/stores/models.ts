import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { getModelTypes, listModelVersions } from '@/api/models'
import type { ModelTypeItem, ModelVersionItem } from '@/types/api'

export const useModelStore = defineStore('models', () => {
  const modelVersions = ref<ModelVersionItem[]>([])
  const modelTypes = ref<ModelTypeItem[]>([])
  const loading = ref(false)

  const modelOptions = computed(() => {
    return modelVersions.value.map((version) => {
      const id = version.version_id ?? version.id ?? 0
      const label = `${version.model_type} ${version.version_no ?? ''}`.trim()
      return { label, value: id }
    })
  })

  async function fetchModelTypes() {
    modelTypes.value = await getModelTypes()
  }

  async function fetchModelVersions(page = 1, pageSize = 20) {
    loading.value = true
    try {
      const response = await listModelVersions({ page, page_size: pageSize })
      modelVersions.value = response.items
    } finally {
      loading.value = false
    }
  }

  return {
    loading,
    modelOptions,
    modelTypes,
    modelVersions,
    fetchModelTypes,
    fetchModelVersions
  }
})
