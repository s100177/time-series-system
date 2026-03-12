import type {
  AppResponse,
  Dataset,
  DatasetDetail,
  DatasetPreviewData,
  DatasetUploadPayload,
  DatasetUploadResult,
  ListQuery,
  PaginatedResponse,
  PreprocessPayload,
  PreprocessResult,
  QualityReport
} from '@/types/api'

import { http } from './http'

export async function uploadDataset(payload: DatasetUploadPayload): Promise<DatasetUploadResult> {
  const formData = new FormData()
  formData.append('file', payload.file)
  formData.append('name', payload.name)
  formData.append('description', payload.description ?? '')
  formData.append('time_column', payload.time_column)
  // Backend expects target_columns as a single form string (JSON array or comma-separated text).
  formData.append('target_columns', JSON.stringify(payload.target_columns))
  formData.append('frequency', payload.frequency)

  const response = await http.post<AppResponse<DatasetUploadResult>>('/datasets/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })

  return response.data.data
}

export async function listDatasets(query: ListQuery = {}): Promise<PaginatedResponse<Dataset>> {
  const response = await http.get<AppResponse<PaginatedResponse<Dataset>>>('/datasets', {
    params: query
  })

  return response.data.data
}

export async function getDataset(datasetId: number): Promise<DatasetDetail> {
  const response = await http.get<AppResponse<DatasetDetail>>(`/datasets/${datasetId}`)
  return response.data.data
}

export async function previewDataset(datasetId: number, rows = 100): Promise<DatasetPreviewData> {
  const response = await http.get<AppResponse<DatasetPreviewData>>(`/datasets/${datasetId}/preview`, {
    params: { rows }
  })
  return response.data.data
}

export async function preprocessDataset(versionId: number, payload: PreprocessPayload): Promise<PreprocessResult> {
  const response = await http.post<AppResponse<PreprocessResult>>(
    `/dataset-versions/${versionId}/preprocess`,
    payload
  )
  return response.data.data
}

export async function getQualityReport(versionId: number): Promise<QualityReport> {
  const response = await http.get<AppResponse<QualityReport>>(`/dataset-versions/${versionId}/quality-report`)
  return response.data.data
}
