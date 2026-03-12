import type { AxiosRequestConfig, AxiosResponse, InternalAxiosRequestConfig } from 'axios'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { login } from '@/api/auth'
import { listDatasets, previewDataset, uploadDataset } from '@/api/datasets'
import { http } from '@/api/http'
import { createTrainingJob } from '@/api/models'
import { realtime } from '@/api/predictions'
import { listTasks } from '@/api/tasks'

describe('API client', () => {
  beforeEach(() => {
    localStorage.setItem('ts-access-token', 'token-123')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
  })

  it('attaches bearer token from session storage', async () => {
    const adapter = vi.fn((config: InternalAxiosRequestConfig) => {
      expect(config.headers.Authorization).toBe('Bearer token-123')
      const response: AxiosResponse = {
        data: {
          code: 0,
          message: 'success',
          data: { ok: true },
          request_id: 'req_1'
        },
        status: 200,
        statusText: 'OK',
        headers: {},
        config
      }
      return Promise.resolve(response)
    })

    await http.get('/healthz', { adapter })
    expect(adapter).toHaveBeenCalledOnce()
  })

  it('shows backend error message through interceptor', async () => {
    const { ElMessage } = await import('element-plus')
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const adapter = (config: AxiosRequestConfig) =>
      Promise.reject({
        config,
        isAxiosError: true,
        message: 'Request failed',
        response: {
          data: { message: 'missing bearer token' }
        }
      })

    await expect(http.get('/models', { adapter })).rejects.toBeTruthy()
    expect(errorSpy).toHaveBeenCalledWith('missing bearer token')
  })

  it('maps current API modules to canonical backend routes', async () => {
    const getSpy = vi.spyOn(http, 'get')
    const postSpy = vi.spyOn(http, 'post')

    postSpy.mockResolvedValueOnce({ data: { data: { access_token: 'jwt', token_type: 'bearer' } } } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: { data: { items: [], page: 1, page_size: 20, total: 0 } }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: { data: { training_job_id: 7, task_id: 21, status: 'queued' } }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: {
        data: {
          model_version_id: 8,
          prediction_points: [{ timestamp: '2026-03-10T02:00:00Z', value: 1.2 }],
          summary_metrics: { count: 1 },
          warnings: []
        }
      }
    } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: { data: { items: [], page: 1, page_size: 20, total: 0 } }
    } as AxiosResponse)

    const token = await login({ email: 'qa@example.com', password: 'secret' })
    const datasets = await listDatasets({ page: 1, page_size: 20 })
    const training = await createTrainingJob({
      dataset_version_id: 1,
      model_type: 'informer',
      train_config: { epochs: 1 },
      runtime_config: { device: 'cpu' }
    })
    const predicted = await realtime({
      model_version_id: 8,
      series: [{ timestamp: '2026-03-10T00:00:00Z', values: { load: 10 } }],
      predict_config: { horizon: 1 }
    })
    const tasks = await listTasks({ page: 1, page_size: 20, task_type: 'training' })

    expect(token.token_type).toBe('bearer')
    expect(datasets.total).toBe(0)
    expect(training.task_id).toBe(21)
    expect(predicted.prediction_points).toHaveLength(1)
    expect(tasks.total).toBe(0)

    expect(postSpy.mock.calls[0]?.[0]).toBe('/auth/login')
    expect(getSpy.mock.calls[0]?.[0]).toBe('/datasets')
    expect(postSpy.mock.calls[1]?.[0]).toBe('/training-jobs')
    expect(postSpy.mock.calls[2]?.[0]).toBe('/predictions/realtime')
    expect(getSpy.mock.calls[1]?.[0]).toBe('/tasks')
  })

  it('serializes dataset upload and preview params to backend contract', async () => {
    const postSpy = vi.spyOn(http, 'post')
    const getSpy = vi.spyOn(http, 'get')

    postSpy.mockResolvedValueOnce({
      data: { data: { dataset_id: 1, dataset_version_id: 2, status: 'uploaded' } }
    } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: { data: { columns: ['ts', 'load'], rows: [{ ts: '2026-03-10T00:00:00Z', load: 10 }] } }
    } as AxiosResponse)

    const file = new File(['ts,load\n2026-03-10T00:00:00Z,10\n'], 'demo.csv', { type: 'text/csv' })
    await uploadDataset({
      file,
      name: 'demo',
      time_column: 'ts',
      target_columns: ['load', 'temperature'],
      frequency: '1h'
    })
    await previewDataset(1, 50)

    const uploadCall = postSpy.mock.calls[0]
    expect(uploadCall?.[0]).toBe('/datasets/upload')
    expect(uploadCall?.[1]).toBeInstanceOf(FormData)
    const payload = uploadCall?.[1] as FormData
    expect(payload.getAll('target_columns')).toEqual(['load', 'temperature'])

    expect(getSpy.mock.calls[0]?.[0]).toBe('/datasets/1/preview')
    expect(getSpy.mock.calls[0]?.[1]).toMatchObject({ params: { rows: 50 } })
  })
})
