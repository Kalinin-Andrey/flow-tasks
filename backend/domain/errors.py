"""Ошибки домена. HTTP-статус подставляет слой api."""


class DomainError(Exception):
    code = "domain_error"


class NotFoundError(DomainError):
    code = "not_found"

    def __init__(self, message: str = "Задача не найдена") -> None:
        super().__init__(message)


class InvalidTransitionError(DomainError):
    code = "invalid_transition"

    def __init__(self, message: str = "Недопустимый переход состояния") -> None:
        super().__init__(message)


class ValidationError(DomainError):
    code = "invalid_input"

    def __init__(
        self,
        message: str = "Ошибка валидации входных данных",
        *,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
