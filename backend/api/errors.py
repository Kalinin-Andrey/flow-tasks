"""Перевод отказов домена и FastAPI в тело ошибки FlowTasks."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from domain.errors import DomainError
from pkg.errors import (
    ERROR_CATALOG,
    ERROR_INVALID_BODY,
    ERROR_INVALID_INPUT,
    ERROR_INVALID_QUERY,
    ERROR_INVALID_STATE,
    ERROR_INVALID_TASK_ID,
    ERROR_INVALID_TITLE,
    ERROR_STORAGE,
    HTTP_BAD_REQUEST,
    MESSAGE_INVALID_INPUT,
    MESSAGE_STORAGE,
)
from repository.exceptions import StorageError


def error_body(code: str, message: str) -> dict[str, str]:
    return {"error": code, "message": message}


def validation_message(exc: RequestValidationError) -> str:
    """Короткий текст для 400. Код выбирает validation_error_code."""
    errors = exc.errors()
    if not errors:
        return MESSAGE_INVALID_INPUT
    first = errors[0]
    loc = [part for part in first.get("loc", ()) if part not in {"body", "query", "path"}]
    field = str(loc[-1]) if loc else ""
    kind = str(first.get("type", ""))
    if field == "Title" and kind in {"missing", "string_too_short", "value_error"}:
        return "Title обязателен"
    if field == "state":
        return "Недопустимое значение state"
    if kind == "json_invalid":
        return "Некорректный JSON"
    if kind == "extra_forbidden":
        return "Неизвестное поле"
    text = str(first.get("msg", "")).strip()
    if text.lower().startswith("value error, "):
        text = text.split(", ", 1)[1]
    return text or MESSAGE_INVALID_INPUT


def validation_error_code(exc: RequestValidationError) -> str:
    """Машинный код invalid_* по первой ошибке FastAPI/Pydantic."""
    errors = exc.errors()
    if not errors:
        return ERROR_INVALID_INPUT
    first = errors[0]
    loc = tuple(first.get("loc", ()))
    nodes = [part for part in loc if part not in {"body", "query", "path"}]
    field = str(nodes[-1]) if nodes else ""
    kind = str(first.get("type", ""))
    if "task_id" in loc or field == "task_id":
        return ERROR_INVALID_TASK_ID
    if field == "Title":
        return ERROR_INVALID_TITLE
    if field == "state":
        return ERROR_INVALID_STATE
    if field in {"limit", "offset", "tag"}:
        return ERROR_INVALID_QUERY
    if kind in {"json_invalid", "extra_forbidden"}:
        return ERROR_INVALID_BODY
    if kind in {"missing", "model_attributes_type", "value_error"} and loc == ("body",):
        return ERROR_INVALID_BODY
    return ERROR_INVALID_INPUT


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        status, default_message = ERROR_CATALOG.get(exc.code, (500, "Внутренняя ошибка"))
        message = str(exc) or default_message
        return JSONResponse(status_code=status, content=error_body(exc.code, message))

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=HTTP_BAD_REQUEST,
            content=error_body(validation_error_code(exc), validation_message(exc)),
        )

    @app.exception_handler(StorageError)
    async def storage_error_handler(_request: Request, exc: StorageError) -> JSONResponse:
        message = str(exc) or MESSAGE_STORAGE
        return JSONResponse(status_code=500, content=error_body(ERROR_STORAGE, message))
