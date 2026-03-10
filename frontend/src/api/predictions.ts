import type {
  AppResponse,
  BatchPredictionJobItem,
  BatchPredictionResult,
  BatchPredictionSummary,
  CreateBatchPredictionPayload,
  ListQuery,
  PaginatedResponse,
  RealtimePredictPayload,
  RealtimePredictResult
} from '@/types/api'

import { http } from './http'

export async function realtime(payload: RealtimePredictPayload): Promise<RealtimePredictResult> {
  const response = await http.post<AppResponse<RealtimePredictResult>>('/predictions/realtime', payload)
  return response.data.data
}

export async function createBatchJob(payload: CreateBatchPredictionPayload): Promise<BatchPredictionResult> {
  const response = await http.post<AppResponse<BatchPredictionResult>>('/prediction-jobs', payload)
  return response.data.data
}

export async function listBatchJobs(query: ListQuery = {}): Promise<PaginatedResponse<BatchPredictionJobItem>> {
  const response = await http.get<AppResponse<PaginatedResponse<BatchPredictionJobItem>>>('/prediction-jobs', {
    params: query
  })
  return response.data.data
}

export async function getBatchResults(jobId: string | number): Promise<BatchPredictionSummary> {
  const response = await http.get<AppResponse<BatchPredictionSummary>>(`/prediction-jobs/${jobId}/results`)
  return response.data.data
}
