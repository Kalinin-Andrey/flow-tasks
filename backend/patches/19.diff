diff --git a/domain/repository.py b/domain/repository.py
--- a/domain/repository.py
+++ b/domain/repository.py
@@ -1,7 +1,6 @@
-"""Порт хранилища для TaskService.
+"""Порты хранилища для TaskService.
 
-Контракт говорит о задачах и событиях. Класс снимка файла домену не виден:
-его держит только реализация в слое repository.
+Файл data.json работает снимком целиком. PostgreSQL — отдельными операциями.
 """
 
 from __future__ import annotations
@@ -10,6 +9,7 @@
 from typing import Protocol, runtime_checkable
 
 from domain.event import Event
+from domain.metrics import Metrics
 from domain.task import Task
 
 CommitFn = Callable[
@@ -19,7 +19,9 @@
 
 
 @runtime_checkable
-class TaskRepository(Protocol):
+class SnapshotTaskRepository(Protocol):
+    """Атомарная смена снимка задач и журнала. Реализация — JsonFileRepository."""
+
     def bootstrap(self) -> None:
         """Прочитать или создать хранилище при старте приложения."""
 
@@ -34,3 +36,62 @@
 
     def update(self, fn: CommitFn) -> None:
         """Атомарно прочитать снимок, применить fn и записать результат."""
+
+
+@runtime_checkable
+class RelationalTaskRepository(Protocol):
+    """Точечные запросы к таблицам task и event. Реализация — PostgresTaskRepository."""
+
+    def bootstrap(self) -> None:
+        """Проверить доступность базы при старте."""
+
+    def get_task(self, task_id: int) -> Task | None:
+        """Одна задача или None, если строки нет."""
+
+    def filter_tasks(self, state: int | None, tag_id: int | None) -> list[Task]:
+        """Список задач с необязательным фильтром по статусу и тегу."""
+
+    def latest_done_tasks(self, limit: int) -> list[Task]:
+        """Последние задачи в Done."""
+
+    def read_events(self) -> list[Event]:
+        """Полный журнал."""
+
+    def next_id(self) -> int:
+        """Следующий свободный id задачи."""
+
+    def metrics_at(self, now: str) -> Metrics:
+        """Метрики потока на момент now."""
+
+    def insert_created_task(
+        self,
+        title: str,
+        description: str,
+        created_at: str,
+    ) -> Task:
+        """Создать задачу в Backlog и событие создания."""
+
+    def update_task_text(
+        self,
+        task_id: int,
+        *,
+        title: str,
+        description: str,
+    ) -> Task:
+        """Изменить заголовок и описание без журнала."""
+
+    def apply_transition(
+        self,
+        task_id: int,
+        from_state: int,
+        to_state: int,
+        at: str,
+    ) -> Task:
+        """Перевести задачу и дописать событие."""
+
+    def remove_task(self, task_id: int, from_state: int, at: str) -> None:
+        """Удалить задачу и дописать событие с state_to = 0."""
+
+
+# Синоним для файлового хранилища и старых тестов.
+TaskRepository = SnapshotTaskRepository
diff --git a/domain/service.py b/domain/service.py
--- a/domain/service.py
+++ b/domain/service.py
@@ -8,7 +8,7 @@
 from domain.errors import InvalidTransitionError, NotFoundError, ValidationError
 from domain.event import Event
 from domain.metrics import Metrics, compute_metrics
-from domain.repository import TaskRepository
+from domain.repository import RelationalTaskRepository, SnapshotTaskRepository
 from domain.states import NEXT_STATE, STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS, STATE_NONE
 from domain.task import Task
 
@@ -46,19 +46,25 @@
 
 
 class TaskService:
-    """Оркестрация правил Task/Event поверх порта TaskRepository."""
+    """Оркестрация правил Task/Event поверх порта хранилища."""
 
     def __init__(
         self,
-        repository: TaskRepository,
+        repository: SnapshotTaskRepository | RelationalTaskRepository,
         *,
         clock: Callable[[], str] | None = None,
     ) -> None:
         self._repository = repository
+        self._relational = isinstance(repository, RelationalTaskRepository)
         self._clock = clock or utc_now_iso
         self._repository.bootstrap()
 
     def get_task(self, task_id: int) -> Task:
+        if self._relational:
+            task = self._repository.get_task(task_id)
+            if task is None:
+                raise NotFoundError()
+            return task
         task = self._find(self._repository.read_tasks(), task_id)
         if task is None:
             raise NotFoundError()
@@ -67,24 +73,20 @@
     def list_tasks(self, state: int | None = None, tag_id: int | None = None) -> list[Task]:
         validate_state_filter(state)
         validate_tag_filter(tag_id)
-        filtered = getattr(self._repository, "filter_tasks", None)
-        if filtered is not None:
-            return filtered(state, tag_id)
+        if self._relational:
+            return self._repository.filter_tasks(state, tag_id)
         tasks = self._repository.read_tasks()
         if state is not None:
             tasks = [task for task in tasks if task.State == state]
         if tag_id is not None:
-            linked = getattr(self._repository, "task_ids_with_tag", None)
-            ids = linked(tag_id) if linked is not None else set()
-            tasks = [task for task in tasks if task.ID in ids]
+            tasks = []
         return sorted(tasks, key=lambda task: task.ID)
 
     def latest_done(self, limit: int) -> list[Task]:
         if limit < 1:
             raise ValidationError("Недопустимое значение limit", code="invalid_query")
-        loaded = getattr(self._repository, "latest_done_tasks", None)
-        if loaded is not None:
-            return loaded(limit)
+        if self._relational:
+            return self._repository.latest_done_tasks(limit)
         done = [task for task in self._repository.read_tasks() if task.State == STATE_DONE]
         done.sort(key=lambda task: (task.CurrentStateAt, task.ID), reverse=True)
         return done[:limit]
@@ -94,6 +96,8 @@
         clean_title = normalize_title(title)
         validate_title(clean_title)
         clean_description = normalize_description(description)
+        if self._relational:
+            return self._repository.insert_created_task(clean_title, clean_description, now)
         created: list[Task] = []
 
         def apply(
@@ -134,6 +138,20 @@
         if clean_title is not None:
             validate_title(clean_title)
         clean_description = None if description is None else normalize_description(description)
+        if self._relational:
+            current = self._repository.get_task(task_id)
+            if current is None:
+                raise NotFoundError()
+            new_title = current.Title if clean_title is None else clean_title
+            if clean_description is None:
+                new_description = current.Description
+            else:
+                new_description = clean_description
+            return self._repository.update_task_text(
+                task_id,
+                title=new_title,
+                description=new_description,
+            )
         updated: list[Task] = []
 
         def apply(
@@ -159,6 +177,12 @@
 
     def delete_task(self, task_id: int) -> None:
         now = self._clock()
+        if self._relational:
+            current = self._repository.get_task(task_id)
+            if current is None:
+                raise NotFoundError()
+            self._repository.remove_task(task_id, current.State, now)
+            return
 
         def apply(
             tasks: list[Task], events: list[Event], next_id: int
@@ -179,6 +203,14 @@
 
     def transition_task(self, task_id: int) -> Task:
         now = self._clock()
+        if self._relational:
+            current = self._repository.get_task(task_id)
+            if current is None:
+                raise NotFoundError()
+            nxt = NEXT_STATE.get(current.State)
+            if nxt is None:
+                raise InvalidTransitionError()
+            return self._repository.apply_transition(task_id, current.State, nxt, now)
         moved: list[Task] = []
 
         def apply(
@@ -207,9 +239,8 @@
         return moved[0]
 
     def metrics(self) -> Metrics:
-        loaded = getattr(self._repository, "metrics_at", None)
-        if loaded is not None:
-            return loaded(self._clock())
+        if self._relational:
+            return self._repository.metrics_at(self._clock())
         return compute_metrics(self._repository.read_events(), self._clock())
 
     @staticmethod
diff --git a/domain/__init__.py b/domain/__init__.py
--- a/domain/__init__.py
+++ b/domain/__init__.py
@@ -12,7 +12,7 @@
 )
 from domain.event import Event
 from domain.metrics import Metrics
-from domain.repository import TaskRepository
+from domain.repository import RelationalTaskRepository, SnapshotTaskRepository, TaskRepository
 from domain.service import TaskService
 from domain.task import Task
 
@@ -23,6 +23,8 @@
     "Metrics",
     "NotFoundError",
     "Task",
+    "RelationalTaskRepository",
+    "SnapshotTaskRepository",
     "TaskRepository",
     "TaskService",
     "ValidationError",
diff --git a/repository/postgres_store.py b/repository/postgres_store.py
--- a/repository/postgres_store.py
+++ b/repository/postgres_store.py
@@ -10,7 +10,7 @@
 
 from domain.event import Event
 from domain.metrics import Metrics
-from domain.repository import CommitFn
+from domain.states import STATE_BACKLOG, STATE_NONE
 from domain.task import Task
 from repository.exceptions import StorageError
 
@@ -39,7 +39,7 @@
 
 
 class PostgresTaskRepository:
-    """TaskRepository поверх таблиц state, task, event, tag и task_tag."""
+    """RelationalTaskRepository: точечные запросы без полного снимка."""
 
     def __init__(self, database_url: str, *, schema: str | None = None) -> None:
         connect_args: dict[str, str] = {}
@@ -61,9 +61,21 @@
         with self.engine.connect() as connection:
             connection.execute(text("SELECT 1"))
 
-    def read_tasks(self) -> list[Task]:
-        with self.engine.connect() as connection:
-            return _read_tasks(connection)
+    def get_task(self, task_id: int) -> Task | None:
+        with self.engine.connect() as connection:
+            row = connection.execute(
+                text(
+                    """
+                    SELECT id, title, description, created_at, state, current_state_at
+                    FROM task
+                    WHERE id = :id
+                    """
+                ),
+                {"id": task_id},
+            ).first()
+        if row is None:
+            return None
+        return _task_from_row(row)
 
     def read_events(self) -> list[Event]:
         with self.engine.connect() as connection:
@@ -71,18 +83,139 @@
 
     def next_id(self) -> int:
         with self.engine.connect() as connection:
-            return _read_next_id(connection)
-
-    def update(self, fn: CommitFn) -> None:
+            row = connection.execute(text("SELECT last_value, is_called FROM task_id_seq")).one()
+        last_value = int(row.last_value)
+        if row.is_called:
+            return last_value + 1
+        return last_value
+
+    def insert_created_task(self, title: str, description: str, created_at: str) -> Task:
+        moment = _from_iso(created_at)
         with self.engine.begin() as connection:
-            connection.execute(text("SELECT pg_advisory_xact_lock(872341)"))
-            tasks = _read_tasks(connection)
-            events = _read_events(connection)
-            next_id = _read_next_id(connection)
-            new_tasks, new_events, new_next_id = fn(list(tasks), list(events), next_id)
-            _sync_tasks(connection, list(new_tasks))
-            _sync_events(connection, list(events), list(new_events))
-            _set_next_id(connection, int(new_next_id))
+            row = connection.execute(
+                text(
+                    """
+                    INSERT INTO task (title, description, created_at, state, current_state_at)
+                    VALUES (:title, :description, :created_at, :state, :current_state_at)
+                    RETURNING id, title, description, created_at, state, current_state_at
+                    """
+                ),
+                {
+                    "title": title,
+                    "description": description,
+                    "created_at": moment,
+                    "state": STATE_BACKLOG,
+                    "current_state_at": moment,
+                },
+            ).one()
+            task_id = int(row.id)
+            connection.execute(
+                text(
+                    """
+                    INSERT INTO event (task_id, state_from, state_to, t)
+                    VALUES (:task_id, :state_from, :state_to, :t)
+                    """
+                ),
+                {
+                    "task_id": task_id,
+                    "state_from": STATE_NONE,
+                    "state_to": STATE_BACKLOG,
+                    "t": moment,
+                },
+            )
+        return _task_from_row(row)
+
+    def update_task_text(self, task_id: int, *, title: str, description: str) -> Task:
+        with self.engine.begin() as connection:
+            row = connection.execute(
+                text(
+                    """
+                    UPDATE task
+                    SET title = :title,
+                        description = :description
+                    WHERE id = :id
+                    RETURNING id, title, description, created_at, state, current_state_at
+                    """
+                ),
+                {"id": task_id, "title": title, "description": description},
+            ).first()
+        if row is None:
+            raise StorageError("задача не найдена")
+        return _task_from_row(row)
+
+    def apply_transition(
+        self,
+        task_id: int,
+        from_state: int,
+        to_state: int,
+        at: str,
+    ) -> Task:
+        moment = _from_iso(at)
+        with self.engine.begin() as connection:
+            row = connection.execute(
+                text(
+                    """
+                    UPDATE task
+                    SET state = :to_state,
+                        current_state_at = :at
+                    WHERE id = :id
+                      AND state = :from_state
+                    RETURNING id, title, description, created_at, state, current_state_at
+                    """
+                ),
+                {
+                    "id": task_id,
+                    "from_state": from_state,
+                    "to_state": to_state,
+                    "at": moment,
+                },
+            ).first()
+            if row is None:
+                raise StorageError("задача не найдена или состояние изменилось")
+            connection.execute(
+                text(
+                    """
+                    INSERT INTO event (task_id, state_from, state_to, t)
+                    VALUES (:task_id, :state_from, :state_to, :t)
+                    """
+                ),
+                {
+                    "task_id": task_id,
+                    "state_from": from_state,
+                    "state_to": to_state,
+                    "t": moment,
+                },
+            )
+        return _task_from_row(row)
+
+    def remove_task(self, task_id: int, from_state: int, at: str) -> None:
+        moment = _from_iso(at)
+        with self.engine.begin() as connection:
+            row = connection.execute(
+                text(
+                    """
+                    DELETE FROM task
+                    WHERE id = :id
+                    RETURNING id
+                    """
+                ),
+                {"id": task_id},
+            ).first()
+            if row is None:
+                raise StorageError("задача не найдена")
+            connection.execute(
+                text(
+                    """
+                    INSERT INTO event (task_id, state_from, state_to, t)
+                    VALUES (:task_id, :state_from, 0, :t)
+                    """
+                ),
+                {
+                    "task_id": task_id,
+                    "state_from": from_state,
+                    "t": moment,
+                },
+            )
 
     def create_tag(self, name: str) -> int:
         clean = name.strip()
@@ -208,31 +341,19 @@
             raise StorageError("тег привязан к задаче") from exc
 
 
-def _read_tasks(connection: Connection) -> list[Task]:
-    rows = connection.execute(
-        text(
-            """
-            SELECT id, title, description, created_at, state, current_state_at
-            FROM task
-            ORDER BY id
-            """
-        )
+def _task_from_row(row: object) -> Task:
+    return Task(
+        ID=int(row.id),
+        Title=str(row.title),
+        Description=str(row.description),
+        CreatedAt=_to_iso(row.created_at),
+        State=int(row.state),
+        CurrentStateAt=_to_iso(row.current_state_at),
     )
-    return _tasks_from_rows(rows)
 
 
 def _tasks_from_rows(rows: object) -> list[Task]:
-    return [
-        Task(
-            ID=int(row.id),
-            Title=str(row.title),
-            Description=str(row.description),
-            CreatedAt=_to_iso(row.created_at),
-            State=int(row.state),
-            CurrentStateAt=_to_iso(row.current_state_at),
-        )
-        for row in rows
-    ]
+    return [_task_from_row(row) for row in rows]
 
 
 _METRICS_SQL = """
