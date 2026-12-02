# Запрос к ИИ
## Мой промпт
Контракт TaskRepository остался оптимизированным под работу с файлом: при обновлении задачи  читает все строки и в _sync_tasks обновляет каждую задачу, даже если изменился заголовок одной.

От этого расходится модель. В doc/db/queries.md переход — один UPDATE по id и одна вставка в event. В коде переход собирает новый полный список и записывает его обратно.

Необходимо сделать рефакторинг и развести два контракта:
    - снимок оставить для data.json;
    - для PostgreSQL описать операции, которые база уже умеет: создать, изменить текст, перевести состояние, удалить, отфильтровать список и т.д.

Все изменения верни только в формате unified diff.

`domain/repository.py`:
```
"""Порт хранилища для TaskService.

Контракт говорит о задачах и событиях. Класс снимка файла домену не виден:
его держит только реализация в слое repository.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from domain.event import Event
from domain.task import Task

CommitFn = Callable[
    [list[Task], list[Event], int],
    tuple[list[Task], list[Event], int],
]


@runtime_checkable
class TaskRepository(Protocol):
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

```

`domain/service.py`:
```
"""Бизнес-операции FlowTasks. Слой api вызывает только этот класс."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from domain.errors import InvalidTransitionError, NotFoundError, ValidationError
from domain.event import Event
from domain.metrics import Metrics, compute_metrics
from domain.repository import TaskRepository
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
    """Оркестрация правил Task/Event поверх порта TaskRepository."""

    def __init__(
        self,
        repository: TaskRepository,
        *,
        clock: Callable[[], str] | None = None,
    ) -> None:
        self._repository = repository
        self._clock = clock or utc_now_iso
        self._repository.bootstrap()

    def get_task(self, task_id: int) -> Task:
        task = self._find(self._repository.read_tasks(), task_id)
        if task is None:
            raise NotFoundError()
        return task

    def list_tasks(self, state: int | None = None, tag_id: int | None = None) -> list[Task]:
        validate_state_filter(state)
        validate_tag_filter(tag_id)
        filtered = getattr(self._repository, "filter_tasks", None)
        if filtered is not None:
            return filtered(state, tag_id)
        tasks = self._repository.read_tasks()
        if state is not None:
            tasks = [task for task in tasks if task.State == state]
        if tag_id is not None:
            linked = getattr(self._repository, "task_ids_with_tag", None)
            ids = linked(tag_id) if linked is not None else set()
            tasks = [task for task in tasks if task.ID in ids]
        return sorted(tasks, key=lambda task: task.ID)

    def latest_done(self, limit: int) -> list[Task]:
        if limit < 1:
            raise ValidationError("Недопустимое значение limit", code="invalid_query")
        loaded = getattr(self._repository, "latest_done_tasks", None)
        if loaded is not None:
            return loaded(limit)
        done = [task for task in self._repository.read_tasks() if task.State == STATE_DONE]
        done.sort(key=lambda task: (task.CurrentStateAt, task.ID), reverse=True)
        return done[:limit]

    def create_task(self, title: str, description: str | None = None) -> Task:
        now = self._clock()
        clean_title = normalize_title(title)
        validate_title(clean_title)
        clean_description = normalize_description(description)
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
        loaded = getattr(self._repository, "metrics_at", None)
        if loaded is not None:
            return loaded(self._clock())
        return compute_metrics(self._repository.read_events(), self._clock())

    @staticmethod
    def _find(tasks: list[Task], task_id: int) -> Task | None:
        for task in tasks:
            if task.ID == task_id:
                return task
        return None

```

