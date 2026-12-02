"""Хранилище Task, Event и тегов в PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from domain.event import Event
from domain.metrics import Metrics
from domain.states import STATE_BACKLOG, STATE_NONE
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
    """RelationalTaskRepository: точечные запросы без полного снимка."""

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

    def get_task(self, task_id: int) -> Task | None:
        with self.engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT id, title, description, created_at, state, current_state_at
                    FROM task
                    WHERE id = :id
                    """
                ),
                {"id": task_id},
            ).first()
        if row is None:
            return None
        return _task_from_row(row)

    def read_events(self) -> list[Event]:
        with self.engine.connect() as connection:
            return _read_events(connection)

    def next_id(self) -> int:
        with self.engine.connect() as connection:
            row = connection.execute(text("SELECT last_value, is_called FROM task_id_seq")).one()
        last_value = int(row.last_value)
        if row.is_called:
            return last_value + 1
        return last_value

    def insert_created_task(self, title: str, description: str, created_at: str) -> Task:
        moment = _from_iso(created_at)
        with self.engine.begin() as connection:
            row = connection.execute(
                text(
                    """
                    INSERT INTO task (title, description, created_at, state, current_state_at)
                    VALUES (:title, :description, :created_at, :state, :current_state_at)
                    RETURNING id, title, description, created_at, state, current_state_at
                    """
                ),
                {
                    "title": title,
                    "description": description,
                    "created_at": moment,
                    "state": STATE_BACKLOG,
                    "current_state_at": moment,
                },
            ).one()
            task_id = int(row.id)
            connection.execute(
                text(
                    """
                    INSERT INTO event (task_id, state_from, state_to, t)
                    VALUES (:task_id, :state_from, :state_to, :t)
                    """
                ),
                {
                    "task_id": task_id,
                    "state_from": STATE_NONE,
                    "state_to": STATE_BACKLOG,
                    "t": moment,
                },
            )
        return _task_from_row(row)

    def update_task_text(self, task_id: int, *, title: str, description: str) -> Task:
        with self.engine.begin() as connection:
            row = connection.execute(
                text(
                    """
                    UPDATE task
                    SET title = :title,
                        description = :description
                    WHERE id = :id
                    RETURNING id, title, description, created_at, state, current_state_at
                    """
                ),
                {"id": task_id, "title": title, "description": description},
            ).first()
        if row is None:
            raise StorageError("задача не найдена")
        return _task_from_row(row)

    def apply_transition(
        self,
        task_id: int,
        from_state: int,
        to_state: int,
        at: str,
    ) -> Task:
        moment = _from_iso(at)
        with self.engine.begin() as connection:
            row = connection.execute(
                text(
                    """
                    UPDATE task
                    SET state = :to_state,
                        current_state_at = :at
                    WHERE id = :id
                      AND state = :from_state
                    RETURNING id, title, description, created_at, state, current_state_at
                    """
                ),
                {
                    "id": task_id,
                    "from_state": from_state,
                    "to_state": to_state,
                    "at": moment,
                },
            ).first()
            if row is None:
                raise StorageError("задача не найдена или состояние изменилось")
            connection.execute(
                text(
                    """
                    INSERT INTO event (task_id, state_from, state_to, t)
                    VALUES (:task_id, :state_from, :state_to, :t)
                    """
                ),
                {
                    "task_id": task_id,
                    "state_from": from_state,
                    "state_to": to_state,
                    "t": moment,
                },
            )
        return _task_from_row(row)

    def remove_task(self, task_id: int, from_state: int, at: str) -> None:
        moment = _from_iso(at)
        with self.engine.begin() as connection:
            row = connection.execute(
                text(
                    """
                    DELETE FROM task
                    WHERE id = :id
                    RETURNING id
                    """
                ),
                {"id": task_id},
            ).first()
            if row is None:
                raise StorageError("задача не найдена")
            connection.execute(
                text(
                    """
                    INSERT INTO event (task_id, state_from, state_to, t)
                    VALUES (:task_id, :state_from, 0, :t)
                    """
                ),
                {
                    "task_id": task_id,
                    "state_from": from_state,
                    "t": moment,
                },
            )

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


def _task_from_row(row: object) -> Task:
    return Task(
        ID=int(row.id),
        Title=str(row.title),
        Description=str(row.description),
        CreatedAt=_to_iso(row.created_at),
        State=int(row.state),
        CurrentStateAt=_to_iso(row.current_state_at),
    )


def _tasks_from_rows(rows: object) -> list[Task]:
    return [_task_from_row(row) for row in rows]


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
