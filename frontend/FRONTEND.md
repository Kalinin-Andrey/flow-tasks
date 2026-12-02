# Архитектура фронтенда

React 19, TypeScript и Vite. Сборка — `npm run build` (`tsc -b` и Vite). В контейнере статику отдаёт nginx.

## Слои

| Каталог | Роль |
| --- | --- |
| `src/pages` | Страницы: доска, список, вход, статус |
| `src/components/ui` | Кнопки, поля, карточка, бейдж, модальное окно, индикатор загрузки. Без запросов |
| `src/components/tasks` | Карточка, список, форма и фильтры задач |
| `src/components/layout` | Шапка и навигация |
| `src/api` | `fetch`, React Query, разбор ошибок |
| `src/types` | Задача, метрики, фильтры, ошибка, health |
| `src/auth` | Сверка логина с env, токен в `localStorage` |
| `src/priority` | Приоритет задачи в `localStorage` |
| `src/tasks` | Допустимый переход статуса и формат длительности |
| `src/theme` | Светлая и тёмная темы |
| `src/styles/global.css` | Токены и общие классы |

Страница не вызывает `fetch` напрямую. Запросы идут через хуки в `src/api/queries.ts`.

## Адрес API

`API_URL` читается из окружения на этапе `npm run build`. В исходниках хост не записан. Пустая строка означает запросы на тот же origin: nginx проксирует `/tasks`, `/metrics`, `/stats` и `/health` на backend.

## Авторизация

Логин и пароль сравниваются с `VITE_AUTH_LOGIN` и `VITE_AUTH_PASSWORD`. После входа в `localStorage` лежит случайный токен, запросы отправляют `Authorization: Bearer`. Ответ `401` очищает токен и открывает `/login`. Backend этот заголовок не проверяет. Cookies нет.
