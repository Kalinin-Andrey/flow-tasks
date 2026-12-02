import type { PriorityFilter, StatusFilter } from '../../types/filters.ts'
import { Priority, priorityLabels } from '../../types/priority.ts'
import { TaskState } from '../../types/task.ts'

type TaskFiltersProps = {
  status: StatusFilter
  priority: PriorityFilter
  onStatus: (status: StatusFilter) => void
  onPriority: (priority: PriorityFilter) => void
}

const statuses: Array<{ value: StatusFilter; label: string }> = [
  { value: 'all', label: 'Все' },
  { value: TaskState.Backlog, label: 'Backlog' },
  { value: TaskState.InProgress, label: 'InProgress' },
  { value: TaskState.Done, label: 'Done' },
]

function readStatus(value: string): StatusFilter {
  if (value === 'all') return 'all'
  const state = Number(value)
  if (state === TaskState.Backlog || state === TaskState.InProgress || state === TaskState.Done) {
    return state
  }
  return 'all'
}

function readPriority(value: string): PriorityFilter {
  if (value === 'all') return 'all'
  if (value === Priority.Low || value === Priority.Normal || value === Priority.High) return value
  return 'all'
}

export function TaskFilters({ status, priority, onStatus, onPriority }: TaskFiltersProps) {
  return (
    <div className="filters">
      <label className="field">
        <span className="field__label">Статус</span>
        <select
          className="field__control"
          value={String(status)}
          onChange={(event) => onStatus(readStatus(event.target.value))}
        >
          {statuses.map((item) => (
            <option key={String(item.value)} value={String(item.value)}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span className="field__label">Приоритет</span>
        <select
          className="field__control"
          value={priority}
          onChange={(event) => onPriority(readPriority(event.target.value))}
        >
          <option value="all">Все</option>
          {Object.values(Priority).map((value) => (
            <option key={value} value={value}>
              {priorityLabels[value]}
            </option>
          ))}
        </select>
      </label>
    </div>
  )
}
