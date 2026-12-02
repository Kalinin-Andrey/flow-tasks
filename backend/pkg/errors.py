"""Константы стандартных ошибок FlowTasks.

Тело ошибки API — один JSON-объект:

    {"error": "<code>", "message": "<человекочитаемо>"}

`error` — машинный код из этого модуля. `message` — текст для человека;
слой api может уточнить его, не меняя код (например, почему не прошёл Title).

Домен не зависит от FastAPI. Если слою domain нужно назвать отказ, он
использует строковые коды ERROR_*. Соответствие коду HTTP применяет только api.
"""

ERROR_NOT_FOUND = "not_found"
ERROR_INVALID_TRANSITION = "invalid_transition"
ERROR_INVALID_TITLE = "invalid_title"
ERROR_INVALID_STATE = "invalid_state"
ERROR_INVALID_TASK_ID = "invalid_task_id"
ERROR_INVALID_QUERY = "invalid_query"
ERROR_INVALID_BODY = "invalid_body"
ERROR_INVALID_INPUT = "invalid_input"
ERROR_STORAGE = "storage_error"

HTTP_NOT_FOUND = 404
HTTP_INVALID_TRANSITION = 409
HTTP_BAD_REQUEST = 400
HTTP_STORAGE = 500

MESSAGE_NOT_FOUND = "Задача не найдена"
MESSAGE_INVALID_TRANSITION = "Недопустимый переход состояния"
MESSAGE_INVALID_INPUT = "Ошибка валидации входных данных"
MESSAGE_STORAGE = "Ошибка хранилища"

# Код ошибки -> (HTTP-статус, сообщение по умолчанию).
ERROR_CATALOG: dict[str, tuple[int, str]] = {
    ERROR_NOT_FOUND: (HTTP_NOT_FOUND, MESSAGE_NOT_FOUND),
    ERROR_INVALID_TRANSITION: (
        HTTP_INVALID_TRANSITION,
        MESSAGE_INVALID_TRANSITION,
    ),
    ERROR_INVALID_TITLE: (HTTP_BAD_REQUEST, "Title обязателен"),
    ERROR_INVALID_STATE: (HTTP_BAD_REQUEST, "Недопустимое значение state"),
    ERROR_INVALID_TASK_ID: (
        HTTP_BAD_REQUEST,
        "ID задачи должен быть целым числом >= 1",
    ),
    ERROR_INVALID_QUERY: (HTTP_BAD_REQUEST, MESSAGE_INVALID_INPUT),
    ERROR_INVALID_BODY: (HTTP_BAD_REQUEST, MESSAGE_INVALID_INPUT),
    ERROR_INVALID_INPUT: (HTTP_BAD_REQUEST, MESSAGE_INVALID_INPUT),
    ERROR_STORAGE: (HTTP_STORAGE, MESSAGE_STORAGE),
}
