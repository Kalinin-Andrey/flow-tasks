# FlowTasks

Локальный мини-канбан: доска со статусами, список задач, метрики потока и выгрузка CSV. Интерфейс — React, TypeScript и Vite. Данные отдаёт backend на FastAPI.

Палитра не из шаблона Vite: белый фон, персиковый `#FFCFAB` и тёмно-синий `#002F55`, шрифт Calibri. Подробности в `UI.md`.

## Быстрый старт

Из корня репозитория:

```bash
docker compose up --build
```

Интерфейс: http://localhost:8000. Backend: http://localhost:8001. Логин по умолчанию `flow`, пароль `tasks`.

Без Docker, из каталога `frontend`:

```bash
npm ci
npm run build
```

`npm run build` проверяет типы и собирает оптимизированный `dist`. Для разработки: `npm run dev`. Адрес API задаётся переменной `API_URL`, в коде хост не записан.

## Снимки

Доска со статистикой и колонками:

![Доска](frontend/docs/board.png)

Список с формой и фильтрами:

![Список](frontend/docs/list.png)

Статус сервиса:

![Статус](frontend/docs/health.png)

## Документы

- `FRONTEND.md` — слои
- `UI.md` — дизайн-система
- `PAGES.md` — страницы
- `DOCKER.md` — сборка
- `DOCUMENTATION.md` — какие промпты легли в эти файлы
