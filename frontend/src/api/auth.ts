import type { AppResponse, CurrentUser, LoginPayload, RefreshPayload, TokenResponse } from '@/types/api'

import { http } from './http'

export async function login(payload: LoginPayload): Promise<TokenResponse> {
  const response = await http.post<AppResponse<TokenResponse>>('/auth/login', payload)
  return response.data.data
}

export async function refresh(payload: RefreshPayload): Promise<TokenResponse> {
  const response = await http.post<AppResponse<TokenResponse>>('/auth/refresh', payload)
  return response.data.data
}

export async function getMe(): Promise<CurrentUser> {
  const response = await http.get<AppResponse<CurrentUser>>('/auth/me')
  return response.data.data
}
