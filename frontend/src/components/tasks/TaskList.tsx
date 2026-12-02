import type { Priority } from '../../types/priority.ts'
import type { Task } from '../../types/task.ts'
import { TaskCard } from './TaskCard.tsx'

type TaskListProps = {
  tasks: Task[]
  priorityOf: (taskId: number) => Priority
  onEdit: (task: Task) => void
  onDelete: (task: Task) => void
  emptyLabel?: string
}

export function TaskList({ tasks, priorityOf, onEdit, onDelete, emptyLabel = 'Задач нет' }: TaskListProps) {
  if (tasks.length === 0) return <p className="empty">{emptyLabel}</p>
  return (
    <div className="stack stack--sm">
      {tasks.map((task) => (
        <TaskCard
          key={task.ID}
          task={task}
          priority={priorityOf(task.ID)}
          onEdit={() => onEdit(task)}
          onDelete={() => onDelete(task)}
        />
      ))}
    </div>
  )
}
