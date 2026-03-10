import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'

import type { AppResponse } from '@/types/api'

export class ApiBusinessError extends Error {
  readonly code: number
  readonly requestId?: string
  readonly details?: Record<string, unknown>

  constructor(code: number, message: string, requestId?: string, details?: Record<string, unknown>) {
    super(message)
    this.name = 'ApiBusinessError'
    this.code = code
    this.requestId = requestId
    this.details = details
  }
}

interface ErrorResponsePayload {
  code?: number
  message?: string
  request_id?: string
  details?: Record<string, unknown>
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export const http = axios.create({
  baseURL: apiBaseUrl,
  timeout: 15000
})

http.interceptors.request.use((config) => {
  const accessToken = localStorage.getItem('ts-access-token')
  const headers = config.headers ?? {}

  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`
  }

  config.headers = headers
  return config
})

http.interceptors.response.use(
  (response) => {
    const payload = response.data as AppResponse<unknown> | undefined
    if (payload && typeof payload.code === 'number' && payload.code !== 0) {
      throw new ApiBusinessError(payload.code, payload.message, payload.request_id, payload.details)
    }
    return response
  },
  (error: AxiosError<ErrorResponsePayload>) => {
    const message =
      error.response?.data?.message ??
      error.message ??
      '请求失败，请稍后重试'

    if (error.response?.status === 401) {
      localStorage.removeItem('ts-access-token')
    }

    ElMessage.error(message)
    return Promise.reject(error)
  }
)
