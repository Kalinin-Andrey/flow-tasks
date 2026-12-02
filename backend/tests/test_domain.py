"""Юнит-тесты доменного слоя. План: doc/testing/domain.md."""

from __future__ import annotations

import inspect
import time
from dataclasses import dataclass, field
from typing import get_type_hints

import pytest

import domain
from domain import event, task
from domain.errors import InvalidTransitionError, NotFoundError, ValidationError
from domain.event import Event
from domain.metrics import (
    Metrics,
    compute_metrics,
    cycle_time_seconds,
    lead_time_seconds,
    throughput,
)
from domain.repository import CommitFn, TaskRepository
from domain.service import TaskService
from domain.states import STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS, STATE_NONE
from domain.task import Task

FIXED_NOW = "2026-11-12T12:00:00Z"
NOW_MINUS_7D = "2026-11-05T12:00:00Z"
NOW_MINUS_7D_PLUS_1S = "2026-11-05T12:00:01Z"
NOW_MINUS_7D_MINUS_1S = "2026-11-05T11:59:59Z"


@dataclass
class FakeRepository:
    tasks: list[Task] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    next_task_id: int = 1
    bootstrap_calls: int = 0
    update_calls: int = 0

    def bootstrap(self) -> None:
        self.bootstrap_calls += 1

    def read_tasks(self) -> list[Task]:
        return list(self.tasks)

    def read_events(self) -> list[Event]:
        return list(self.events)

    def next_id(self) -> int:
        return self.next_task_id

    def update(self, fn: CommitFn) -> None:
        self.update_calls += 1
        tasks, events, new_next_id = fn(
            list(self.tasks), list(self.events), self.next_task_id
        )
        self.tasks = list(tasks)
        self.events = list(events)
        self.next_task_id = int(new_next_id)


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def svc(repo: FakeRepository) -> TaskService:
    return TaskService(repo, clock=lambda: FIXED_NOW)


def test_service_bootstrap_called_on_init(repo: FakeRepository) -> None:
    TaskService(repo, clock=lambda: FIXED_NOW)
    assert repo.bootstrap_calls == 1


def test_create_task_assigns_monotonic_id_and_backlog(
    svc: TaskService, repo: FakeRepository
) -> None:
    created = svc.create_task("One")
    assert created.ID == 1
    assert created.State == STATE_BACKLOG
    assert repo.next_task_id == 2


def test_create_task_appends_creation_event(svc: TaskService, repo: FakeRepository) -> None:
    svc.create_task("One")
    assert len(repo.events) == 1
    assert repo.events[0].StateFrom == STATE_NONE
    assert repo.events[0].StateTo == STATE_BACKLOG
    assert repo.events[0].TaskID == 1


def test_create_task_description_defaults_to_empty(svc: TaskService) -> None:
    created = svc.create_task("Title")
    assert created.Description == ""


def test_get_task_returns_existing(svc: TaskService) -> None:
    svc.create_task("A")
    found = svc.get_task(1)
    assert found.Title == "A"


def test_list_tasks_sorted_by_id(svc: TaskService) -> None:
    svc.create_task("B")
    svc.create_task("A")
    ids = [t.ID for t in svc.list_tasks()]
    assert ids == sorted(ids)


def test_list_tasks_filters_by_state(svc: TaskService) -> None:
    t1 = svc.create_task("A")
    svc.transition_task(t1.ID)
    svc.create_task("B")
    backlog = svc.list_tasks(state=STATE_BACKLOG)
    assert len(backlog) == 1
    assert backlog[0].State == STATE_BACKLOG


def test_update_title_keeps_state_and_timestamps(svc: TaskService) -> None:
    created = svc.create_task(" Old ", "d")
    updated = svc.update_task(created.ID, title=" New ")
    assert updated.Title == "New"
    assert updated.State == STATE_BACKLOG
    assert updated.CreatedAt == FIXED_NOW
    assert updated.CurrentStateAt == FIXED_NOW


def test_update_description_only(svc: TaskService) -> None:
    created = svc.create_task("T", "old")
    updated = svc.update_task(created.ID, description=" new ")
    assert updated.Title == "T"
    assert updated.Description == "new"


