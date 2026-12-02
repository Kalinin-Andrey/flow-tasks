"""Сборка FastAPI-приложения FlowTasks."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.errors import register_exception_handlers
from api.migrate import upgrade_database
from api.routes import router
from domain.service import TaskService
from repository.json_store import JsonFileRepository
from repository.postgres_store import PostgresTaskRepository


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000")
    return [item.strip() for item in raw.split(",") if item.strip()]


def create_app(data_dir: Path | str | None = None) -> FastAPI:
    """TaskService поверх PostgreSQL, если задан DATABASE_URL, иначе файл."""
    upgrade_database()
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        repository = PostgresTaskRepository(database_url)
    else:
        root = Path("data") if data_dir is None else Path(data_dir)
        repository = JsonFileRepository(root)
    service = TaskService(repository)
    app = FastAPI(title="FlowTasks", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )
    app.state.service = service
    register_exception_handlers(app)
    app.include_router(router)
    return app
