import type {
  AppResponse,
  PredictionAcceptedData,
  PredictionRequestPayload,
  TrainAcceptedData,
  TrainingRequestPayload
} from '@/types/api'

import { http } from './http'

export async function createPrediction(payload: PredictionRequestPayload): Promise<PredictionAcceptedData> {
  const response = await http.post<AppResponse<PredictionAcceptedData>>('/predictions', payload)
  return response.data.data
}

export async function createTrainingJob(payload: TrainingRequestPayload): Promise<TrainAcceptedData> {
  const response = await http.post<AppResponse<TrainAcceptedData>>('/training-jobs', payload)
  return response.data.data
}