def test_transition_backlog_to_in_progress(svc: TaskService) -> None:
    t = svc.create_task("T")
    moved = svc.transition_task(t.ID)
    assert moved.State == STATE_IN_PROGRESS


def test_transition_in_progress_to_done(svc: TaskService) -> None:
    t = svc.create_task("T")
    svc.transition_task(t.ID)
    done = svc.transition_task(t.ID)
    assert done.State == STATE_DONE


def test_delete_removes_task_and_appends_zero_event(svc: TaskService, repo: FakeRepository) -> None:
    t = svc.create_task("T")
    svc.delete_task(t.ID)
    assert not repo.tasks
    assert repo.events[-1].StateTo == STATE_NONE


def test_metrics_zero_on_empty_journal(svc: TaskService) -> None:
    m = svc.metrics()
    assert m == Metrics(CycleTime=0.0, LeadTime=0.0, Throughput=0)


def test_metrics_cycle_and_lead_for_completed_task(svc: TaskService, repo: FakeRepository) -> None:
    repo.events = [
        Event(TaskID=1, StateFrom=STATE_NONE, StateTo=STATE_BACKLOG, T="2026-11-10T10:00:00Z"),
        Event(
            TaskID=1,
            StateFrom=STATE_BACKLOG,
            StateTo=STATE_IN_PROGRESS,
            T="2026-11-10T12:00:00Z",
        ),
        Event(TaskID=1, StateFrom=STATE_IN_PROGRESS, StateTo=STATE_DONE, T="2026-11-10T14:00:00Z"),
    ]
    m = svc.metrics()
    assert m.CycleTime == 7200.0
    assert m.LeadTime == 14400.0


def test_metrics_throughput_counts_done_inside_seven_days(
    svc: TaskService, repo: FakeRepository
) -> None:
    repo.events = [
        Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T=NOW_MINUS_7D_PLUS_1S),
        Event(TaskID=2, StateFrom=2, StateTo=STATE_DONE, T=NOW_MINUS_7D_MINUS_1S),
    ]
    assert svc.metrics().Throughput == 1


def test_repository_protocol_has_no_snapshot_in_signature() -> None:
    hints = get_type_hints(TaskRepository.update)
    assert "snapshot" not in str(hints).lower()
    for method in ("bootstrap", "read_tasks", "read_events", "next_id", "update"):
        assert method in TaskRepository.__dict__


def test_create_blank_title_raises_validation(svc: TaskService) -> None:
    with pytest.raises(ValidationError):
        svc.create_task("")


def test_create_whitespace_title_raises_validation(svc: TaskService) -> None:
    with pytest.raises(ValidationError):
        svc.create_task("   ")


def test_update_without_fields_raises_validation(svc: TaskService) -> None:
    t = svc.create_task("T")
    with pytest.raises(ValidationError):
        svc.update_task(t.ID)


def test_update_blank_title_raises_validation(svc: TaskService) -> None:
    t = svc.create_task("T")
    with pytest.raises(ValidationError):
        svc.update_task(t.ID, title="  ")


def test_get_missing_task_raises_not_found(svc: TaskService) -> None:
    with pytest.raises(NotFoundError):
        svc.get_task(99)


def test_get_deleted_task_raises_not_found(svc: TaskService) -> None:
    t = svc.create_task("T")
    svc.delete_task(t.ID)
    with pytest.raises(NotFoundError):
        svc.get_task(t.ID)


def test_delete_missing_raises_not_found(svc: TaskService) -> None:
    with pytest.raises(NotFoundError):
        svc.delete_task(1)


def test_delete_twice_raises_not_found(svc: TaskService) -> None:
    t = svc.create_task("T")
    svc.delete_task(t.ID)
    with pytest.raises(NotFoundError):
        svc.delete_task(t.ID)


def test_transition_from_done_raises_invalid_transition(svc: TaskService) -> None:
    t = svc.create_task("T")
    svc.transition_task(t.ID)
    svc.transition_task(t.ID)
    with pytest.raises(InvalidTransitionError):
        svc.transition_task(t.ID)


def test_list_tasks_rejects_state_outside_1_2_3(svc: TaskService) -> None:
    with pytest.raises(ValidationError):
        svc.list_tasks(state=9)


