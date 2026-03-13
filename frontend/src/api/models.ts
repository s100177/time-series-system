import type {
  AppResponse,
  CreateTrainingJobPayload,
  ListQuery,
  ModelTypeItem,
  ModelVersionCompareRequest,
  ModelVersionCompareResponse,
  ModelVersionItem,
  PaginatedResponse,
  TrainingJobItem,
  TrainingJobResult
} from '@/types/api'

import { http } from './http'

export async function getModelTypes(): Promise<ModelTypeItem[]> {
  const response = await http.get<AppResponse<ModelTypeItem[]>>('/models')
  return response.data.data
}

export async function createTrainingJob(payload: CreateTrainingJobPayload): Promise<TrainingJobResult> {
  const response = await http.post<AppResponse<TrainingJobResult>>('/training-jobs', payload)
  return response.data.data
}

export async function listTrainingJobs(query: ListQuery = {}): Promise<PaginatedResponse<TrainingJobItem>> {
  const response = await http.get<AppResponse<PaginatedResponse<TrainingJobItem>>>('/training-jobs', {
    params: query
  })
  return response.data.data
}

export async function listModelVersions(query: ListQuery = {}): Promise<PaginatedResponse<ModelVersionItem>> {
  const response = await http.get<AppResponse<PaginatedResponse<ModelVersionItem>>>('/model-versions', {
    params: query
  })
  return response.data.data
}

export async function compareModelVersions(payload: ModelVersionCompareRequest): Promise<ModelVersionCompareResponse> {
  const response = await http.post<AppResponse<ModelVersionCompareResponse>>('/model-versions/compare', payload)
  return response.data.data
}
