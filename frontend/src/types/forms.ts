export interface DatasetUploadForm {
  name: string
  description: string
  timeColumn: string
  targetColumns: string
  frequency: string
}

export interface ModelFormState {
  modelName: string
  modelType: string
  versionNo: string
  datasetId: number | null
  trainConfigText: string
}

export interface PredictionFormState {
  modelId: number | null
  datasetId: number | null
  horizon: number
  seriesText: string
}
