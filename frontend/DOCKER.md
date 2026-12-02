# Docker

Образы собираются из корня репозитория.

```bash
docker compose up --build
```

| Сервис | Порт на хосте | Проверка |
| --- | --- | --- |
| frontend | 8000 | `wget` главной страницы внутри контейнера |
| backend | 8001 | `GET /health` |
| db | 5432 | `pg_isready` |

Frontend ждёт, пока backend станет healthy. Backend ждёт healthy у PostgreSQL.

## Сборка фронтенда

`frontend/Dockerfile`: `npm ci`, затем `npm run build`. В образ nginx копируется только `dist`. Аргументы сборки:

| Аргумент | Зачем |
| --- | --- |
| `API_URL` | Базовый адрес API. Пусто — тот же origin, nginx проксирует API |
| `VITE_AUTH_LOGIN` | Логин экрана входа. По умолчанию в compose: `flow` |
| `VITE_AUTH_PASSWORD` | Пароль экрана входа. По умолчанию в compose: `tasks` |

Переопределение:

```bash
API_URL=http://127.0.0.1:8001 docker compose up --build frontend
```

Пустой `API_URL` предпочтителен: страница и API на одном origin, браузеру не нужен отдельный CORS-запрос. Если адрес указывает на порт backend, backend разрешает origin `http://localhost:8000` и `http://127.0.0.1:8000` (или список `CORS_ORIGINS`).
