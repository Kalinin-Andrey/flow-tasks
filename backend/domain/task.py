"""Задача FlowTasks. Не знает о файле и о снимке хранилища."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Task:
    ID: int
    Title: str
    Description: str
    CreatedAt: str
    State: int
    CurrentStateAt: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ID": self.ID,
            "Title": self.Title,
            "Description": self.Description,
            "CreatedAt": self.CreatedAt,
            "State": self.State,
            "CurrentStateAt": self.CurrentStateAt,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            ID=int(data["ID"]),
            Title=str(data["Title"]),
            Description=str(data["Description"]),
            CreatedAt=str(data["CreatedAt"]),
            State=int(data["State"]),
            CurrentStateAt=str(data["CurrentStateAt"]),
        )
