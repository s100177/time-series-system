import type { AxiosRequestConfig, AxiosResponse, InternalAxiosRequestConfig } from 'axios'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fetchAccessToken } from '@/api/auth'
import { createDataset, listDatasets } from '@/api/datasets'
import { http } from '@/api/http'
import { createModel, listModelCatalog, listModels } from '@/api/models'
import { createPrediction, createTrainingJob } from '@/api/predictions'

describe('API client', () => {
  beforeEach(() => {
    localStorage.setItem('ts-token', 'token-123')
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('attaches auth and request id headers on requests', async () => {
    const adapter = vi.fn((config: InternalAxiosRequestConfig) => {
      expect(config.headers.Authorization).toBe('Bearer token-123')
      expect(String(config.headers['X-Request-Id'])).toMatch(/^frontend_/)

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

  it('shows backend error messages through the response interceptor', async () => {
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

  it('maps auth, dataset, model and async task endpoints to the backend contract', async () => {
    const getSpy = vi.spyOn(http, 'get')
    const postSpy = vi.spyOn(http, 'post')

    postSpy.mockResolvedValueOnce({
      data: { data: { access_token: 'jwt', token_type: 'bearer' } }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: {
        data: {
          id: 1,
          name: 'power-load',
          description: null,
          time_column: 'timestamp',
          target_columns: ['load'],
          frequency: '1h',
          status: 'uploaded',
          created_at: '2026-03-10T00:00:00Z'
        }
      }
    } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: {
        data: {
          items: [],
          page: 1,
          page_size: 20,
          total: 0
        }
      }
    } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: { data: [] }
    } as AxiosResponse)
    getSpy.mockResolvedValueOnce({
      data: { data: [] }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: {
        data: {
          id: 7,
          model_name: 'model-a',
          model_type: 'informer',
          version_no: 'v1.0.0',
          status: 'registered',
          train_config: {},
          created_at: '2026-03-10T00:00:00Z'
        }
      }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: {
        data: {
          task_id: 'train_1',
          status: 'queued',
          model_id: 7,
          dataset_id: 1
        }
      }
    } as AxiosResponse)
    postSpy.mockResolvedValueOnce({
      data: {
        data: {
          task_id: 'predict_1',
          status: 'queued',
          model_id: 7
        }
      }
    } as AxiosResponse)

    const token = await fetchAccessToken()
    const createdDataset = await createDataset({
      name: 'power-load',
      time_column: 'timestamp',
      target_columns: ['load'],
      frequency: '1h'
    })
    const datasets = await listDatasets()
    const catalog = await listModelCatalog()
    const models = await listModels()
    const createdModel = await createModel({
      model_name: 'model-a',
      model_type: 'informer',
      version_no: 'v1.0.0',
      train_config: {}
    })
    const trainingTask = await createTrainingJob({
      model_id: 7,
      dataset_id: 1,
      train_config: { epochs: 1 }
    })
    const predictionTask = await createPrediction({
      model_id: 7,
      series: [{ ts: '2026-03-10T00:00:00Z', values: { load: 10 } }],
      predict_config: { horizon: 2 }
    })

    expect(token.token_type).toBe('bearer')
    expect(createdDataset.id).toBe(1)
    expect(datasets.total).toBe(0)
    expect(catalog).toEqual([])
    expect(models).toEqual([])
    expect(createdModel.id).toBe(7)
    expect(trainingTask.task_id).toBe('train_1')
    expect(predictionTask.task_id).toBe('predict_1')

    expect(postSpy.mock.calls[0]?.[0]).toBe('/auth/token')
    expect(postSpy.mock.calls[1]?.[0]).toBe('/datasets')
    expect(getSpy.mock.calls[0]?.[0]).toBe('/datasets')
    expect(getSpy.mock.calls[1]?.[0]).toBe('/models/catalog')
    expect(getSpy.mock.calls[2]?.[0]).toBe('/models')
    expect(postSpy.mock.calls[2]?.[0]).toBe('/models')
    expect(postSpy.mock.calls[3]?.[0]).toBe('/train')
    expect(postSpy.mock.calls[4]?.[0]).toBe('/predict')
  })
})
