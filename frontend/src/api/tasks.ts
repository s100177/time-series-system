import type { AppResponse, ListQuery, PaginatedResponse, TaskActionResult, TaskDetail, TaskItem } from '@/types/api'

import { http } from './http'

export async function listTasks(query: ListQuery = {}): Promise<PaginatedResponse<TaskItem>> {
  const response = await http.get<AppResponse<PaginatedResponse<TaskItem>>>('/tasks', {
    params: query
  })
  return response.data.data
}

export async function getTask(taskId: number): Promise<TaskDetail> {
  const response = await http.get<AppResponse<TaskDetail>>(`/tasks/${taskId}`)
  return response.data.data
}

export async function cancelTask(taskId: number): Promise<TaskActionResult> {
  const response = await http.post<AppResponse<TaskActionResult>>(`/tasks/${taskId}/cancel`)
  return response.data.data
}

export async function retryTask(taskId: number): Promise<TaskActionResult> {
  const response = await http.post<AppResponse<TaskActionResult>>(`/tasks/${taskId}/retry`)
  return response.data.data
}
