"""Хранение FlowTasks: список Task, журнал Event и теги.

Файл ./data/data.json остаётся реализацией для тестов и локального запуска
без DATABASE_URL. Если адрес PostgreSQL задан, приложение пишет в базу:
задачи, журнал и привязки тегов.

Слой не решает, какой переход допустим, и не считает метрики.
Он сохраняет задачи, события и теги, которые ему передал домен.
"""

from repository.exceptions import LockTimeoutError, SnapshotParseError, StorageError
from repository.json_store import JsonFileRepository
from repository.postgres_store import PostgresTaskRepository

__all__ = [
    "JsonFileRepository",
    "LockTimeoutError",
    "PostgresTaskRepository",
    "SnapshotParseError",
    "StorageError",
]
