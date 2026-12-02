export const Priority = {
  Low: 'low',
  Normal: 'normal',
  High: 'high',
} as const

export type Priority = (typeof Priority)[keyof typeof Priority]

export const priorityLabels: Record<Priority, string> = {
  low: 'Низкий',
  normal: 'Обычный',
  high: 'Высокий',
}

const values = new Set<string>(Object.values(Priority))

export function isPriority(value: string): value is Priority {
  return values.has(value)
}
