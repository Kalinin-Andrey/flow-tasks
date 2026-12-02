export type ApiErrorCode =
  | 'not_found'
  | 'invalid_transition'
  | 'invalid_title'
  | 'invalid_state'
  | 'invalid_task_id'
  | 'invalid_query'
  | 'invalid_body'
  | 'invalid_input'
  | 'storage_error'

export type ClientErrorCode = ApiErrorCode | 'unauthorized' | 'network'

export type ApiErrorBody = {
  error: ApiErrorCode
  message: string
}