@@ -294,99 +415,3 @@
         )
         for row in rows
     ]
-
-
-def _read_next_id(connection: Connection) -> int:
-    row = connection.execute(text("SELECT last_value, is_called FROM task_id_seq")).one()
-    last_value = int(row.last_value)
-    if row.is_called:
-        return last_value + 1
-    return last_value
-
-
-def _set_next_id(connection: Connection, next_id: int) -> None:
-    connection.execute(
-        text("SELECT setval('task_id_seq', :next_id, false)"),
-        {"next_id": next_id},
-    )
-
-
-def _sync_tasks(connection: Connection, tasks: list[Task]) -> None:
-    current_ids = {int(row.id) for row in connection.execute(text("SELECT id FROM task"))}
-    new_ids = {task.ID for task in tasks}
-    for gone in current_ids - new_ids:
-        connection.execute(text("DELETE FROM task WHERE id = :id"), {"id": gone})
-    for task in tasks:
-        params = {
-            "id": task.ID,
-            "title": task.Title,
-            "description": task.Description,
-            "created_at": _from_iso(task.CreatedAt),
-            "state": task.State,
-            "current_state_at": _from_iso(task.CurrentStateAt),
-        }
-        if task.ID in current_ids:
-            connection.execute(
-                text(
-                    """
-                    UPDATE task
-                    SET title = :title,
-                        description = :description,
-                        created_at = :created_at,
-                        state = :state,
-                        current_state_at = :current_state_at
-                    WHERE id = :id
-                    """
-                ),
-                params,
-            )
-        else:
-            connection.execute(
-                text(
-                    """
-                    INSERT INTO task (
-                        id, title, description, created_at, state, current_state_at
-                    )
-                    OVERRIDING SYSTEM VALUE
-                    VALUES (
-                        :id, :title, :description, :created_at, :state, :current_state_at
-                    )
-                    """
-                ),
-                params,
-            )
-
-
-def _same_event(stored: Event, incoming: Event) -> bool:
-    return (
-        stored.TaskID == incoming.TaskID
-        and stored.StateFrom == incoming.StateFrom
-        and stored.StateTo == incoming.StateTo
-        and stored.T == _to_iso(_from_iso(incoming.T))
-    )
-
-
-def _sync_events(connection: Connection, stored: list[Event], events: list[Event]) -> None:
-    prefix = len(stored) <= len(events) and all(
-        _same_event(old, new) for old, new in zip(stored, events, strict=False)
-    )
-    if prefix:
-        fresh = events[len(stored) :]
-    else:
-        connection.execute(text("DELETE FROM event"))
-        fresh = events
-    for event in fresh:
-        connection.execute(
-            text(
-                """
-                INSERT INTO event (task_id, state_from, state_to, t)
-                VALUES (:task_id, :state_from, :state_to, :t)
-                """
-            ),
-            {
-                "task_id": event.TaskID,
-                "state_from": event.StateFrom,
-                "state_to": event.StateTo,
-                "t": _from_iso(event.T),
-            },
-        )
diff --git a/repository/json_store.py b/repository/json_store.py
--- a/repository/json_store.py
+++ b/repository/json_store.py
@@ -25,7 +25,7 @@
 
 
 class JsonFileRepository:
