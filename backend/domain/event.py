"""Событие журнала. 0 не является состоянием задачи."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Event:
    TaskID: int
    StateFrom: int
    StateTo: int
    T: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "TaskID": self.TaskID,
            "StateFrom": self.StateFrom,
            "StateTo": self.StateTo,
            "T": self.T,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Event:
        return cls(
            TaskID=int(data["TaskID"]),
            StateFrom=int(data["StateFrom"]),
            StateTo=int(data["StateTo"]),
            T=str(data["T"]),
        )
