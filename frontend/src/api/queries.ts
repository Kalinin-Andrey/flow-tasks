import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clearPriority, writePriority } from '../priority/storage.ts'
import type { StatusFilter } from '../types/filters.ts'
import type { Priority } from '../types/priority.ts'
import { getMetrics } from './metrics.ts'
import { createTask, deleteTask, listTasks, transitionTask, updateTask } from './tasks.ts'

export const pageSize = 20

export const metricsKey = ['metrics'] as const

export function tasksKey(status: StatusFilter, offset?: number) {
  if (offset === undefined) return ['tasks', status, 'all'] as const
  return ['tasks', status, 'page', offset] as const
}

export function useTasks(status: StatusFilter, offset?: number) {
  return useQuery({
    queryKey: tasksKey(status, offset),
    queryFn: () =>
      listTasks({
        ...(status === 'all' ? {} : { state: status }),
        ...(offset === undefined ? {} : { limit: pageSize, offset }),
      }),
  })
}

export function useMetrics() {
  return useQuery({
    queryKey: metricsKey,
    queryFn: getMetrics,
  })
}

function useRefreshTasks() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['tasks'] })
    void queryClient.invalidateQueries({ queryKey: metricsKey })
  }
}

export function useCreateTask() {
  const refresh = useRefreshTasks()
  return useMutation({
    mutationFn: async (input: { title: string; description: string; priority: Priority }) => {
      const task = await createTask({ Title: input.title, Description: input.description })
      writePriority(task.ID, input.priority)
      return task
    },
    onSuccess: refresh,
  })
}

export function useUpdateTask() {
  const refresh = useRefreshTasks()
  return useMutation({
    mutationFn: async (input: {
      id: number
      title: string
      description: string
      priority: Priority
    }) => {
      const task = await updateTask(input.id, { Title: input.title, Description: input.description })
      writePriority(input.id, input.priority)
      return task
    },
    onSuccess: refresh,
  })
}

export function useDeleteTask() {
  const refresh = useRefreshTasks()
  return useMutation({
    mutationFn: async (taskId: number) => {
      await deleteTask(taskId)
      clearPriority(taskId)
    },
    onSuccess: refresh,
  })
}

export function useTransitionTask() {
  const refresh = useRefreshTasks()
  return useMutation({
    mutationFn: (taskId: number) => transitionTask(taskId),
    onSuccess: refresh,
  })
}
