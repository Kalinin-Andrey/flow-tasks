import type { Metrics } from '../types/metrics.ts'
import { request } from './http.ts'

export function getMetrics(): Promise<Metrics> {
  return request<Metrics>('/metrics')
}
