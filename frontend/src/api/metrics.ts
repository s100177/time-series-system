import type { AppResponse, MetricsSummary } from '@/types/api'

import { http } from './http'

export async function getMetricsSummary(): Promise<MetricsSummary> {
  const response = await http.get<AppResponse<MetricsSummary>>('/metrics/summary')
  return response.data.data
}
