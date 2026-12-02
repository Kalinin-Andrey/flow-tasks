export const TaskState = {
  Backlog: 1,
  InProgress: 2,
  Done: 3,
} as const

export type TaskState = (typeof TaskState)[keyof typeof TaskState]

export type Task = {
  ID: number
  Title: string
  Description: string
  CreatedAt: string
  State: TaskState
  CurrentStateAt: string
}

export type TaskCreate = {
  Title: string
  Description?: string
}

export type TaskUpdate = {
  Title?: string
  Description?: string
}

export type TaskListQuery = {
  state?: TaskState
  tag?: number
  limit?: number
  offset?: number
}
