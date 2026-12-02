import type { Priority } from './priority.ts'
import type { TaskState } from './task.ts'

export type StatusFilter = TaskState | 'all'
export type PriorityFilter = Priority | 'all'
