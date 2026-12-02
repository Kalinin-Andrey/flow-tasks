import { ApiError } from './http.ts'

export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'Не удалось выполнить запрос'
}