def test_error_codes_are_not_found_invalid_transition_invalid_input() -> None:
    assert NotFoundError().code == "not_found"
    assert InvalidTransitionError().code == "invalid_transition"
    assert ValidationError().code == "invalid_input"


def test_update_does_not_append_event(svc: TaskService, repo: FakeRepository) -> None:
    t = svc.create_task("T")
    n = len(repo.events)
    svc.update_task(t.ID, title="New")
    assert len(repo.events) == n


def test_events_only_grow(svc: TaskService, repo: FakeRepository) -> None:
    t = svc.create_task("T")
    before = list(repo.events)
    svc.transition_task(t.ID)
    assert repo.events[: len(before)] == before


def test_create_state_is_always_backlog(svc: TaskService) -> None:
    assert svc.create_task("X").State == STATE_BACKLOG


def test_delete_keeps_prior_events(svc: TaskService, repo: FakeRepository) -> None:
    t = svc.create_task("T")
    prefix = list(repo.events)
    svc.delete_task(t.ID)
    assert repo.events[: len(prefix)] == prefix


def test_metrics_use_events_not_task_fields(svc: TaskService, repo: FakeRepository) -> None:
    repo.tasks = [
        Task(
            ID=1,
            Title="stale",
            Description="",
            CreatedAt="2000-01-01T00:00:00Z",
            State=STATE_DONE,
            CurrentStateAt="2000-01-01T00:00:00Z",
        )
    ]
    repo.events = []
    assert svc.metrics().CycleTime == 0.0


def test_next_id_increases_only_on_create(svc: TaskService, repo: FakeRepository) -> None:
    svc.create_task("A")
    after_create = repo.next_task_id
    t = svc.create_task("B")
    svc.update_task(t.ID, description="d")
    svc.transition_task(t.ID)
    assert repo.next_task_id == after_create + 1


def test_transition_does_not_change_title(svc: TaskService) -> None:
    created = svc.create_task("Title")
    moved = svc.transition_task(created.ID)
    assert moved.Title == "Title"


def test_two_creates_get_ids_1_and_2(svc: TaskService) -> None:
    assert svc.create_task("A").ID == 1
    assert svc.create_task("B").ID == 2


def test_description_strip(svc: TaskService) -> None:
    assert svc.create_task("T", "  hi  ").Description == "hi"


def test_throughput_includes_boundary_seven_days_ago() -> None:
    events = [Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T=NOW_MINUS_7D)]
    assert throughput(events, FIXED_NOW) == 1


def test_throughput_excludes_older_event() -> None:
    events = [Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T=NOW_MINUS_7D_MINUS_1S)]
    assert throughput(events, FIXED_NOW) == 0


def test_cycle_time_ignores_task_without_done() -> None:
    events = [
        Event(TaskID=1, StateFrom=0, StateTo=STATE_BACKLOG, T="2026-11-10T10:00:00Z"),
        Event(TaskID=1, StateFrom=1, StateTo=STATE_IN_PROGRESS, T="2026-11-10T12:00:00Z"),
    ]
    assert cycle_time_seconds(events) == 0.0


def test_lead_time_ignores_done_without_creation_event() -> None:
    events = [Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T="2026-11-10T14:00:00Z")]
    assert lead_time_seconds(events) == 0.0


def test_average_cycle_time_of_two_tasks() -> None:
    events = [
        Event(TaskID=1, StateFrom=1, StateTo=STATE_IN_PROGRESS, T="2026-11-10T10:00:00Z"),
        Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T="2026-11-10T12:00:00Z"),
        Event(TaskID=2, StateFrom=1, StateTo=STATE_IN_PROGRESS, T="2026-11-10T14:00:00Z"),
        Event(TaskID=2, StateFrom=2, StateTo=STATE_DONE, T="2026-11-10T18:00:00Z"),
    ]
    assert cycle_time_seconds(events) == (7200.0 + 14400.0) / 2


def test_list_tasks_empty(svc: TaskService) -> None:
    assert svc.list_tasks() == []


def test_delete_from_each_state_records_state_from(svc: TaskService, repo: FakeRepository) -> None:
    t = svc.create_task("T")
    svc.transition_task(t.ID)
    svc.delete_task(t.ID)
    assert repo.events[-1].StateFrom == STATE_IN_PROGRESS


