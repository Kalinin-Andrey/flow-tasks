"""Исключения слоя repository. HTTP-коды — задача api."""


class StorageError(Exception):
    """Ошибка чтения, записи или bootstrap хранилища."""


class SnapshotParseError(StorageError):
    """data.json не разбирается или не проходит проверку схемы."""


class LockTimeoutError(StorageError):
    """Не удалось получить lock за отведённое число попыток."""
