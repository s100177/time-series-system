import type {
  AppResponse,
  PreprocessPipeline,
  PreprocessPipelineCreate,
  PreprocessPipelineListResponse,
  PreprocessPipelineUpdate
} from '@/types/api'

import { http } from './http'

export async function listPipelines(params?: {
  page?: number
  page_size?: number
  keyword?: string
  owner_id?: number
  include_inactive?: boolean
}): Promise<PreprocessPipelineListResponse> {
  const response = await http.get<AppResponse<PreprocessPipelineListResponse>>('/preprocess-pipelines', {
    params
  })
  return response.data.data
}

export async function getPipeline(pipelineId: number): Promise<PreprocessPipeline> {
  const response = await http.get<AppResponse<PreprocessPipeline>>(`/preprocess-pipelines/${pipelineId}`)
  return response.data.data
}

export async function createPipeline(payload: PreprocessPipelineCreate): Promise<PreprocessPipeline> {
  const response = await http.post<AppResponse<PreprocessPipeline>>('/preprocess-pipelines', payload)
  return response.data.data
}

export async function updatePipeline(pipelineId: number, payload: PreprocessPipelineUpdate): Promise<PreprocessPipeline> {
  const response = await http.put<AppResponse<PreprocessPipeline>>(`/preprocess-pipelines/${pipelineId}`, payload)
  return response.data.data
}

export async function deletePipeline(pipelineId: number): Promise<void> {
  await http.delete(`/preprocess-pipelines/${pipelineId}`)
}
