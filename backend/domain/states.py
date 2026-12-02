"""Состояния задачи. 0 допустим только в полях Event."""

STATE_NONE = 0
STATE_BACKLOG = 1
STATE_IN_PROGRESS = 2
STATE_DONE = 3

NEXT_STATE: dict[int, int] = {
    STATE_BACKLOG: STATE_IN_PROGRESS,
    STATE_IN_PROGRESS: STATE_DONE,
}
