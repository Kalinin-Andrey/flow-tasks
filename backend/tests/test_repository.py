"""Тесты слоя repository. План: doc/testing/repository.md."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from domain.event import Event
from domain.repository import RelationalTaskRepository, SnapshotTaskRepository, TaskRepository
from domain.task import Task
from repository.exceptions import LockTimeoutError, SnapshotParseError, StorageError
from repository.json_store import JsonFileRepository, parse_snapshot, serialize_snapshot
from repository.postgres_store import PostgresTaskRepository
from repository.snapshot import Snapshot, empty_snapshot


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def repo(data_dir: Path) -> JsonFileRepository:
    return JsonFileRepository(data_dir, lock_poll_interval=0.01)


def test_json_repository_satisfies_snapshot_protocol(repo: JsonFileRepository) -> None:
    assert isinstance(repo, SnapshotTaskRepository)
    assert isinstance(repo, TaskRepository)


def test_load_initial_creates_empty_data_json(data_dir: Path, repo: JsonFileRepository) -> None:
    snapshot = repo.load_initial()
    assert snapshot.next_id == 1
    assert snapshot.tasks == []
    assert snapshot.events == []
    assert (data_dir / "data.json").is_file()
    assert not (data_dir / ".lock").exists()


def test_load_initial_valid_file_unchanged_version(data_dir: Path) -> None:
    repo = JsonFileRepository(data_dir)
    first = repo.load_initial()
    path = data_dir / "data.json"
    raw_before = path.read_text(encoding="utf-8")
    second_repo = JsonFileRepository(data_dir)
    second = second_repo.load_initial()
    assert second.version == first.version
    assert path.read_text(encoding="utf-8") == raw_before


def test_read_current_matches_disk(repo: JsonFileRepository) -> None:
    repo.load_initial()
    on_disk = parse_snapshot((repo.data_file).read_text(encoding="utf-8"))
    assert repo.read_current().to_dict() == on_disk.to_dict()


def test_read_current_missing_raises(repo: JsonFileRepository) -> None:
    with pytest.raises(StorageError):
        repo.read_current()


def test_mutate_persists_task_and_event(repo: JsonFileRepository) -> None:
    repo.load_initial()

    def add_task(snap: Snapshot) -> Snapshot:
        task = Task(
            ID=snap.next_id,
            Title="Задача",
            Description="",
            CreatedAt="2026-11-11T12:00:00Z",
            State=1,
            CurrentStateAt="2026-11-11T12:00:00Z",
        )
        event = Event(TaskID=task.ID, StateFrom=0, StateTo=1, T=task.CreatedAt)
        snap.tasks.append(task)
        snap.events.append(event)
        snap.next_id += 1
        return snap

    updated = repo.mutate(add_task)
    reloaded = JsonFileRepository(repo.data_dir).load_initial()
    assert len(reloaded.tasks) == 1
    assert len(reloaded.events) == 1
    assert reloaded.tasks[0].Title == "Задача"
    assert updated.version != ""
    assert not repo.lock_file.exists()


def test_mutate_updates_version(
    repo: JsonFileRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    versions = iter(
        [
            "2026-11-11T12:00:00Z",
            "2026-11-11T12:00:01Z",
            "2026-11-11T12:00:02Z",
            "2026-11-11T12:00:03Z",
        ]
    )
    monkeypatch.setattr(
        "repository.json_store.utc_now_version",
        lambda: next(versions),
    )
    first = repo.load_initial()
    second = repo.mutate(lambda s: s)
    assert second.version != first.version


def test_save_snapshot_interface(repo: JsonFileRepository) -> None:
    repo.load_initial()
    snap = empty_snapshot(version="2026-11-11T12:00:00Z")
    snap.next_id = 3
    saved = repo.save_snapshot(snap)
    current = repo.read_current()
    assert saved.next_id == 3
    assert current.next_id == 3


def test_events_never_shrink_on_mutate(repo: JsonFileRepository) -> None:
    repo.load_initial()

    def add_event(snap: Snapshot, n: int) -> Snapshot:
        snap.events.append(Event(TaskID=1, StateFrom=0, StateTo=1, T=f"2026-11-11T12:00:{n:02d}Z"))
        return snap

    repo.mutate(lambda s: add_event(s, 0))
    before = repo.read_current()
    prefix = [e.to_dict() for e in before.events]
    repo.mutate(lambda s: add_event(s, 1))
    after = repo.read_current()
    assert [e.to_dict() for e in after.events[: len(prefix)]] == prefix


def test_bootstrap_archives_corrupt_json(data_dir: Path) -> None:
    data_dir.mkdir(parents=True)
    (data_dir / "data.json").write_text("{not json", encoding="utf-8")
    repo = JsonFileRepository(data_dir, lock_poll_interval=0.01)
    snapshot = repo.load_initial()
    assert snapshot.tasks == []
    assert list(data_dir.glob("data.json.corrupted-*"))
    assert json.loads((data_dir / "data.json").read_text(encoding="utf-8"))["next_id"] == 1


def test_bootstrap_archives_wrong_schema(data_dir: Path) -> None:
    data_dir.mkdir(parents=True)
    (data_dir / "data.json").write_text(json.dumps({"version": "x"}), encoding="utf-8")
    repo = JsonFileRepository(data_dir, lock_poll_interval=0.01)
    with pytest.raises(SnapshotParseError):
        parse_snapshot((data_dir / "data.json").read_text(encoding="utf-8"))
    snapshot = repo.load_initial()
    assert snapshot.events == []


def test_utf8_roundtrip(repo: JsonFileRepository) -> None:
    repo.load_initial()

    def add(snap: Snapshot) -> Snapshot:
        snap.tasks.append(
            Task(
                ID=1,
                Title="Задача, с запятой",
                Description="Описание «тест»",
                CreatedAt="2026-11-11T12:00:00Z",
                State=1,
                CurrentStateAt="2026-11-11T12:00:00Z",
            )
        )
        snap.next_id = 2
        return snap

    repo.mutate(add)
    body = repo.data_file.read_text(encoding="utf-8")
    assert "Задача, с запятой" in body
    assert repo.read_current().tasks[0].Title == "Задача, с запятой"


def test_stale_lock_is_replaced(data_dir: Path) -> None:
    repo = JsonFileRepository(data_dir, lock_ttl_seconds=0.2, lock_poll_interval=0.01)
    repo.load_initial()
    repo.lock_file.touch()
    old = time.time() - 5
    os.utime(repo.lock_file, (old, old))
    repo.mutate(lambda s: s)
    assert not repo.lock_file.exists()


def test_lock_timeout_when_held(data_dir: Path) -> None:
    repo = JsonFileRepository(
        data_dir,
        lock_poll_interval=0.01,
        max_lock_attempts=3,
        lock_ttl_seconds=3600,
    )
    repo.load_initial()
    repo.lock_file.touch()
    with pytest.raises(LockTimeoutError):
        repo.mutate(lambda s: s)


def test_release_lock_after_failed_write(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = JsonFileRepository(data_dir, lock_poll_interval=0.01)
    repo.load_initial()

    def boom(_snapshot: Snapshot) -> Snapshot:
        raise RuntimeError("update_fn failed")

    with pytest.raises(RuntimeError):
        repo.mutate(boom)
    assert not repo.lock_file.exists()


def test_atomic_write_keeps_previous_on_replace_error(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = JsonFileRepository(data_dir, lock_poll_interval=0.01)
    repo.load_initial()
    before = repo.data_file.read_text(encoding="utf-8")

    def fail_replace(src: str, dst: str) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr("repository.json_store.os.replace", fail_replace)
    with pytest.raises(StorageError):
        repo.mutate(lambda s: s)
    assert repo.data_file.read_text(encoding="utf-8") == before
    assert not repo.lock_file.exists()


def test_concurrent_mutates_append_both_events(data_dir: Path) -> None:
    repo = JsonFileRepository(data_dir, lock_poll_interval=0.005)
    repo.load_initial()
    errors: list[Exception] = []

    def worker(label: int) -> None:
        try:

            def append_event(snap: Snapshot, n: int = label) -> Snapshot:
                snap.events.append(
                    Event(TaskID=1, StateFrom=0, StateTo=1, T=f"2026-11-11T12:00:{n:02d}Z")
                )
                return snap

            repo.mutate(append_event)
        except Exception as exc:  # pragma: no cover - collected in errors
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not errors
    assert len(repo.read_current().events) == 2


def test_serialize_parse_roundtrip() -> None:
    snap = empty_snapshot(version="2026-11-11T13:00:00Z")
    snap.tasks.append(
        Task(
            ID=1,
            Title="t",
            Description="",
            CreatedAt="2026-11-11T13:00:00Z",
            State=1,
            CurrentStateAt="2026-11-11T13:00:00Z",
        )
    )
    parsed = parse_snapshot(serialize_snapshot(snap))
    assert parsed.to_dict() == snap.to_dict()


def test_ensure_data_dir_created(tmp_path: Path) -> None:
    nested = tmp_path / "nested" / "data"
    repo = JsonFileRepository(nested)
    repo.load_initial()
    assert nested.is_dir()


def _postgres_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        url = "postgresql://flowtasks:flowtasks@127.0.0.1:5432/flowtasks"
    return url.replace("@db:", "@127.0.0.1:")


@pytest.fixture
def pg_repo():
    import importlib.util
    from uuid import uuid4

    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    from repository.postgres_store import driver_url

    schema_path = (
        Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0001_base_schema.py"
    )
    spec = importlib.util.spec_from_file_location("base_schema", schema_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("не найдена базовая миграция")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    upgrade_sql = module._UPGRADE

    schema = "t_" + uuid4().hex
    admin = create_engine(
        driver_url(_postgres_url()),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": "5"},
    )
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    except OperationalError as exc:
        admin.dispose()
        pytest.skip(f"PostgreSQL недоступен: {exc}")
    repo = PostgresTaskRepository(_postgres_url(), schema=schema)
    try:
        with repo.engine.begin() as connection:
            for statement in upgrade_sql:
                connection.execute(text(statement))
        yield repo
    finally:
        repo.close()
        with admin.connect() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()


def _seed_task(pg_repo: PostgresTaskRepository, title: str) -> Task:
    return pg_repo.insert_created_task(title, "", "2026-11-18T12:00:00.000Z")


def test_postgres_repository_satisfies_relational_protocol(pg_repo: PostgresTaskRepository) -> None:
    assert isinstance(pg_repo, RelationalTaskRepository)


def test_postgres_task_roundtrip_and_next_id(pg_repo: PostgresTaskRepository) -> None:
    assert pg_repo.next_id() == 1
    task = _seed_task(pg_repo, "Одна")
    assert pg_repo.next_id() == 2
    assert task.Title == "Одна"
    assert pg_repo.read_task_tags(1) == []


def test_task_accepts_zero_one_or_many_tags(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "С тегами")
    assert pg_repo.read_task_tags(1) == []
    only = pg_repo.create_tag("solo")
    pg_repo.set_task_tags(1, [only])
    assert pg_repo.read_task_tags(1) == [only]
    extra = pg_repo.create_tag("extra")
    pg_repo.set_task_tags(1, [extra, only])
    assert pg_repo.read_task_tags(1) == [extra, only]
    assert len(pg_repo.read_events()) == 1


def test_same_tag_cannot_be_attached_twice(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Пара")
    tag_id = pg_repo.create_tag("once")
    pg_repo.set_task_tags(1, [tag_id])
    with pytest.raises(StorageError):
        pg_repo.set_task_tags(1, [tag_id, tag_id])
    assert pg_repo.read_task_tags(1) == [tag_id]


def test_tag_name_is_unique_and_not_blank(pg_repo: PostgresTaskRepository) -> None:
    pg_repo.create_tag("  имя  ")
    with pytest.raises(StorageError):
        pg_repo.create_tag("имя")
    with pytest.raises(StorageError):
        pg_repo.create_tag("   ")
    assert pg_repo.list_tags() == [(1, "имя")]


def test_one_tag_can_mark_several_tasks(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "A")
    _seed_task(pg_repo, "B")
    tag_id = pg_repo.create_tag("общий")
    pg_repo.set_task_tags(1, [tag_id])
    pg_repo.set_task_tags(2, [tag_id])
    assert pg_repo.read_task_tags(1) == [tag_id]
    assert pg_repo.read_task_tags(2) == [tag_id]


def test_replacing_tags_drops_the_previous_set(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Смена")
    first = pg_repo.create_tag("первый")
    second = pg_repo.create_tag("второй")
    pg_repo.set_task_tags(1, [first])
    pg_repo.set_task_tags(1, [second])
    assert pg_repo.read_task_tags(1) == [second]


def test_unknown_tag_does_not_change_existing_links(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Чужой")
    tag_id = pg_repo.create_tag("свой")
    pg_repo.set_task_tags(1, [tag_id])
    with pytest.raises(StorageError):
        pg_repo.set_task_tags(1, [tag_id, 999])
    assert pg_repo.read_task_tags(1) == [tag_id]


def test_delete_task_keeps_tag_and_journal(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Удалить")
    tag_id = pg_repo.create_tag("живёт")
    pg_repo.set_task_tags(1, [tag_id])
    pg_repo.remove_task(1, 1, "2026-11-18T13:00:00.000Z")
    assert pg_repo.filter_tasks(None, None) == []
    assert [event.StateTo for event in pg_repo.read_events()] == [1, 0]
    assert pg_repo.list_tags() == [(tag_id, "живёт")]
    assert pg_repo.read_task_tags(1) == []
    pg_repo.delete_tag(tag_id)
    assert pg_repo.list_tags() == []


def test_used_tag_cannot_be_deleted(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Держит")
    tag_id = pg_repo.create_tag("занят")
    pg_repo.set_task_tags(1, [tag_id])
    with pytest.raises(StorageError):
        pg_repo.delete_tag(tag_id)
    assert pg_repo.list_tags() == [(tag_id, "занят")]


def test_duplicate_task_tag_pair_rejected_by_database(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Пара")
    tag_id = pg_repo.create_tag("повтор")
    pg_repo.set_task_tags(1, [tag_id])
    with pytest.raises(IntegrityError):
        with pg_repo.engine.begin() as connection:
            connection.execute(
                text("INSERT INTO task_tag (task_id, tag_id) VALUES (1, :tag_id)"),
                {"tag_id": tag_id},
            )
    assert pg_repo.read_task_tags(1) == [tag_id]


def test_task_rejects_status_outside_state_table(pg_repo: PostgresTaskRepository) -> None:
    _seed_task(pg_repo, "Статус")
    with pytest.raises(IntegrityError):
        with pg_repo.engine.begin() as connection:
            connection.execute(text("UPDATE task SET state = 0 WHERE id = 1"))
    assert pg_repo.get_task(1) is not None
    assert pg_repo.get_task(1).State == 1
