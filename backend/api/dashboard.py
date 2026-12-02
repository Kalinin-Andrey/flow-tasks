"""HTML-дашборд: только просмотр задач и метрик."""

from __future__ import annotations

from html import escape

from domain.metrics import Metrics
from domain.states import STATE_BACKLOG, STATE_DONE, STATE_IN_PROGRESS
from domain.task import Task

_COLUMNS = (
    ("Backlog", STATE_BACKLOG),
    ("InProgress", STATE_IN_PROGRESS),
    ("Done", STATE_DONE),
)


def render_dashboard(tasks: list[Task], metrics: Metrics) -> str:
    parts = [
        "<!DOCTYPE html>",
        '<html lang="ru"><head><meta charset="utf-8"><title>FlowTasks</title></head><body>',
        "<header>",
        f"<p>CycleTime {metrics.CycleTime}</p>",
        f"<p>LeadTime {metrics.LeadTime}</p>",
        f"<p>Throughput {metrics.Throughput}</p>",
        '<p><a href="/tasks.csv">tasks.csv</a></p>',
        "</header>",
    ]
    for title, state in _COLUMNS:
        parts.append(f"<section><h2>{title}</h2>")
        for task in tasks:
            if task.State != state:
                continue
            parts.append("<article>")
            parts.append(f"<h3>{escape(task.Title)}</h3>")
            if task.Description:
                parts.append(f"<p>{escape(task.Description)}</p>")
            parts.append("</article>")
        parts.append("</section>")
    parts.append("</body></html>")
    return "".join(parts)
