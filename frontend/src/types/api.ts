export interface AppResponse<T> {
  code: number
  message: string
  data: T
  request_id: string
  details?: Record<string, unknown>
}

export interface PaginatedResponse<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

export interface ListQuery {
  page?: number
  page_size?: number
  keyword?: string
  task_type?: string
  status?: string
}

export interface LoginPayload {
  email: string
  password: string
}

export interface RefreshPayload {
  refresh_token: string
}

export interface TokenResponse {
  access_token: string
  refresh_token?: string
  token_type: string
  expires_in?: number
}

export interface CurrentUser {
  id?: number
  uid?: number
  email: string
  name?: string
  role?: string
}

export interface Dataset {
  id?: number
  dataset_id?: number
  name: string
  description?: string | null
  time_column: string
  target_columns: string[]
  frequency: string
  status: string
  current_version_id?: number
  latest_version_id?: number
  created_at: string
  updated_at?: string
}

export interface DatasetDetail extends Dataset {
  tags?: string[]
}

export interface DatasetUploadPayload {
  file: File
  name: string
  description?: string
  time_column: string
  target_columns: string[]
  frequency: string
}

export interface DatasetUploadResult {
  dataset_id: number
  dataset_version_id: number
  preprocess_task_id?: number
  status: string
}

export interface DatasetPreviewData {
  columns: string[]
  rows: Array<Record<string, unknown>>
}

export interface PreprocessPayload {
  missing_value_strategy: string
  scaling_strategy: string
  window_size: number
  horizon: number
  feature_columns: string[]
}

export interface PreprocessResult {
  task_id: number
  job_type: 'preprocess'
  status: string
}

export interface QualityReport {
  missing_ratio?: number
  outlier_count?: number
  summary?: Record<string, unknown>
  [key: string]: unknown
}

export interface ModelTypeItem {
  model_type: string
  name?: string
  description?: string
  default_train_config?: Record<string, string | number | boolean>
}

export interface CreateTrainingJobPayload {
  dataset_version_id: number
  model_type: string
  train_config: Record<string, string | number | boolean>
  runtime_config?: {
    device?: string
    num_workers?: number
    [key: string]: string | number | boolean | undefined
  }
}

export interface TrainingJobResult {
  training_job_id: number
  task_id: number
  status: string
}

export interface TrainingJobItem {
  id?: number
  training_job_id?: number
  task_id: number
  model_type: string
  status: string
  progress?: number
  created_at?: string
  started_at?: string
  finished_at?: string
  metrics?: Record<string, number>
  loss_curve?: number[]
}

export interface ModelVersionItem {
  id?: number
  version_id?: number
  model_type: string
  version_no?: string
  status: string
  created_at: string
}

export interface RealtimeSeriesPoint {
  timestamp: string
  values: Record<string, number>
}

export interface RealtimePredictPayload {
  model_version_id: number
  series: RealtimeSeriesPoint[]
  predict_config: {
    horizon: number
    [key: string]: string | number | boolean
  }
}

export interface RealtimePredictionPoint {
  timestamp: string
  value: number
}

export interface RealtimePredictResult {
  model_version_id: number
  prediction_points: RealtimePredictionPoint[]
  summary_metrics?: {
    count: number
    [key: string]: number
  }
  warnings?: string[]
}

export interface CreateBatchPredictionPayload {
  model_version_id: number
  dataset_version_id?: number
  input_file_uri?: string
  predict_config: Record<string, string | number | boolean>
  output_format: 'csv'
}

export interface BatchPredictionResult {
  prediction_job_id: number
  task_id: number
  status: string
}

export interface BatchPredictionJobItem {
  id?: number
  prediction_job_id?: number
  task_id: number
  status: string
  created_at?: string
  finished_at?: string
}

export interface BatchPredictionSummary {
  prediction_job_id: number
  status: string
  result_file_uri?: string | null
  summary_metrics?: Record<string, unknown>
  total_points?: number
  sample_points?: Array<{
    timestamp: string
    series_key: string
    value: number
  }>
}

export type TaskStatus =
  | 'created'
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancel_requested'
  | 'cancelled'
  | string

export interface TaskItem {
  task_id: number
  task_type: string
  business_id?: number
  status: TaskStatus
  progress?: number
  queue_name?: string
  retry_count?: number
  started_at?: string
  finished_at?: string
  error_code?: number
  error_message?: string
  created_at?: string
}

export interface TaskDetail extends TaskItem {
  input_snapshot?: Record<string, unknown>
  result_snapshot?: Record<string, unknown>
}

export interface TaskActionResult {
  task_id: number
  status: TaskStatus
  message?: string
}

export interface MetricsSummary {
  dataset_total?: number
  model_version_total?: number
  task_total_today?: number
  task_success_rate?: number
  task_failed_rate?: number
  queued_tasks?: number
  running_tasks?: number
  failed_tasks?: number
  total_tasks?: number
  prediction_jobs?: number
  ready_models?: number
  ready_datasets?: number
  active_workers?: number
  window?: string
  [key: string]: number | string | undefined
}

export interface MonitoringMetric {
  label: string
  value: string
  trend: number
  description: string
}