def test_update_can_set_description_to_empty_string(svc: TaskService) -> None:
    t = svc.create_task("T", "was")
    updated = svc.update_task(t.ID, description="")
    assert updated.Description == ""


def test_update_fn_failure_does_not_commit(repo: FakeRepository) -> None:
    TaskService(repo, clock=lambda: FIXED_NOW)
    before = list(repo.tasks)

    def boom(*_args: object) -> tuple[list[Task], list[Event], int]:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        repo.update(boom)
    assert repo.tasks == before


def test_fake_repository_isolates_two_services() -> None:
    r1, r2 = FakeRepository(), FakeRepository()
    s1 = TaskService(r1, clock=lambda: FIXED_NOW)
    s2 = TaskService(r2, clock=lambda: FIXED_NOW)
    s1.create_task("A")
    s2.create_task("B")
    assert r1.tasks[0].Title == "A"
    assert r2.tasks[0].Title == "B"


def test_malformed_event_timestamp_in_metrics() -> None:
    events = [Event(TaskID=1, StateFrom=2, StateTo=STATE_DONE, T="not-a-date")]
    with pytest.raises(ValueError):
        compute_metrics(events, FIXED_NOW)


def test_clock_injection_controls_created_at() -> None:
    repo = FakeRepository()
    svc = TaskService(repo, clock=lambda: "2010-01-01T00:00:00Z")
    created = svc.create_task("T")
    assert created.CreatedAt == "2010-01-01T00:00:00Z"


def test_domain_package_does_not_import_repository_snapshot() -> None:
    assert "Snapshot" not in domain.__all__


def test_task_and_event_live_in_separate_modules() -> None:
    assert task.Task is Task
    assert event.Event is Event
    assert inspect.getmodule(Task) is task
    assert inspect.getmodule(Event) is event


def test_large_event_journal_metrics(svc: TaskService, repo: FakeRepository) -> None:
    repo.events = [
        Event(
            TaskID=i,
            StateFrom=2,
            StateTo=STATE_DONE,
            T="2026-11-11T12:00:00Z",
        )
        for i in range(1, 2001)
    ]
    m = svc.metrics()
    assert m.Throughput == 2000


def test_concurrent_update_retries_are_repository_concern_not_service() -> None:
    """Домен вызывает update один раз за операцию — retry lock не его забота."""
    repo = FakeRepository()
    svc = TaskService(repo, clock=lambda: FIXED_NOW)
    svc.create_task("T")
    assert repo.update_calls == 1


def test_metrics_smoke_pins_values_and_times_compute_metrics() -> None:
    """Фиксирует CycleTime, LeadTime и Throughput и печатает время расчёта.

    Один и тот же прогон до и после оптимизации domain.metrics.
    Время: pytest -s tests/test_domain.py::test_metrics_smoke_pins_values_and_times_compute_metrics
    """
    task_count = 8000
    repeats = 5
    created_at = "2026-11-11T10:00:00Z"
    started_at = "2026-11-11T11:00:00Z"
    done_at = "2026-11-11T13:00:00Z"
    events: list[Event] = []
    for task_id in range(1, task_count + 1):
        events.append(
            Event(TaskID=task_id, StateFrom=STATE_NONE, StateTo=STATE_BACKLOG, T=created_at)
        )
        events.append(
            Event(
                TaskID=task_id,
                StateFrom=STATE_BACKLOG,
                StateTo=STATE_IN_PROGRESS,
                T=started_at,
            )
        )
        events.append(
            Event(
                TaskID=task_id,
                StateFrom=STATE_IN_PROGRESS,
                StateTo=STATE_DONE,
                T=done_at,
            )
        )
    compute_metrics(events, FIXED_NOW)
    started = time.perf_counter()
    measured = Metrics(CycleTime=0.0, LeadTime=0.0, Throughput=0)
    for _ in range(repeats):
        measured = compute_metrics(events, FIXED_NOW)
    elapsed = time.perf_counter() - started
    assert measured == Metrics(CycleTime=7200.0, LeadTime=10800.0, Throughput=task_count)
    print(
        f"smoke compute_metrics: tasks={task_count} events={len(events)} "
        f"repeats={repeats} elapsed_s={elapsed:.6f}"
    )
