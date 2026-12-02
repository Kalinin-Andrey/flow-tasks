import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { errorText } from '../api/error-text.ts'
import { useDeleteTask, useMetrics, useTasks, useTransitionTask } from '../api/queries.ts'
import { AppShell } from '../components/layout/AppShell.tsx'
import { TaskCard } from '../components/tasks/TaskCard.tsx'
import { Modal } from '../components/ui/Modal.tsx'
import { Spinner } from '../components/ui/Spinner.tsx'
import { readPriority } from '../priority/storage.ts'
import { canMove, formatDuration } from '../tasks/flow.ts'
import { TaskState, type Task } from '../types/task.ts'

const columns = [
  { state: TaskState.Backlog, title: 'Backlog' },
  { state: TaskState.InProgress, title: 'InProgress' },
  { state: TaskState.Done, title: 'Done' },
] as const

export function DashboardPage() {
  const navigate = useNavigate()
  const tasks = useTasks('all')
  const metrics = useMetrics()
  const move = useTransitionTask()
  const removeTask = useDeleteTask()
  const [dragging, setDragging] = useState<Task | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Task | null>(null)
  const rows = tasks.data ?? []
  const grouped = useMemo(() => {
    const byState = new Map<Task['State'], Task[]>()
    for (const column of columns) byState.set(column.state, [])
    for (const task of tasks.data ?? []) byState.get(task.State)?.push(task)
    return byState
  }, [tasks.data])
  const failure = tasks.error ?? metrics.error ?? move.error ?? removeTask.error

  return (
    <AppShell wide>
      <main>
        <h1>Доска</h1>
        <p className="lede">Перетащите карточку в следующую колонку: Backlog → InProgress → Done.</p>
        <section className="stats">
          <article className="stat">
            <span className="field__label">Cycle Time</span>
            <strong>{metrics.isSuccess ? formatDuration(metrics.data.CycleTime) : '—'}</strong>
          </article>
          <article className="stat">
            <span className="field__label">Lead Time</span>
            <strong>{metrics.isSuccess ? formatDuration(metrics.data.LeadTime) : '—'}</strong>
          </article>
          <article className="stat">
            <span className="field__label">Throughput</span>
            <strong>{metrics.isSuccess ? metrics.data.Throughput : '—'}</strong>
          </article>
        </section>
        {tasks.isPending || metrics.isPending ? <Spinner /> : null}
        {failure ? <p className="error">{errorText(failure)}</p> : null}
        <div className="board">
          {columns.map((column) => {
            const columnTasks = grouped.get(column.state) ?? []
            const accepts = dragging !== null && canMove(dragging.State, column.state)
            return (
              <section
                key={column.state}
                className={accepts ? 'column column--active' : 'column'}
                onDragOver={(event) => {
                  if (!accepts) return
                  event.preventDefault()
                }}
                onDrop={(event) => {
                  event.preventDefault()
                  const id = Number(event.dataTransfer.getData('text/plain'))
                  const task = rows.find((item) => item.ID === id)
                  setDragging(null)
                  if (!Number.isInteger(id) || !task || !canMove(task.State, column.state)) return
                  move.mutate(task.ID)
                }}
              >
                <h2>
                  {column.title} <span className="muted">{columnTasks.length}</span>
                </h2>
                {columnTasks.length === 0 ? <p className="empty">Пусто</p> : null}
                <div className="stack stack--sm">
                  {columnTasks.map((task) => (
                    <TaskCard
                      key={task.ID}
                      task={task}
                      priority={readPriority(task.ID)}
                      draggable={task.State !== TaskState.Done}
                      onDragStart={() => setDragging(task)}
                      onDragEnd={() => setDragging(null)}
                      onEdit={() => navigate(`/list?edit=${task.ID}`)}
                      onDelete={() => setPendingDelete(task)}
                    />
                  ))}
                </div>
              </section>
            )
          })}
        </div>
        <Modal
          open={pendingDelete !== null}
          title="Удалить задачу?"
          onConfirm={() => {
            if (!pendingDelete) return
            removeTask.mutate(pendingDelete.ID)
            setPendingDelete(null)
          }}
          onCancel={() => setPendingDelete(null)}
        >
          Удалить «{pendingDelete?.Title}»?
        </Modal>
      </main>
    </AppShell>
  )
}
