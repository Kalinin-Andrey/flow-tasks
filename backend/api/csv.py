"""CSV живых задач: RFC 4180 и защита от формул."""

from __future__ import annotations

import csv
import io

from domain.task import Task

CSV_COLUMNS = (
    "ID",
    "Title",
    "Description",
    "CreatedAt",
    "State",
    "CurrentStateAt",
)
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_formula(value: str) -> str:
    """Если текст похож на формулу таблицы, экранируем начало апострофом."""
    if value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def render_tasks_csv(tasks: list[Task]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for task in tasks:
        writer.writerow(
            [
                task.ID,
                neutralize_formula(task.Title),
                neutralize_formula(task.Description),
                task.CreatedAt,
                task.State,
                task.CurrentStateAt,
            ]
        )
    return buffer.getvalue()
