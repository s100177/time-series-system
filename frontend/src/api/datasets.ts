import type { AppResponse, Dataset, DatasetCreatePayload, PaginatedResponse } from '@/types/api'

import { http } from './http'

export async function listDatasets(page = 1, pageSize = 20): Promise<PaginatedResponse<Dataset>> {
  const response = await http.get<AppResponse<PaginatedResponse<Dataset>>>('/datasets', {
    params: {
      page,
      page_size: pageSize
    }
  })

  return response.data.data
}

export async function createDataset(payload: DatasetCreatePayload): Promise<Dataset> {
  const response = await http.post<AppResponse<Dataset>>('/datasets', payload)
  return response.data.data
}