`repository/json_store.py`:
```
"""Файловое хранилище data.json с lock и атомарной записью."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from domain.event import Event
from domain.repository import CommitFn
from domain.task import Task
from repository.exceptions import LockTimeoutError, SnapshotParseError, StorageError
from repository.snapshot import Snapshot, empty_snapshot, utc_now_version

DEFAULT_LOCK_TTL_SECONDS = 10.0
DEFAULT_LOCK_POLL_INTERVAL = 0.05
DEFAULT_MAX_LOCK_ATTEMPTS = 1000

DATA_FILE_NAME = "data.json"
LOCK_FILE_NAME = ".lock"
CORRUPT_PREFIX = "data.json.corrupted-"


class JsonFileRepository:
    """Реализация TaskRepository для ./data/data.json."""

    def __init__(
        self,
        data_dir: Path | str = Path("data"),
        *,
        lock_ttl_seconds: float = DEFAULT_LOCK_TTL_SECONDS,
        lock_poll_interval: float = 0.05,
        max_lock_attempts: int = DEFAULT_MAX_LOCK_ATTEMPTS,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_file = self.data_dir / DATA_FILE_NAME
        self.lock_file = self.data_dir / LOCK_FILE_NAME
        self.lock_ttl_seconds = lock_ttl_seconds
        self.lock_poll_interval = lock_poll_interval
        self.max_lock_attempts = max_lock_attempts

    def load_initial(self) -> Snapshot:
        self._ensure_data_dir()
        if not self.data_file.exists():
            snapshot = empty_snapshot()
            return self.mutate(lambda _: snapshot)
        try:
            return self._reload_snapshot()
        except SnapshotParseError:
            self._archive_corrupted()
            snapshot = empty_snapshot()
            return self.mutate(lambda _: snapshot)

    def read_current(self) -> Snapshot:
        self._ensure_data_dir()
        if not self.data_file.exists():
            raise StorageError("data.json отсутствует")
        return self._reload_snapshot()

    def mutate(self, update_fn: Callable[[Snapshot], Snapshot]) -> Snapshot:
        for _ in range(self.max_lock_attempts):
            self._acquire_lock()
            try:
                current = self._reload_snapshot_or_empty()
                updated = update_fn(current)
                updated.version = utc_now_version()
                self._write_snapshot_atomic(updated)
                return updated
            finally:
                self._release_lock()
        raise LockTimeoutError("mutate: не удалось получить lock")

    def save_snapshot(self, snapshot: Snapshot) -> Snapshot:
        replacement = Snapshot(
            version=snapshot.version,
            next_id=snapshot.next_id,
            tasks=list(snapshot.tasks),
            events=list(snapshot.events),
        )
        return self.mutate(lambda _: replacement)

    def bootstrap(self) -> None:
        self.load_initial()

    def read_tasks(self) -> list[Task]:
        return list(self.read_current().tasks)

    def read_events(self) -> list[Event]:
        return list(self.read_current().events)

    def next_id(self) -> int:
        return self.read_current().next_id

    def update(self, fn: CommitFn) -> None:
        def wrapped(snapshot: Snapshot) -> Snapshot:
            tasks, events, new_next_id = fn(
                list(snapshot.tasks),
                list(snapshot.events),
                snapshot.next_id,
            )
            snapshot.tasks = list(tasks)
            snapshot.events = list(events)
            snapshot.next_id = int(new_next_id)
            return snapshot

        self.mutate(wrapped)

    def _ensure_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def _reload_snapshot(self) -> Snapshot:
        return parse_snapshot(self.data_file.read_text(encoding="utf-8"))

    def _reload_snapshot_or_empty(self) -> Snapshot:
        if not self.data_file.exists():
            return empty_snapshot()
        return self._reload_snapshot()

    def _archive_corrupted(self) -> None:
        if not self.data_file.exists():
            return
        marker = utc_now_version().replace(":", "-")
        target = self.data_dir / f"{CORRUPT_PREFIX}{marker}"
        suffix = 0
        while target.exists():
            suffix += 1
            target = self.data_dir / f"{CORRUPT_PREFIX}{marker}-{suffix}"
        self.data_file.replace(target)

    def _acquire_lock(self) -> None:
        self._ensure_data_dir()
        for attempt in range(self.max_lock_attempts):
            try:
                with self.lock_file.open("x", encoding="utf-8"):
                    return
            except FileExistsError:
                try:
                    stale = self._lock_is_stale()
                except FileNotFoundError:
                    continue
                if stale:
                    self.lock_file.unlink(missing_ok=True)
                    continue
                if attempt + 1 >= self.max_lock_attempts:
                    raise LockTimeoutError("lock не получен за max_lock_attempts") from None
                time.sleep(self.lock_poll_interval)
        raise LockTimeoutError("lock не получен")

    def _lock_is_stale(self) -> bool:
        try:
            modified = self.lock_file.stat().st_mtime
        except FileNotFoundError:
            return True
        return (time.time() - modified) >= self.lock_ttl_seconds

    def _release_lock(self) -> None:
        self.lock_file.unlink(missing_ok=True)

    def _write_snapshot_atomic(self, snapshot: Snapshot) -> None:
        self._ensure_data_dir()
        marker = snapshot.version.replace(":", "-")
        temp_path = self.data_dir / f"data-{marker}.json"
        try:
            temp_path.write_text(serialize_snapshot(snapshot), encoding="utf-8")
            os.replace(temp_path, self.data_file)
        except OSError as exc:
            raise StorageError("ошибка атомарной записи") from exc
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)


def serialize_snapshot(snapshot: Snapshot) -> str:
    body = snapshot.to_dict()
    return json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def parse_snapshot(raw: str) -> Snapshot:
    try:
        data: Any = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SnapshotParseError("невалидный JSON") from exc
    if not isinstance(data, dict):
        raise SnapshotParseError("корень JSON должен быть объектом")
    for key in ("version", "next_id", "tasks", "events"):
        if key not in data:
            raise SnapshotParseError(f"нет ключа {key!r}")
    if not isinstance(data["version"], str):
        raise SnapshotParseError("version должна быть строкой")
    if not isinstance(data["next_id"], int):
        raise SnapshotParseError("next_id должен быть int")
    if not isinstance(data["tasks"], list):
        raise SnapshotParseError("tasks должен быть массивом")
    if not isinstance(data["events"], list):
        raise SnapshotParseError("events должен быть массивом")
    try:
        return Snapshot.from_dict(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise SnapshotParseError("некорректная структура Task/Event") from exc

```

