import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'

interface ErrorResponsePayload {
  code?: number
  message?: string
  request_id?: string
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export const http = axios.create({
  baseURL: apiBaseUrl,
  timeout: 10000
})

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('ts-token')
  const requestId = `frontend_${Date.now()}`
  const headers = config.headers ?? {}

  headers.Authorization = token ? `Bearer ${token}` : headers.Authorization
  headers['X-Request-Id'] = requestId
  config.headers = headers
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ErrorResponsePayload>) => {
    const message =
      error.response?.data?.message ??
      error.message ??
      '请求失败，请检查后端服务状态'

    ElMessage.error(message)
    return Promise.reject(error)
  }
)
