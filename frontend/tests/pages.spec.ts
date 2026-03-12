import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import ModelConfigPage from '@/pages/ModelConfigPage.vue'
import PredictionVisualizationPage from '@/pages/PredictionVisualizationPage.vue'
import TaskCenterPage from '@/pages/TaskCenterPage.vue'

const mocks = vi.hoisted(() => ({
  getModelTypes: vi.fn(),
  listTrainingJobs: vi.fn(),
  createTrainingJob: vi.fn(),
  listModelVersions: vi.fn(),
  realtime: vi.fn(),
  listTasks: vi.fn(),
  getTask: vi.fn(),
  cancelTask: vi.fn(),
  retryTask: vi.fn()
}))

vi.mock('echarts', () => ({
  init: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn()
  })
}))

vi.mock('@/api/models', () => ({
  getModelTypes: mocks.getModelTypes,
  listTrainingJobs: mocks.listTrainingJobs,
  createTrainingJob: mocks.createTrainingJob,
  listModelVersions: mocks.listModelVersions
}))

vi.mock('@/api/predictions', () => ({
  realtime: mocks.realtime
}))

vi.mock('@/api/tasks', () => ({
  listTasks: mocks.listTasks,
  getTask: mocks.getTask,
  cancelTask: mocks.cancelTask,
  retryTask: mocks.retryTask
}))

describe('Main pages', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.clearAllMocks()

    mocks.getModelTypes.mockResolvedValue([
      {
        model_type: 'informer',
        name: 'Informer',
        description: 'Informer model',
        default_train_config: { epochs: 20 }
      }
    ])
    mocks.listTrainingJobs.mockResolvedValue({
      items: [
        {
          id: 9,
          dataset_version_id: 2,
          task_id: 101,
          status: 'queued',
          model_type: 'informer',
          train_config: { epochs: 20 },
          runtime_config: { device: 'cpu' },
          created_at: '2026-03-10T00:00:00Z'
        }
      ],
      page: 1,
      page_size: 20,
      total: 1
    })
    mocks.createTrainingJob.mockResolvedValue({
      training_job_id: 9,
      task_id: 101,
      status: 'queued'
    })
    mocks.listModelVersions.mockResolvedValue({
      items: [
        {
          id: 8,
          model_type: 'informer',
          version_no: 'v1',
          status: 'ready',
          created_at: '2026-03-10T00:00:00Z'
        }
      ],
      page: 1,
      page_size: 20,
      total: 1
    })
    mocks.realtime.mockResolvedValue({
      model_version_id: 8,
      prediction_points: [{ timestamp: '2026-03-10T02:00:00Z', value: 229.1 }],
      summary_metrics: { count: 1 },
      warnings: []
    })
    mocks.listTasks.mockResolvedValue({
      items: [
        {
          task_id: 201,
          task_type: 'training',
          business_type: 'training_job',
          status: 'running',
          progress: 25,
          created_at: '2026-03-10T00:00:00Z'
        }
      ],
      page: 1,
      page_size: 20,
      total: 1
    })
    mocks.getTask.mockResolvedValue({
      task_id: 201,
      task_type: 'training',
      business_type: 'training_job',
      status: 'running',
      progress: 25,
      created_at: '2026-03-10T00:00:00Z'
    })
    mocks.cancelTask.mockResolvedValue({ task_id: 201, status: 'cancel_requested' })
    mocks.retryTask.mockResolvedValue({ task_id: 202, status: 'queued' })
  })

  it('loads model page data and submits training request', async () => {
    const wrapper = mount(ModelConfigPage, {
      global: {
        plugins: [createPinia()]
      }
    })

    await flushPromises()
    expect(mocks.getModelTypes).toHaveBeenCalledOnce()
    expect(mocks.listTrainingJobs).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('训练配置与任务列表')
    expect(wrapper.text()).toContain('101')

    await wrapper.find('button.el-button--primary').trigger('click')
    await flushPromises()

    expect(mocks.createTrainingJob).toHaveBeenCalledOnce()
  })

  it('uses task_id contract when rendering task center list', async () => {
    const wrapper = mount(TaskCenterPage, {
      global: {
        plugins: [createPinia()]
      }
    })

    await flushPromises()
    expect(mocks.listTasks).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('201')
    expect(wrapper.text()).toContain('running')
  })

  it('submits realtime prediction with current API payload', async () => {
    const wrapper = mount(PredictionVisualizationPage, {
      global: {
        plugins: [createPinia()]
      }
    })

    await flushPromises()
    await wrapper.find('button.el-button--primary').trigger('click')
    await flushPromises()

    expect(mocks.listModelVersions).toHaveBeenCalledOnce()
    expect(mocks.realtime).toHaveBeenCalledOnce()
    expect(mocks.realtime.mock.calls[0]?.[0]).toMatchObject({
      model_version_id: 8,
      predict_config: { horizon: 24 }
    })
  })
})
