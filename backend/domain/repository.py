"""Порты хранилища для TaskService.

Файл data.json работает снимком целиком. PostgreSQL — отдельными операциями.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from domain.event import Event
from domain.metrics import Metrics
from domain.task import Task

CommitFn = Callable[
    [list[Task], list[Event], int],
    tuple[list[Task], list[Event], int],
]


@runtime_checkable
class SnapshotTaskRepository(Protocol):
    """Атомарная смена снимка задач и журнала. Реализация — JsonFileRepository."""

    def bootstrap(self) -> None:
        """Прочитать или создать хранилище при старте приложения."""

    def read_tasks(self) -> list[Task]:
        """Неудалённые задачи текущего снимка."""

    def read_events(self) -> list[Event]:
        """Полный журнал, включая события удалённых задач."""

    def next_id(self) -> int:
        """Следующий ID, который выдаст создание задачи."""

    def update(self, fn: CommitFn) -> None:
        """Атомарно прочитать снимок, применить fn и записать результат."""


@runtime_checkable
class RelationalTaskRepository(Protocol):
    """Точечные запросы к таблицам task и event. Реализация — PostgresTaskRepository."""

    def bootstrap(self) -> None:
        """Проверить доступность базы при старте."""

    def get_task(self, task_id: int) -> Task | None:
        """Одна задача или None, если строки нет."""

    def filter_tasks(self, state: int | None, tag_id: int | None) -> list[Task]:
        """Список задач с необязательным фильтром по статусу и тегу."""

    def latest_done_tasks(self, limit: int) -> list[Task]:
        """Последние задачи в Done."""

    def read_events(self) -> list[Event]:
        """Полный журнал."""

    def next_id(self) -> int:
        """Следующий свободный id задачи."""

    def metrics_at(self, now: str) -> Metrics:
        """Метрики потока на момент now."""

    def insert_created_task(
        self,
        title: str,
        description: str,
        created_at: str,
    ) -> Task:
        """Создать задачу в Backlog и событие создания."""

    def update_task_text(
        self,
        task_id: int,
        *,
        title: str,
        description: str,
    ) -> Task:
        """Изменить заголовок и описание без журнала."""

    def apply_transition(
        self,
        task_id: int,
        from_state: int,
        to_state: int,
        at: str,
    ) -> Task:
        """Перевести задачу и дописать событие."""

    def remove_task(self, task_id: int, from_state: int, at: str) -> None:
        """Удалить задачу и дописать событие с state_to = 0."""


# Синоним для файлового хранилища и старых тестов.
TaskRepository = SnapshotTaskRepository