-    """Реализация TaskRepository для ./data/data.json."""
+    """SnapshotTaskRepository для ./data/data.json."""
 
     def __init__(
         self,
diff --git a/tests/test_repository.py b/tests/test_repository.py
--- a/tests/test_repository.py
+++ b/tests/test_repository.py
@@ -13,7 +13,7 @@
 from sqlalchemy.exc import IntegrityError
 
 from domain.event import Event
-from domain.repository import TaskRepository
+from domain.repository import RelationalTaskRepository, SnapshotTaskRepository, TaskRepository
 from domain.task import Task
 from repository.exceptions import LockTimeoutError, SnapshotParseError, StorageError
 from repository.json_store import JsonFileRepository, parse_snapshot, serialize_snapshot
@@ -31,7 +31,8 @@
     return JsonFileRepository(data_dir, lock_poll_interval=0.01)
 
 
-def test_json_repository_satisfies_task_repository_protocol(repo: JsonFileRepository) -> None:
+def test_json_repository_satisfies_snapshot_protocol(repo: JsonFileRepository) -> None:
+    assert isinstance(repo, SnapshotTaskRepository)
     assert isinstance(repo, TaskRepository)
 
 
@@ -335,35 +336,24 @@
         admin.dispose()
 
 
-def _remember_task(tasks: list[Task], events: list[Event], next_id: int, title: str):
-    task = Task(
-        ID=next_id,
-        Title=title,
-        Description="",
-        CreatedAt="2026-11-18T12:00:00.000Z",
-        State=1,
-        CurrentStateAt="2026-11-18T12:00:00.000Z",
-    )
-    event = Event(TaskID=next_id, StateFrom=0, StateTo=1, T=task.CreatedAt)
-    return [*tasks, task], [*events, event], next_id + 1
-
-
-def test_postgres_repository_satisfies_protocol(pg_repo: PostgresTaskRepository) -> None:
-    assert isinstance(pg_repo, TaskRepository)
+def _seed_task(pg_repo: PostgresTaskRepository, title: str) -> Task:
+    return pg_repo.insert_created_task(title, "", "2026-11-18T12:00:00.000Z")
+
+
+def test_postgres_repository_satisfies_relational_protocol(pg_repo: PostgresTaskRepository) -> None:
+    assert isinstance(pg_repo, RelationalTaskRepository)
 
 
 def test_postgres_task_roundtrip_and_next_id(pg_repo: PostgresTaskRepository) -> None:
     assert pg_repo.next_id() == 1
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Одна"))
+    task = _seed_task(pg_repo, "Одна")
     assert pg_repo.next_id() == 2
-    assert pg_repo.read_tasks()[0].Title == "Одна"
+    assert task.Title == "Одна"
     assert pg_repo.read_task_tags(1) == []
 
 
 def test_task_accepts_zero_one_or_many_tags(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(
-        lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "С тегами")
-    )
+    _seed_task(pg_repo, "С тегами")
     assert pg_repo.read_task_tags(1) == []
     only = pg_repo.create_tag("solo")
     pg_repo.set_task_tags(1, [only])
@@ -375,7 +365,7 @@
 
 
 def test_same_tag_cannot_be_attached_twice(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Пара"))
+    _seed_task(pg_repo, "Пара")
     tag_id = pg_repo.create_tag("once")
     pg_repo.set_task_tags(1, [tag_id])
     with pytest.raises(StorageError):
@@ -393,8 +383,8 @@
 
 
 def test_one_tag_can_mark_several_tasks(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "A"))
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "B"))
+    _seed_task(pg_repo, "A")
+    _seed_task(pg_repo, "B")
     tag_id = pg_repo.create_tag("общий")
     pg_repo.set_task_tags(1, [tag_id])
     pg_repo.set_task_tags(2, [tag_id])