`repository/postgres_store.py`:
```
"""Хранилище Task, Event и тегов в PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from domain.event import Event
from domain.metrics import Metrics
from domain.repository import CommitFn
from domain.task import Task
from repository.exceptions import StorageError


def driver_url(url: str) -> str:
    if url.startswith("postgresql+psycopg://"):
        return url
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def _from_iso(value: str) -> datetime:
    text_value = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(text_value)


def _to_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    moment = value.astimezone(UTC)
    millis = moment.microsecond // 1000
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{millis:03d}Z"


class PostgresTaskRepository:
    """TaskRepository поверх таблиц state, task, event, tag и task_tag."""

    def __init__(self, database_url: str, *, schema: str | None = None) -> None:
        connect_args: dict[str, str] = {}
        if schema is not None:
            if not schema.isidentifier():
                raise StorageError("некорректное имя схемы")
            connect_args["options"] = f"-csearch_path={schema}"
        connect_args.setdefault("connect_timeout", "5")
        self.engine: Engine = create_engine(
            driver_url(database_url),
            connect_args=connect_args,
            pool_pre_ping=True,
        )

    def close(self) -> None:
        self.engine.dispose()

    def bootstrap(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def read_tasks(self) -> list[Task]:
        with self.engine.connect() as connection:
            return _read_tasks(connection)

    def read_events(self) -> list[Event]:
        with self.engine.connect() as connection:
            return _read_events(connection)

    def next_id(self) -> int:
        with self.engine.connect() as connection:
            return _read_next_id(connection)

    def update(self, fn: CommitFn) -> None:
        with self.engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(872341)"))
            tasks = _read_tasks(connection)
            events = _read_events(connection)
            next_id = _read_next_id(connection)
            new_tasks, new_events, new_next_id = fn(list(tasks), list(events), next_id)
            _sync_tasks(connection, list(new_tasks))
            _sync_events(connection, list(events), list(new_events))
            _set_next_id(connection, int(new_next_id))

    def create_tag(self, name: str) -> int:
        clean = name.strip()
        if clean == "":
            raise StorageError("пустое имя тега")
        try:
            with self.engine.begin() as connection:
                row = connection.execute(
                    text("INSERT INTO tag (name) VALUES (:name) RETURNING id"),
                    {"name": clean},
                ).one()
        except IntegrityError as exc:
            raise StorageError("тег с таким именем уже есть") from exc
        return int(row.id)

    def list_tags(self) -> list[tuple[int, str]]:
        with self.engine.connect() as connection:
            rows = connection.execute(text("SELECT id, name FROM tag ORDER BY name, id"))
            return [(int(row.id), str(row.name)) for row in rows]

    def read_task_tags(self, task_id: int) -> list[int]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT task_tag.tag_id
                    FROM task_tag
                    JOIN tag ON tag.id = task_tag.tag_id
                    WHERE task_tag.task_id = :task_id
                    ORDER BY tag.name, tag.id
                    """
                ),
                {"task_id": task_id},
            )
            return [int(row.tag_id) for row in rows]

    def set_task_tags(self, task_id: int, tag_ids: list[int]) -> None:
        if len(tag_ids) != len(set(tag_ids)):
            raise StorageError("один и тот же тег передан дважды")
        try:
            with self.engine.begin() as connection:
                found = connection.execute(
                    text("SELECT 1 FROM task WHERE id = :id"),
                    {"id": task_id},
                ).first()
                if found is None:
                    raise StorageError("задача не найдена")
                connection.execute(
                    text("DELETE FROM task_tag WHERE task_id = :task_id"),
                    {"task_id": task_id},
                )
                for tag_id in tag_ids:
                    connection.execute(
                        text(
                            """
                            INSERT INTO task_tag (task_id, tag_id)
                            VALUES (:task_id, :tag_id)
                            """
                        ),
                        {"task_id": task_id, "tag_id": tag_id},
                    )
        except IntegrityError as exc:
            raise StorageError("нельзя привязать тег") from exc

    def filter_tasks(self, state: int | None, tag_id: int | None) -> list[Task]:
        clauses: list[str] = []
        params: dict[str, int] = {}
        if state is not None:
            clauses.append("state = :state")
            params["state"] = state
        if tag_id is not None:
            clauses.append(
                "EXISTS ("
                "SELECT 1 FROM task_tag "
                "WHERE task_tag.task_id = task.id AND task_tag.tag_id = :tag_id"
                ")"
            )
            params["tag_id"] = tag_id
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        statement = text(
            f"""
            SELECT id, title, description, created_at, state, current_state_at
            FROM task
            {where}
            ORDER BY id
            """
        )
        with self.engine.connect() as connection:
            return _tasks_from_rows(connection.execute(statement, params))

    def latest_done_tasks(self, limit: int) -> list[Task]:
        statement = text(
            """
            SELECT id, title, description, created_at, state, current_state_at
            FROM task
            WHERE state = 3
            ORDER BY current_state_at DESC, id DESC
            LIMIT :limit
            """
        )
        with self.engine.connect() as connection:
            return _tasks_from_rows(connection.execute(statement, {"limit": limit}))

    def metrics_at(self, now: str) -> Metrics:
        with self.engine.connect() as connection:
            row = connection.execute(text(_METRICS_SQL), {"moment": _from_iso(now)}).one()
        return Metrics(
            CycleTime=float(row.cycle_time),
            LeadTime=float(row.lead_time),
            Throughput=int(row.throughput),
        )

    def delete_tag(self, tag_id: int) -> None:
        try:
            with self.engine.begin() as connection:
                result = connection.execute(
                    text("DELETE FROM tag WHERE id = :id"),
                    {"id": tag_id},
                )
                if result.rowcount == 0:
                    raise StorageError("тег не найден")
        except IntegrityError as exc:
            raise StorageError("тег привязан к задаче") from exc


def _read_tasks(connection: Connection) -> list[Task]:
    rows = connection.execute(
        text(
            """
            SELECT id, title, description, created_at, state, current_state_at
            FROM task
            ORDER BY id
            """
        )
    )
    return _tasks_from_rows(rows)


def _tasks_from_rows(rows: object) -> list[Task]:
    return [
        Task(
            ID=int(row.id),
            Title=str(row.title),
            Description=str(row.description),
            CreatedAt=_to_iso(row.created_at),
            State=int(row.state),
            CurrentStateAt=_to_iso(row.current_state_at),
        )
        for row in rows
    ]


_METRICS_SQL = """
WITH started AS (
    SELECT DISTINCT ON (task_id) task_id, t AS started_at
    FROM event
    WHERE state_to = 2
    ORDER BY task_id, id
),
created AS (
    SELECT DISTINCT ON (task_id) task_id, t AS created_at
    FROM event
    WHERE state_from = 0 AND state_to = 1
    ORDER BY task_id, id
),
finished AS (
    SELECT DISTINCT ON (task_id) task_id, t AS finished_at
    FROM event
    WHERE state_to = 3
    ORDER BY task_id, id
)
SELECT
    COALESCE((
        SELECT avg(EXTRACT(EPOCH FROM (finished.finished_at - started.started_at)))
        FROM finished
        JOIN started USING (task_id)
    ), 0) AS cycle_time,
    COALESCE((
        SELECT avg(EXTRACT(EPOCH FROM (finished.finished_at - created.created_at)))
        FROM finished
        JOIN created USING (task_id)
    ), 0) AS lead_time,
    (
        SELECT count(*)::int
        FROM event
        WHERE state_to = 3
          AND t >= :moment - interval '7 days'
          AND t <= :moment
    ) AS throughput
"""


def _read_events(connection: Connection) -> list[Event]:
    rows = connection.execute(
        text(
            """
            SELECT task_id, state_from, state_to, t AS event_time
            FROM event
            ORDER BY id
            """
        )
    )
    return [
        Event(
            TaskID=int(row.task_id),
            StateFrom=int(row.state_from),
            StateTo=int(row.state_to),
            T=_to_iso(row.event_time),
        )
        for row in rows
    ]


def _read_next_id(connection: Connection) -> int:
    row = connection.execute(text("SELECT last_value, is_called FROM task_id_seq")).one()
    last_value = int(row.last_value)
    if row.is_called:
        return last_value + 1
    return last_value


def _set_next_id(connection: Connection, next_id: int) -> None:
    connection.execute(
        text("SELECT setval('task_id_seq', :next_id, false)"),
        {"next_id": next_id},
    )


def _sync_tasks(connection: Connection, tasks: list[Task]) -> None:
    current_ids = {int(row.id) for row in connection.execute(text("SELECT id FROM task"))}
    new_ids = {task.ID for task in tasks}
    for gone in current_ids - new_ids:
        connection.execute(text("DELETE FROM task WHERE id = :id"), {"id": gone})
    for task in tasks:
        params = {
            "id": task.ID,
            "title": task.Title,
            "description": task.Description,
            "created_at": _from_iso(task.CreatedAt),
            "state": task.State,
            "current_state_at": _from_iso(task.CurrentStateAt),
        }
        if task.ID in current_ids:
            connection.execute(
                text(
                    """
                    UPDATE task
                    SET title = :title,
                        description = :description,
                        created_at = :created_at,
                        state = :state,
                        current_state_at = :current_state_at
                    WHERE id = :id
                    """
                ),
                params,
            )
        else:
            connection.execute(
                text(
                    """
                    INSERT INTO task (
                        id, title, description, created_at, state, current_state_at
                    )
                    OVERRIDING SYSTEM VALUE
                    VALUES (
                        :id, :title, :description, :created_at, :state, :current_state_at
                    )
                    """
                ),
                params,
            )


def _same_event(stored: Event, incoming: Event) -> bool:
    return (
        stored.TaskID == incoming.TaskID
        and stored.StateFrom == incoming.StateFrom
        and stored.StateTo == incoming.StateTo
        and stored.T == _to_iso(_from_iso(incoming.T))
    )


def _sync_events(connection: Connection, stored: list[Event], events: list[Event]) -> None:
    prefix = len(stored) <= len(events) and all(
        _same_event(old, new) for old, new in zip(stored, events, strict=False)
    )
    if prefix:
        fresh = events[len(stored) :]
    else:
        connection.execute(text("DELETE FROM event"))
        fresh = events
    for event in fresh:
        connection.execute(
            text(
                """
                INSERT INTO event (task_id, state_from, state_to, t)
                VALUES (:task_id, :state_from, :state_to, :t)
                """
            ),
            {
                "task_id": event.TaskID,
                "state_from": event.StateFrom,
                "state_to": event.StateTo,
                "t": _from_iso(event.T),
            },
        )

```

## Почему этот запрос безопасен
- Почему запрос не нарушает правила ИБ: 
        запрос не содержит персональных данных;
        запрос не содержит секретов;
        запрос не содержит конфеденциальной информации.
- Какие меры предосторожности приняты:
        использованы только чисто технический код приложения.




