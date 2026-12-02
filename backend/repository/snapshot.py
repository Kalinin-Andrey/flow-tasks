"""Снимок файла data.json. Виден только слою repository."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from domain.event import Event
from domain.service import utc_now_iso
from domain.task import Task


@dataclass(slots=True)
class Snapshot:
    version: str
    next_id: int
    tasks: list[Task] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "next_id": self.next_id,
            "tasks": [task.to_dict() for task in self.tasks],
            "events": [event.to_dict() for event in self.events],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Snapshot:
        return cls(
            version=str(data["version"]),
            next_id=int(data["next_id"]),
            tasks=[Task.from_dict(item) for item in data["tasks"]],
            events=[Event.from_dict(item) for item in data["events"]],
        )


def utc_now_version() -> str:
    return utc_now_iso()


def empty_snapshot(*, version: str | None = None) -> Snapshot:
    return Snapshot(version=version or utc_now_version(), next_id=1, tasks=[], events=[])
