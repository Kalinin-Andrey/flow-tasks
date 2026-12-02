import type { Task, TaskCreate, TaskListQuery, TaskUpdate } from '../types/task.ts'
import { request } from './http.ts'

function listQuery(query: TaskListQuery | undefined): string {
  if (!query) return ''
  const params = new URLSearchParams()
  if (query.state !== undefined) params.set('state', String(query.state))
  if (query.tag !== undefined) params.set('tag', String(query.tag))
  if (query.limit !== undefined) params.set('limit', String(query.limit))
  if (query.offset !== undefined) params.set('offset', String(query.offset))
  const text = params.toString()
  return text === '' ? '' : `?${text}`
}

export function listTasks(query?: TaskListQuery): Promise<Task[]> {
  return request<Task[]>(`/tasks${listQuery(query)}`)
}

export function createTask(body: TaskCreate): Promise<Task> {
  return request<Task>('/tasks', { method: 'POST', body: JSON.stringify(body) })
}

export function getTask(taskId: number): Promise<Task> {
  return request<Task>(`/tasks/${taskId}`)
}

export function updateTask(taskId: number, body: TaskUpdate): Promise<Task> {
  return request<Task>(`/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function deleteTask(taskId: number): Promise<void> {
  return request<void>(`/tasks/${taskId}`, { method: 'DELETE' })
}

export function transitionTask(taskId: number): Promise<Task> {
  return request<Task>(`/tasks/${taskId}/transition`, { method: 'POST' })
}
