"""Проверка и прогон миграций Alembic при старте приложения."""

from __future__ import annotations

import os
from pathlib import Path


def _database_url() -> str | None:
    raw = os.environ.get("DATABASE_URL")
    if raw is None or raw.strip() == "":
        return None
    return raw.strip()


def _driver_url(url: str) -> str:
    if url.startswith("postgresql+psycopg://"):
        return url
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def _project_root() -> Path:
    cwd = Path.cwd()
    if (cwd / "alembic.ini").is_file() and (cwd / "migrations").is_dir():
        return cwd
    checkout = Path(__file__).resolve().parents[1]
    if (checkout / "alembic.ini").is_file() and (checkout / "migrations").is_dir():
        return checkout
    raise RuntimeError("Не найдены alembic.ini и migrations")


def upgrade_database() -> None:
    """Доводит схему до head. Без DATABASE_URL шаг пропускается."""
    raw = _database_url()
    if raw is None:
        return
    from alembic import command
    from alembic.config import Config

    root = _project_root()
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    config.set_main_option("sqlalchemy.url", _driver_url(raw).replace("%", "%%"))
    command.upgrade(config, "head")
