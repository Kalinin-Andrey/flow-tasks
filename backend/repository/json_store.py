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
    """SnapshotTaskRepository для ./data/data.json."""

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
