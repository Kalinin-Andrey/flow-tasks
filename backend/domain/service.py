"""Бизнес-операции FlowTasks. Слой api вызывает только этот класс."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from domain.errors import InvalidTransitionError, NotFoundError, ValidationError
from domain.event import Event
from domain.metrics import Metrics, compute_metrics
from domain.repository import RelationalTaskRepository, SnapshotTaskRepository
from domain.states import NEXT_STATE, STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS, STATE_NONE
from domain.task import Task


def utc_now_iso() -> str:
    """ISO-8601 UTC с миллисекундами: 2026-11-13T10:59:59.123Z."""
    now = datetime.now(UTC)
    millis = now.microsecond // 1000
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{millis:03d}Z"


def normalize_title(raw: str) -> str:
    return raw.strip()


def normalize_description(raw: str | None) -> str:
    if raw is None:
        return ""
    return raw.strip()


def validate_title(title: str) -> None:
    if title == "":
        raise ValidationError("Title обязателен", code="invalid_title")


def validate_state_filter(state: int | None) -> None:
    if state is not None and state not in (STATE_BACKLOG, STATE_IN_PROGRESS, STATE_DONE):
        raise ValidationError("Недопустимое значение state", code="invalid_state")


def validate_tag_filter(tag_id: int | None) -> None:
    if tag_id is not None and tag_id < 1:
        raise ValidationError("Недопустимое значение tag", code="invalid_query")


class TaskService:
    """Оркестрация правил Task/Event поверх порта хранилища."""

    def __init__(
        self,
        repository: SnapshotTaskRepository | RelationalTaskRepository,
        *,
        clock: Callable[[], str] | None = None,
    ) -> None:
        self._repository = repository
        self._relational = isinstance(repository, RelationalTaskRepository)
        self._clock = clock or utc_now_iso
        self._repository.bootstrap()

    def get_task(self, task_id: int) -> Task:
        if self._relational:
            task = self._repository.get_task(task_id)
            if task is None:
                raise NotFoundError()
            return task
        task = self._find(self._repository.read_tasks(), task_id)
        if task is None:
            raise NotFoundError()
        return task

    def list_tasks(self, state: int | None = None, tag_id: int | None = None) -> list[Task]:
        validate_state_filter(state)
        validate_tag_filter(tag_id)
        if self._relational:
            return self._repository.filter_tasks(state, tag_id)
        tasks = self._repository.read_tasks()
        if state is not None:
            tasks = [task for task in tasks if task.State == state]
        if tag_id is not None:
            tasks = []
        return sorted(tasks, key=lambda task: task.ID)

    def latest_done(self, limit: int) -> list[Task]:
        if limit < 1:
            raise ValidationError("Недопустимое значение limit", code="invalid_query")
        if self._relational:
            return self._repository.latest_done_tasks(limit)
        done = [task for task in self._repository.read_tasks() if task.State == STATE_DONE]
        done.sort(key=lambda task: (task.CurrentStateAt, task.ID), reverse=True)
        return done[:limit]

    def create_task(self, title: str, description: str | None = None) -> Task:
        now = self._clock()
        clean_title = normalize_title(title)
        validate_title(clean_title)
        clean_description = normalize_description(description)
        if self._relational:
            return self._repository.insert_created_task(clean_title, clean_description, now)
        created: list[Task] = []

        def apply(
            tasks: list[Task], events: list[Event], next_id: int
        ) -> tuple[list[Task], list[Event], int]:
            task = Task(
                ID=next_id,
                Title=clean_title,
                Description=clean_description,
                CreatedAt=now,
                State=STATE_BACKLOG,
                CurrentStateAt=now,
            )
            event = Event(
                TaskID=next_id,
                StateFrom=STATE_NONE,
                StateTo=STATE_BACKLOG,
                T=now,
            )
            created.append(task)
            return [*tasks, task], [*events, event], next_id + 1

        self._repository.update(apply)
        return created[0]

    def update_task(
        self,
        task_id: int,
        *,
        title: str | None = None,
        description: str | None = None,
    ) -> Task:
        if title is None and description is None:
            raise ValidationError(
                "Нужно передать Title или Description", code="invalid_body"
            )
        clean_title = None if title is None else normalize_title(title)
        if clean_title is not None:
            validate_title(clean_title)
        clean_description = None if description is None else normalize_description(description)
        if self._relational:
            current = self._repository.get_task(task_id)
            if current is None:
                raise NotFoundError()
            new_title = current.Title if clean_title is None else clean_title
            if clean_description is None:
                new_description = current.Description
            else:
                new_description = clean_description
            return self._repository.update_task_text(
                task_id,
                title=new_title,
                description=new_description,
            )
        updated: list[Task] = []

        def apply(
            tasks: list[Task], events: list[Event], next_id: int
        ) -> tuple[list[Task], list[Event], int]:
            current = self._find(tasks, task_id)
            if current is None:
                raise NotFoundError()
            task = Task(
                ID=current.ID,
                Title=current.Title if clean_title is None else clean_title,
                Description=current.Description if clean_description is None else clean_description,
                CreatedAt=current.CreatedAt,
                State=current.State,
                CurrentStateAt=current.CurrentStateAt,
            )
            replaced = [task if item.ID == task_id else item for item in tasks]
            updated.append(task)
            return replaced, list(events), next_id

        self._repository.update(apply)
        return updated[0]

    def delete_task(self, task_id: int) -> None:
        now = self._clock()
        if self._relational:
            current = self._repository.get_task(task_id)
            if current is None:
                raise NotFoundError()
            self._repository.remove_task(task_id, current.State, now)
            return

        def apply(
            tasks: list[Task], events: list[Event], next_id: int
        ) -> tuple[list[Task], list[Event], int]:
            current = self._find(tasks, task_id)
            if current is None:
                raise NotFoundError()
            event = Event(
                TaskID=task_id,
                StateFrom=current.State,
                StateTo=STATE_NONE,
                T=now,
            )
            remaining = [task for task in tasks if task.ID != task_id]
            return remaining, [*events, event], next_id

        self._repository.update(apply)

    def transition_task(self, task_id: int) -> Task:
        now = self._clock()
        if self._relational:
            current = self._repository.get_task(task_id)
            if current is None:
                raise NotFoundError()
            nxt = NEXT_STATE.get(current.State)
            if nxt is None:
                raise InvalidTransitionError()
            return self._repository.apply_transition(task_id, current.State, nxt, now)
        moved: list[Task] = []

        def apply(
            tasks: list[Task], events: list[Event], next_id: int
        ) -> tuple[list[Task], list[Event], int]:
            current = self._find(tasks, task_id)
            if current is None:
                raise NotFoundError()
            nxt = NEXT_STATE.get(current.State)
            if nxt is None:
                raise InvalidTransitionError()
            task = Task(
                ID=current.ID,
                Title=current.Title,
                Description=current.Description,
                CreatedAt=current.CreatedAt,
                State=nxt,
                CurrentStateAt=now,
            )
            event = Event(TaskID=task_id, StateFrom=current.State, StateTo=nxt, T=now)
            replaced = [task if item.ID == task_id else item for item in tasks]
            moved.append(task)
            return replaced, [*events, event], next_id

        self._repository.update(apply)
        return moved[0]

    def metrics(self) -> Metrics:
        if self._relational:
            return self._repository.metrics_at(self._clock())
        return compute_metrics(self._repository.read_events(), self._clock())

    @staticmethod
    def _find(tasks: list[Task], task_id: int) -> Task | None:
        for task in tasks:
            if task.ID == task_id:
                return task
        return None
