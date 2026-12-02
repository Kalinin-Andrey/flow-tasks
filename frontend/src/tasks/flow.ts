import { TaskState, type TaskState as TaskStateValue } from '../types/task.ts'

export function canMove(from: TaskStateValue, to: TaskStateValue): boolean {
  return (
    (from === TaskState.Backlog && to === TaskState.InProgress) ||
    (from === TaskState.InProgress && to === TaskState.Done)
  )
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '0 с'
  if (seconds < 60) return `${Math.round(seconds)} с`
  const minutes = seconds / 60
  if (minutes < 60) return `${minutes.toFixed(1)} мин`
  return `${(minutes / 60).toFixed(1)} ч`
}
