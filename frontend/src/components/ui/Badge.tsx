import { TaskState, type TaskState as TaskStateValue } from '../../types/task.ts'
import { cx } from './cx.ts'

const labels: Record<TaskStateValue, string> = {
  [TaskState.Backlog]: 'Backlog',
  [TaskState.InProgress]: 'InProgress',
  [TaskState.Done]: 'Done',
}

const variants: Record<TaskStateValue, string> = {
  [TaskState.Backlog]: 'badge--backlog',
  [TaskState.InProgress]: 'badge--progress',
  [TaskState.Done]: 'badge--done',
}

type BadgeProps = {
  state: TaskStateValue
}

export function Badge({ state }: BadgeProps) {
  return <span className={cx('badge', variants[state])}>{labels[state]}</span>
}
