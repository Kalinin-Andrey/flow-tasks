"""Маршруты HTTP API, CSV и дашборда."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ConfigDict, model_validator

from api.csv import render_tasks_csv
from api.dashboard import render_dashboard
from domain.errors import ValidationError
from domain.service import TaskService

router = APIRouter()


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    Title: str
    Description: str = ""


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    Title: str | None = None
    Description: str | None = None

    @model_validator(mode="before")
    @classmethod
    def require_one_field(cls, data: Any) -> Any:
        if not isinstance(data, dict) or not ({"Title", "Description"} & set(data)):
            raise ValueError("Нужно передать Title или Description")
        return data


def _service(request: Request) -> TaskService:
    return request.app.state.service


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/", response_class=HTMLResponse)
def get_dashboard(request: Request) -> HTMLResponse:
    service = _service(request)
    tasks = service.list_tasks()
    metrics = service.metrics()
    return HTMLResponse(render_dashboard(tasks, metrics))


@router.get("/tasks")
def list_tasks(
    request: Request,
    state: int | None = None,
    tag: int | None = Query(default=None, ge=1),
    limit: int | None = Query(default=None, ge=1),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    tasks = _service(request).list_tasks(state, tag)
    if offset:
        tasks = tasks[offset:]
    if limit is not None:
        tasks = tasks[:limit]
    return [task.to_dict() for task in tasks]


@router.post("/tasks", status_code=201)
def create_task(body: TaskCreate, request: Request) -> dict[str, Any]:
    task = _service(request).create_task(body.Title, body.Description)
    return task.to_dict()


@router.get("/tasks.csv")
def export_tasks_csv(request: Request) -> Response:
    tasks = _service(request).list_tasks()
    payload = render_tasks_csv(tasks).encode("utf-8")
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tasks.csv"'},
    )


@router.get("/tasks/done")
def latest_done(
    request: Request,
    limit: int = Query(ge=1),
) -> list[dict[str, Any]]:
    """N последних задач в Done: сначала более поздний CurrentStateAt, затем больший ID."""
    return [task.to_dict() for task in _service(request).latest_done(limit)]


@router.get("/tasks/{task_id}")
def get_task(task_id: int, request: Request) -> dict[str, Any]:
    _require_task_id(task_id)
    return _service(request).get_task(task_id).to_dict()


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate, request: Request) -> dict[str, Any]:
    _require_task_id(task_id)
    fields = body.model_fields_set
    task = _service(request).update_task(
        task_id,
        title=body.Title if "Title" in fields else None,
        description=body.Description if "Description" in fields else None,
    )
    return task.to_dict()


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, request: Request) -> Response:
    _require_task_id(task_id)
    _service(request).delete_task(task_id)
    return Response(status_code=204)


@router.post("/tasks/{task_id}/transition")
def transition_task(task_id: int, request: Request) -> dict[str, Any]:
    _require_task_id(task_id)
    return _service(request).transition_task(task_id).to_dict()



@router.post("/start/{task_id}")
def start_task(task_id: int, request: Request) -> dict[str, Any]:
    return transition_task(task_id, request)

@router.post("/complete/{task_id}")
def complete_task(task_id: int, request: Request) -> dict[str, Any]:
    return transition_task(task_id, request)

@router.get("/metrics")
@router.get("/stats")
def get_metrics(request: Request) -> dict[str, float | int]:
    metrics = _service(request).metrics()
    return {
        "CycleTime": metrics.CycleTime,
        "LeadTime": metrics.LeadTime,
        "Throughput": metrics.Throughput,
    }


def _require_task_id(task_id: int) -> None:
    if task_id < 1:
        raise ValidationError(
            "ID задачи должен быть целым числом >= 1", code="invalid_task_id"
        )
