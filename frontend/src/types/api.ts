export interface AppResponse<T> {
  code: number
  message: string
  data: T
  request_id: string
}

export interface PaginatedResponse<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export interface Dataset {
  id: number
  name: string
  description: string | null
  time_column: string
  target_columns: string[]
  frequency: string
  status: string
  created_at: string
}

export interface DatasetCreatePayload {
  name: string
  description?: string
  time_column: string
  target_columns: string[]
  frequency: string
}

export interface ModelCatalogItem {
  key: string
  name: string
  description: string
  default_train_config: Record<string, string | number>
}

export interface Model {
  id: number
  model_name: string
  model_type: string
  version_no: string
  status: string
  train_config: Record<string, string | number>
  created_at: string
}

export interface ModelCreatePayload {
  model_name: string
  model_type: string
  version_no: string
  train_config: Record<string, string | number>
}

export interface PredictionPoint {
  ts: string
  values: Record<string, number>
}

export interface PredictionRequestPayload {
  model_id: number
  dataset_id?: number
  series: PredictionPoint[]
  predict_config: Record<string, string | number>
}

export interface PredictionAcceptedData {
  task_id: string
  status: string
  model_id: number
}

export interface TrainingRequestPayload {
  model_id: number
  dataset_id: number
  train_config: Record<string, string | number>
}

export interface TrainAcceptedData {
  task_id: string
  status: string
  model_id: number
  dataset_id: number
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface MonitoringMetric {
  label: string
  value: string
  trend: number
  description: string
}

export interface TaskStatusItem {
  task_id: string
  name: string
  status: 'queued' | 'running' | 'success' | 'failed'
  progress: number
  updated_at: string
}
