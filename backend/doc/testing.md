# Тестовые планы

Планы описывают, что проверяет pytest. Исполняемый код — только `tests/test_*.py`.
Планы не лежат в `tests/`: pytest собирает оттуда модули, а закомментированный
Python легко принять за тест.

| Слой | План | Код |
| --- | --- | --- |
| domain | [testing/domain.md](testing/domain.md) | `tests/test_domain.py` |
| repository | [testing/repository.md](testing/repository.md) | `tests/test_repository.py` |
| api | [testing/api.md](testing/api.md) | `tests/test_api.py` |

Запуск из корня репозитория: `pytest`. Линтер: `ruff check api domain repository pkg tests`.

Общие правила:

- Домен не открывает `data.json` и не импортирует `repository.snapshot`. Хранилище — фейк, часы задаются через `clock`.
- Repository работает с отдельным каталогом во временной директории pytest.
- Тесты PostgreSQL в `tests/test_repository.py` пишут в живую базу. Без сервера они пропускаются. Адрес берётся из `DATABASE_URL`, иначе `postgresql://flowtasks:flowtasks@127.0.0.1:5432/flowtasks`.
- API ходит в приложение через `TestClient`, контракт — [`openapi.yaml`](openapi.yaml) и коды `pkg.errors`. Без `DATABASE_URL` это файловое хранилище.
