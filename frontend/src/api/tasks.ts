import type { AppResponse, ListQuery, PaginatedResponse, TaskDetail, TaskItem } from '@/types/api'

import { http } from './http'

export async function listTasks(query: ListQuery = {}): Promise<PaginatedResponse<TaskItem>> {
  const response = await http.get<AppResponse<PaginatedResponse<TaskItem>>>('/tasks', {
    params: query
  })
  return response.data.data
}

export async function getTask(taskId: string): Promise<TaskDetail> {
  const response = await http.get<AppResponse<TaskDetail>>(`/tasks/${taskId}`)
  return response.data.data
}

export async function cancelTask(taskId: string): Promise<TaskDetail> {
  const response = await http.post<AppResponse<TaskDetail>>(`/tasks/${taskId}/cancel`)
  return response.data.data
}

export async function retryTask(taskId: string): Promise<TaskDetail> {
  const response = await http.post<AppResponse<TaskDetail>>(`/tasks/${taskId}/retry`)
  return response.data.data
}
