import type { AppResponse, TokenResponse } from '@/types/api'

import { http } from './http'

export async function fetchAccessToken(): Promise<TokenResponse> {
  const response = await http.post<AppResponse<TokenResponse>>('/auth/token')
  return response.data.data
}