@@ -403,7 +393,7 @@
 
 
 def test_replacing_tags_drops_the_previous_set(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Смена"))
+    _seed_task(pg_repo, "Смена")
     first = pg_repo.create_tag("первый")
     second = pg_repo.create_tag("второй")
     pg_repo.set_task_tags(1, [first])
@@ -412,7 +402,7 @@
 
 
 def test_unknown_tag_does_not_change_existing_links(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Чужой"))
+    _seed_task(pg_repo, "Чужой")
     tag_id = pg_repo.create_tag("свой")
     pg_repo.set_task_tags(1, [tag_id])
     with pytest.raises(StorageError):
@@ -421,16 +411,11 @@
 
 
 def test_delete_task_keeps_tag_and_journal(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Удалить"))
+    _seed_task(pg_repo, "Удалить")
     tag_id = pg_repo.create_tag("живёт")
     pg_repo.set_task_tags(1, [tag_id])
-
-    def drop(tasks: list[Task], events: list[Event], next_id: int):
-        event = Event(TaskID=1, StateFrom=1, StateTo=0, T="2026-11-18T13:00:00.000Z")
-        return [], [*events, event], next_id
-
-    pg_repo.update(drop)
-    assert pg_repo.read_tasks() == []
+    pg_repo.remove_task(1, 1, "2026-11-18T13:00:00.000Z")
+    assert pg_repo.filter_tasks(None, None) == []
     assert [event.StateTo for event in pg_repo.read_events()] == [1, 0]
     assert pg_repo.list_tags() == [(tag_id, "живёт")]
     assert pg_repo.read_task_tags(1) == []
@@ -439,7 +424,7 @@
 
 
 def test_used_tag_cannot_be_deleted(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Держит"))
+    _seed_task(pg_repo, "Держит")
     tag_id = pg_repo.create_tag("занят")
     pg_repo.set_task_tags(1, [tag_id])
     with pytest.raises(StorageError):
@@ -448,7 +433,7 @@
 
 
 def test_duplicate_task_tag_pair_rejected_by_database(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Пара"))
+    _seed_task(pg_repo, "Пара")
     tag_id = pg_repo.create_tag("повтор")
     pg_repo.set_task_tags(1, [tag_id])
     with pytest.raises(IntegrityError):
@@ -461,8 +446,9 @@
 
 
 def test_task_rejects_status_outside_state_table(pg_repo: PostgresTaskRepository) -> None:
-    pg_repo.update(lambda tasks, events, next_id: _remember_task(tasks, events, next_id, "Статус"))
+    _seed_task(pg_repo, "Статус")
     with pytest.raises(IntegrityError):
         with pg_repo.engine.begin() as connection:
             connection.execute(text("UPDATE task SET state = 0 WHERE id = 1"))
-    assert pg_repo.read_tasks()[0].State == 1
+    assert pg_repo.get_task(1) is not None
+    assert pg_repo.get_task(1).State == 1
