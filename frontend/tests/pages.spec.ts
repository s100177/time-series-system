import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppLayout from '@/layouts/AppLayout.vue'
import DataManagementPage from '@/pages/DataManagementPage.vue'
import ModelConfigPage from '@/pages/ModelConfigPage.vue'
import PredictionVisualizationPage from '@/pages/PredictionVisualizationPage.vue'
import { useDatasetStore } from '@/stores/datasets'
import { useModelStore } from '@/stores/models'
import { usePredictionStore } from '@/stores/predictions'
import { mockDatasets, mockModelCatalog, mockModels } from '@/utils/mock-data'

vi.mock('echarts', () => ({
  init: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn()
  })
}))

vi.mock('@/api/auth', () => ({
  fetchAccessToken: vi.fn(async () => ({ access_token: 'jwt-token', token_type: 'bearer' }))
}))

vi.mock('@/api/datasets', () => ({
  listDatasets: vi.fn(async () => ({
    items: mockDatasets,
    page: 1,
    page_size: 20,
    total: mockDatasets.length
  })),
  createDataset: vi.fn(async (payload) => ({
    id: 99,
    description: payload.description ?? null,
    status: 'uploaded',
    created_at: '2026-03-10T00:00:00Z',
    ...payload
  }))
}))

vi.mock('@/api/models', () => ({
  listModelCatalog: vi.fn(async () => mockModelCatalog),
  listModels: vi.fn(async () => mockModels),
  createModel: vi.fn(async (payload) => ({
    id: 77,
    status: 'registered',
    created_at: '2026-03-10T00:00:00Z',
    ...payload
  }))
}))

vi.mock('@/api/predictions', () => ({
  createTrainingJob: vi.fn(async (payload) => ({
    task_id: 'train_123',
    status: 'queued',
    model_id: payload.model_id,
    dataset_id: payload.dataset_id
  })),
  createPrediction: vi.fn(async (payload) => ({
    task_id: 'predict_123',
    status: 'queued',
    model_id: payload.model_id
  }))
}))

describe('Main pages', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  it('creates a dataset from the data management page', async () => {
    const pinia = createPinia()
    const wrapper = mount(DataManagementPage, {
      global: {
        plugins: [pinia]
      }
    })

    await flushPromises()
    await wrapper.find('input[placeholder="例如：华东电网负荷数据"]').setValue('新区负荷数据')
    await wrapper.find('textarea').setValue('用于集成测试')
    await wrapper.find('input[placeholder="多个字段用逗号分隔，例如 load,temperature"]').setValue('load,temp')
    await wrapper.find('button.el-button--primary').trigger('click')
    await flushPromises()

    const datasetStore = useDatasetStore(pinia)
    expect(datasetStore.total).toBeGreaterThan(0)
    expect(datasetStore.latestDatasets[0]?.name).toBe('新区负荷数据')
    expect(wrapper.text()).toContain('数据资产总览')
  })

  it('registers a model and submits a training job', async () => {
    const pinia = createPinia()
    const wrapper = mount(ModelConfigPage, {
      global: {
        plugins: [pinia]
      }
    })

    await flushPromises()
    const modelStore = useModelStore(pinia)
    const datasetStore = useDatasetStore(pinia)

    expect(modelStore.catalog).toHaveLength(2)
    expect(datasetStore.latestDatasets.length).toBeGreaterThan(0)

    await modelStore.addModel({
      model_name: '集成测试模型',
      model_type: 'informer',
      version_no: 'v2.0.0',
      train_config: { epochs: 5 }
    })
    const task = await modelStore.submitTraining({
      model_id: modelStore.models[0].id,
      dataset_id: datasetStore.latestDatasets[0].id,
      train_config: { epochs: 5 }
    })

    expect(modelStore.models[0]?.model_name).toBe('集成测试模型')
    expect(task.task_id).toBe('train_123')
    expect(wrapper.text()).toContain('模型注册与训练')
  })

  it('submits a prediction request and keeps chart data available', async () => {
    const pinia = createPinia()
    const wrapper = mount(PredictionVisualizationPage, {
      global: {
        plugins: [pinia]
      }
    })

    await flushPromises()
    const modelStore = useModelStore(pinia)
    const predictionStore = usePredictionStore(pinia)

    const task = await predictionStore.submitPrediction({
      model_id: modelStore.models[0].id,
      dataset_id: 1,
      series: [{ ts: '2026-03-10T00:00:00Z', values: { load: 10 } }],
      predict_config: { horizon: 24 }
    })

    expect(task.task_id).toBe('predict_123')
    expect(predictionStore.chartData.history.length).toBeGreaterThan(0)
    expect(wrapper.text()).toContain('实时预测请求')
  })

  it('renders layout and refreshes auth token for navigation shell', async () => {
    const pinia = createPinia()
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        {
          path: '/',
          component: AppLayout,
          children: [{ path: '', component: DataManagementPage, meta: { title: '数据上传与管理' } }]
        }
      ]
    })
    router.push('/')
    await router.isReady()

    const wrapper = mount(AppLayout, {
      global: {
        plugins: [pinia, router]
      }
    })

    await flushPromises()
    expect(localStorage.getItem('ts-token')).toBe('jwt-token')
    expect(wrapper.text()).toContain('时序预测系统')
    expect(wrapper.text()).toContain('刷新令牌')
  })
})
