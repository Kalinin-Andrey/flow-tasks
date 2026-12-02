import { useState, type FormEvent } from 'react'
import { Priority, isPriority, priorityLabels, type Priority as PriorityValue } from '../../types/priority.ts'
import { Button } from '../ui/Button.tsx'
import { Stack } from '../ui/Stack.tsx'
import { TextArea } from '../ui/TextArea.tsx'
import { TextField } from '../ui/TextField.tsx'

export type TaskDraft = {
  title: string
  description: string
  priority: PriorityValue
}

type TaskFormProps = {
  initial?: TaskDraft
  pending?: boolean
  submitLabel: string
  onSubmit: (draft: TaskDraft) => void
  onCancel?: () => void
}

export function TaskForm({ initial, pending = false, submitLabel, onSubmit, onCancel }: TaskFormProps) {
  const [title, setTitle] = useState(initial?.title ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [priority, setPriority] = useState<PriorityValue>(initial?.priority ?? Priority.Normal)
  const [error, setError] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const nextTitle = title.trim()
    if (!nextTitle) {
      setError('Название обязательно')
      return
    }
    setError('')
    onSubmit({ title: nextTitle, description: description.trim(), priority })
  }

  return (
    <form onSubmit={submit}>
      <Stack>
        <TextField label="Название" value={title} onChange={(event) => setTitle(event.target.value)} />
        <TextArea
          label="Описание"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
        <label className="field">
          <span className="field__label">Приоритет</span>
          <select
            className="field__control"
            value={priority}
            onChange={(event) => {
              if (isPriority(event.target.value)) setPriority(event.target.value)
            }}
          >
            {Object.values(Priority).map((value) => (
              <option key={value} value={value}>
                {priorityLabels[value]}
              </option>
            ))}
          </select>
        </label>
        {error ? <p className="error">{error}</p> : null}
        <div className="row">
          <Button type="submit" disabled={pending}>
            {submitLabel}
          </Button>
          {onCancel ? (
            <Button variant="ghost" onClick={onCancel} disabled={pending}>
              Отмена
            </Button>
          ) : null}
        </div>
      </Stack>
    </form>
  )
}
