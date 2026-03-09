import type { AppResponse, Model, ModelCatalogItem, ModelCreatePayload } from '@/types/api'

import { http } from './http'

export async function listModels(): Promise<Model[]> {
  const response = await http.get<AppResponse<Model[]>>('/models')
  return response.data.data
}

export async function listModelCatalog(): Promise<ModelCatalogItem[]> {
  const response = await http.get<AppResponse<ModelCatalogItem[]>>('/models/catalog')
  return response.data.data
}

export async function createModel(payload: ModelCreatePayload): Promise<Model> {
  const response = await http.post<AppResponse<Model>>('/models', payload)
  return response.data.data
}
