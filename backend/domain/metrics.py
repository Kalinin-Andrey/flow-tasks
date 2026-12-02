"""Метрики потока. Считаются только по журналу Event."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from domain.event import Event
from domain.states import STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS, STATE_NONE

THROUGHPUT_WINDOW = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class Metrics:
    CycleTime: float
    LeadTime: float
    Throughput: int


def parse_utc(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(text)


def _average(samples: list[float]) -> float:
    if not samples:
        return 0.0
    return sum(samples) / len(samples)


def _scan_journal(events: list[Event], now: str | None) -> tuple[float, float, int]:
    """Один проход: первое создание, первый InProgress, первый Done и Throughput."""
    created: dict[int, datetime] = {}
    started: dict[int, datetime] = {}
    finished: dict[int, datetime] = {}
    moment = parse_utc(now) if now is not None else None
    window_start = moment - THROUGHPUT_WINDOW if moment is not None else None
    done_in_window = 0

    for event in events:
        task_id = event.TaskID
        state_to = event.StateTo
        if (
            event.StateFrom == STATE_NONE
            and state_to == STATE_BACKLOG
            and task_id not in created
        ):
            created[task_id] = parse_utc(event.T)
            continue
        if state_to == STATE_IN_PROGRESS and task_id not in started:
            started[task_id] = parse_utc(event.T)
            continue
        if state_to != STATE_DONE:
            continue
        if task_id in finished and moment is None:
            continue
        stamp = parse_utc(event.T)
        if task_id not in finished:
            finished[task_id] = stamp
        if moment is not None and window_start is not None and window_start <= stamp <= moment:
            done_in_window += 1

    cycle = _average(
        [
            (finished[task_id] - started[task_id]).total_seconds()
            for task_id in finished
            if task_id in started
        ]
    )
    lead = _average(
        [
            (finished[task_id] - created[task_id]).total_seconds()
            for task_id in finished
            if task_id in created
        ]
    )
    return cycle, lead, done_in_window


def cycle_time_seconds(events: list[Event]) -> float:
    cycle, _, _ = _scan_journal(events, None)
    return cycle


def lead_time_seconds(events: list[Event]) -> float:
    _, lead, _ = _scan_journal(events, None)
    return lead


def throughput(events: list[Event], now: str) -> int:
    _, _, done_in_window = _scan_journal(events, now)
    return done_in_window


def compute_metrics(events: list[Event], now: str) -> Metrics:
    cycle, lead, done_in_window = _scan_journal(events, now)
    return Metrics(CycleTime=cycle, LeadTime=lead, Throughput=done_in_window)
