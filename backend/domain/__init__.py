"""Домен FlowTasks: Task, Event, переходы и метрики.

Слой не знает о снимке файла и не читает ./data/data.json.
Слой api вызывает TaskService. TaskService получает TaskRepository снаружи.
"""

from domain.errors import (
    DomainError,
    InvalidTransitionError,
    NotFoundError,
    ValidationError,
)
from domain.event import Event
from domain.metrics import Metrics
from domain.repository import RelationalTaskRepository, SnapshotTaskRepository, TaskRepository
from domain.service import TaskService
from domain.task import Task

__all__ = [
    "DomainError",
    "Event",
    "InvalidTransitionError",
    "Metrics",
    "NotFoundError",
    "Task",
    "RelationalTaskRepository",
    "SnapshotTaskRepository",
    "TaskRepository",
    "TaskService",
    "ValidationError",
]
