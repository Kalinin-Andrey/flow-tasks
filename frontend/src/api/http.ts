import { clearToken, readToken } from '../auth/token.ts'
import type { ApiErrorBody, ApiErrorCode, ClientErrorCode } from '../types/error.ts'

const errorCodes = new Set<ApiErrorCode>([
  'not_found',
  'invalid_transition',
  'invalid_title',
  'invalid_state',
  'invalid_task_id',
  'invalid_query',
  'invalid_body',
  'invalid_input',
  'storage_error',
])

export class ApiError extends Error {
  readonly status: number
  readonly code: ClientErrorCode

  constructor(status: number, code: ClientErrorCode, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function apiBase(): string {
  const configured = import.meta.env.API_URL?.trim()
  if (!configured) return ''
  return configured.replace(/\/$/, '')
}

export function apiUrl(path: string): string {
  return `${apiBase()}${path}`
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== 'object' || value === null) return false
  const body = value as { error?: unknown; message?: unknown }
  return (
    typeof body.error === 'string' &&
    errorCodes.has(body.error as ApiErrorCode) &&
    typeof body.message === 'string' &&
    body.message.length > 0
  )
}

function readPayload(text: string): unknown {
  if (text === '') return null
  try {
    return JSON.parse(text) as unknown
  } catch {
    return null
  }
}

function redirectToLogin(): void {
  if (window.location.pathname.startsWith('/login')) return
  window.location.assign('/login')
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (!headers.has('Accept')) headers.set('Accept', 'application/json')
  if (init?.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const token = readToken()
  if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(apiUrl(path), { ...init, headers })
  } catch {
    throw new ApiError(0, 'network', 'Нет связи с сервером')
  }
  if (response.status === 401) {
    clearToken()
    redirectToLogin()
    throw new ApiError(401, 'unauthorized', 'Нужна авторизация')
  }
  if (response.status === 204) return undefined as T

  const payload = readPayload(await response.text())
  if (!response.ok) {
    if (isErrorBody(payload)) throw new ApiError(response.status, payload.error, payload.message)
    throw new ApiError(response.status, 'invalid_body', 'Ошибка запроса')
  }
  if (payload === null && response.headers.get('content-type')?.includes('application/json')) {
    throw new ApiError(response.status, 'invalid_body', 'Сервер вернул не JSON')
  }
  return payload as T
}
