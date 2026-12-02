import { Priority, isPriority, type Priority as PriorityValue } from '../types/priority.ts'

const storageKey = 'flowtasks-priority'

type Store = Record<string, PriorityValue>

function readStore(): Store {
  const raw = localStorage.getItem(storageKey)
  if (!raw) return {}
  try {
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null) return {}
    const store: Store = {}
    for (const [id, priority] of Object.entries(parsed)) {
      if (typeof priority === 'string' && isPriority(priority)) store[id] = priority
    }
    return store
  } catch {
    return {}
  }
}

function writeStore(store: Store): void {
  localStorage.setItem(storageKey, JSON.stringify(store))
}

export function readPriority(taskId: number): PriorityValue {
  return readStore()[String(taskId)] ?? Priority.Normal
}

export function writePriority(taskId: number, priority: PriorityValue): void {
  const store = readStore()
  store[String(taskId)] = priority
  writeStore(store)
}

export function clearPriority(taskId: number): void {
  const store = readStore()
  delete store[String(taskId)]
  writeStore(store)
}
