import type { Priority } from '../../types/priority.ts'
import { priorityLabels } from '../../types/priority.ts'
import type { Task } from '../../types/task.ts'
import { Badge } from '../ui/Badge.tsx'
import { Button } from '../ui/Button.tsx'

type TaskCardProps = {
  task: Task
  priority: Priority
  draggable?: boolean
  onEdit: () => void
  onDelete: () => void
  onDragStart?: () => void
  onDragEnd?: () => void
}

export function TaskCard({
  task,
  priority,
  draggable = false,
  onEdit,
  onDelete,
  onDragStart,
  onDragEnd,
}: TaskCardProps) {
  return (
    <article
      className="task-card"
      draggable={draggable}
      onDragStart={(event) => {
        event.dataTransfer.setData('text/plain', String(task.ID))
        event.dataTransfer.effectAllowed = 'move'
        onDragStart?.()
      }}
      onDragEnd={() => onDragEnd?.()}
    >
      <div className="row">
        <Badge state={task.State} />
        <span className="badge badge--priority">{priorityLabels[priority]}</span>
      </div>
      <h3>{task.Title}</h3>
      {task.Description ? <p className="muted">{task.Description}</p> : null}
      <div className="row">
        <Button variant="secondary" onClick={onEdit}>
          Изменить
        </Button>
        <Button variant="ghost" onClick={onDelete}>
          Удалить
        </Button>
      </div>
    </article>
  )
}
