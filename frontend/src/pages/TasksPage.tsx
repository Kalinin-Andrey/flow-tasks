import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { errorText } from '../api/error-text.ts'
import { pageSize, useCreateTask, useDeleteTask, useTasks, useUpdateTask } from '../api/queries.ts'
import { AppShell } from '../components/layout/AppShell.tsx'
import { TaskFilters } from '../components/tasks/TaskFilters.tsx'
import { TaskForm } from '../components/tasks/TaskForm.tsx'
import { TaskList } from '../components/tasks/TaskList.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Card } from '../components/ui/Card.tsx'
import { Modal } from '../components/ui/Modal.tsx'
import { Spinner } from '../components/ui/Spinner.tsx'
import { Stack } from '../components/ui/Stack.tsx'
import { readPriority } from '../priority/storage.ts'
import type { PriorityFilter, StatusFilter } from '../types/filters.ts'
import type { Task } from '../types/task.ts'

export function TasksPage() {
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState<StatusFilter>('all')
  const [priority, setPriority] = useState<PriorityFilter>('all')
  const [offset, setOffset] = useState(0)
  const [createKey, setCreateKey] = useState(0)
  const [pendingDelete, setPendingDelete] = useState<Task | null>(null)
  const tasks = useTasks(status, offset)
  const createTask = useCreateTask()
  const updateTask = useUpdateTask()
  const removeTask = useDeleteTask()

  const editId = Number(params.get('edit'))
  const editing = tasks.data?.find((task) => task.ID === editId)
  const rows = tasks.data ?? []
  const visible = priority === 'all' ? rows : rows.filter((task) => readPriority(task.ID) === priority)
  const page = offset / pageSize + 1
  const hasNext = rows.length === pageSize

  const changeStatus = (next: StatusFilter) => {
    setStatus(next)
    setOffset(0)
  }

  const closeEdit = () => {
    const next = new URLSearchParams(params)
    next.delete('edit')
    setParams(next)
  }

  const remove = (task: Task) => {
    setPendingDelete(task)
  }

  const confirmDelete = () => {
    if (!pendingDelete) return
    const task = pendingDelete
    setPendingDelete(null)
    removeTask.mutate(task.ID, { onSuccess: () => editId === task.ID && closeEdit() })
  }

  const failure = tasks.error ?? createTask.error ?? updateTask.error ?? removeTask.error
  const emptyLabel =
    rows.length > 0 && visible.length === 0
      ? 'На этой странице нет задач с таким приоритетом'
      : 'Задач нет'

  return (
    <AppShell>
      <main>
        <h1>Список</h1>
        <p className="lede">
          Создание, правка текста и удаление. Статус берётся из API, приоритет хранится в браузере.
        </p>
        <Stack>
          <TaskFilters status={status} priority={priority} onStatus={changeStatus} onPriority={setPriority} />
          <Card title={editing ? 'Редактирование' : 'Новая задача'}>
            <TaskForm
              key={editing ? editing.ID : `new-${createKey}`}
              initial={
                editing
                  ? {
                      title: editing.Title,
                      description: editing.Description,
                      priority: readPriority(editing.ID),
                    }
                  : undefined
              }
              submitLabel={editing ? 'Сохранить' : 'Добавить'}
              pending={createTask.isPending || updateTask.isPending}
              onCancel={editing ? closeEdit : undefined}
              onSubmit={(draft) => {
                if (editing) {
                  updateTask.mutate({ id: editing.ID, ...draft }, { onSuccess: closeEdit })
                  return
                }
                createTask.mutate(draft, { onSuccess: () => setCreateKey((value) => value + 1) })
              }}
            />
          </Card>
          {tasks.isPending ? <Spinner /> : null}
          {failure ? <p className="error">{errorText(failure)}</p> : null}
          {tasks.isSuccess ? (
            <TaskList
              tasks={visible}
              priorityOf={readPriority}
              emptyLabel={emptyLabel}
              onEdit={(task) => setParams({ edit: String(task.ID) })}
              onDelete={remove}
            />
          ) : null}
          <div className="row">
            <Button variant="ghost" disabled={offset === 0 || tasks.isPending} onClick={() => setOffset((value) => value - pageSize)}>
              Назад
            </Button>
            <span className="muted">Страница {page}</span>
            <Button variant="ghost" disabled={!hasNext || tasks.isPending} onClick={() => setOffset((value) => value + pageSize)}>
              Дальше
            </Button>
          </div>
        </Stack>
        <Modal
          open={pendingDelete !== null}
          title="Удалить задачу?"
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        >
          Удалить «{pendingDelete?.Title}»?
        </Modal>
      </main>
    </AppShell>
  )
}
