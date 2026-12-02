# План: API

Функциональные тесты HTTP. Файл: `tests/test_api.py`.

Модули: `api.app`, `api.routes`, `api.errors`, `api.csv`, `api.dashboard`.

Инструменты: pytest и `starlette.testclient.TestClient` (пакет `httpx2`).
У каждого теста свой каталог `data.json`. Контракт — [`openapi.yaml`](../openapi.yaml)
и коды `pkg.errors`.

## Фикстуры

| Имя | Что даёт |
| --- | --- |
| `api_client` | FastAPI, `TaskService` и `JsonFileRepository` на временном каталоге |
| `empty_client` | Тот же клиент с пустым хранилищем |
| `seeded_client` | Одна–три задачи в разных состояниях |
| `assert_error_json` | Статус и тело `{"error", "message"}` |

## GET /

| Тест | Ожидание |
| --- | --- |
| `test_dashboard_returns_200_html` | Страница 200, `text/html` |
| `test_dashboard_contains_three_columns_backlog_in_progress_done` | Колонки Backlog, InProgress, Done |
| `test_dashboard_shows_same_metrics_as_get_metrics` | Цифры совпадают с `GET /metrics` |
| `test_dashboard_link_to_tasks_csv` | Есть ссылка на `tasks.csv` |
| `test_dashboard_cards_match_get_tasks_no_mutations_on_page` | Карточки совпадают со списком, страница ничего не меняет |

## POST /tasks

| Тест | Ожидание |
| --- | --- |
| `test_create_task_returns_201_and_body` | 201 и тело задачи |
| `test_create_task_backlog_state_and_timestamps` | Backlog, метки времени с миллисекундами |
| `test_create_with_description_optional` | Описание необязательно |
| `test_create_invalid_empty_title_400_invalid_title` | Пустой Title — 400 `invalid_title` |
| `test_create_whitespace_title_400` | Пробельный Title — 400 `invalid_title` |
| `test_create_unknown_field_400` | Лишнее поле — 400 `invalid_body` |
| `test_create_invalid_json_400` | Не JSON — 400 `invalid_body` |

## GET /tasks

| Тест | Ожидание |
| --- | --- |
| `test_list_tasks_empty_200_array` | Пустое хранилище — `[]` |
| `test_list_tasks_all_sorted_by_id` | Порядок по ID |
| `test_list_tasks_filter_state_1_2_3` | Фильтр `state` 1, 2 и 3 |
| `test_list_tasks_filter_invalid_state_400` | Иной `state` — 400 `invalid_state` |
| `test_list_excludes_deleted_tasks` | Удалённые не попадают в список |
| `test_list_tasks_pagination_limit_and_offset` | `limit` и `offset` режут уже отсортированный список |
| `test_list_tasks_pagination_invalid_limit` | `limit` меньше 1 — 400 `invalid_query` |
| `test_list_tasks_tag_filter_without_links_is_empty` | `tag` без привязок — пустой список, в том числе вместе со `state` |
| `test_list_tasks_invalid_tag_400` | `tag` меньше 1 — 400 `invalid_query` |

## GET /tasks/done

| Тест | Ожидание |
| --- | --- |
| `test_latest_done_orders_by_recent_state_change` | Последние Done: более поздний переход раньше |
| `test_latest_done_requires_positive_limit` | Нет `limit` или `limit` меньше 1 — 400 `invalid_query` |

## GET /tasks/{taskId}

| Тест | Ожидание |
| --- | --- |
| `test_get_task_returns_200` | Существующая задача — 200 |
| `test_get_task_not_found_404` | Нет задачи — 404 `not_found` |
| `test_get_deleted_task_404` | Удалённая — 404 |
| `test_get_task_invalid_id_non_integer_400` | Нечисло в пути — 400 `invalid_task_id` |
| `test_get_task_id_zero_400` | ID 0 — 400 `invalid_task_id` |

## PATCH /tasks/{taskId}

| Тест | Ожидание |
| --- | --- |
| `test_update_title_only_200_state_unchanged` | Меняется заголовок, состояние нет |
| `test_update_description_only` | Меняется только описание |
| `test_update_both_fields` | Меняются оба поля |
| `test_update_empty_body_400` | Пустое тело — 400 `invalid_body` |
| `test_update_unknown_fields_400` | Лишнее поле — 400 `invalid_body` |
| `test_update_empty_title_400` | Пустой Title — 400 `invalid_title` |
| `test_update_not_found_404` | Нет задачи — 404 |
| `test_update_does_not_change_state_or_timestamps` | Состояние и метки времени те же |

## DELETE /tasks/{taskId}

| Тест | Ожидание |
| --- | --- |
| `test_delete_returns_204_no_body` | 204 без тела |
| `test_delete_then_get_404` | После удаления чтение — 404 |
| `test_delete_twice_404` | Повтор — 404 |
| `test_delete_not_found_404` | Нет задачи — 404 |
| `test_delete_invalid_task_id_400` | Неверный ID — 400 `invalid_task_id` |

## POST /tasks/{taskId}/transition

| Тест | Ожидание |
| --- | --- |
| `test_transition_backlog_to_in_progress_200` | Backlog → InProgress |
| `test_transition_in_progress_to_done_200` | InProgress → Done |
| `test_transition_from_done_409_invalid_transition` | Из Done — 409 `invalid_transition` |
| `test_transition_from_done_idempotent_task_and_events_unchanged` | Повтор transition в Done — 409; Task целиком и журнал Event без изменений |
| `test_transition_missing_task_404` | Нет задачи — 404 |
| `test_transition_with_body_ignored_or_400` | Тело запроса не выбирает целевое состояние |
| `test_transition_updates_current_state_at` | `CurrentStateAt` не раньше прежнего |

## POST /start/{taskId}, POST /complete/{taskId}

| Тест | Ожидание |
| --- | --- |
| `test_start_backlog_to_in_progress_200` | Backlog → InProgress через `/start` |
| `test_complete_in_progress_to_done_200` | InProgress → Done через `/complete` |
| `test_start_from_done_409` | Повторный `/start` из Done — 409 `invalid_transition` |

## GET /metrics

| Тест | Ожидание |
| --- | --- |
| `test_metrics_empty_store_zeros` | Пустое хранилище — нули |
| `test_metrics_json_schema_cycle_lead_throughput` | Только CycleTime, LeadTime, Throughput |
| `test_metrics_reflect_domain_after_transitions` | После переходов Throughput растёт |
| `test_metrics_include_deleted_task_events` | Удаление не вычитает события из метрик |

## GET /tasks.csv

| Тест | Ожидание |
| --- | --- |
| `test_csv_content_type_charset_utf8` | `text/csv; charset=utf-8` |
| `test_csv_content_disposition_attachment_filename` | `attachment; filename="tasks.csv"` |
| `test_csv_header_exact_columns` | Заголовок ID, Title, Description, CreatedAt, State, CurrentStateAt |
| `test_csv_empty_only_header_line` | Нет задач — только заголовок и CRLF |
| `test_csv_matches_list_tasks_order` | Порядок как у `GET /tasks` |
| `test_csv_escapes_comma_quote_crlf_rfc4180` | Запятая, кавычка и перевод строки по RFC 4180 |
| `test_csv_utf8_cyrillic` | Кириллица в UTF-8 |
| `test_csv_excludes_deleted_tasks` | Удалённые не выгружаются |
| `test_csv_formula_injection_prefixes_single_quote` | Поле, похожее на формулу, начинается с `'` |
| `test_csv_no_bom` | Тело без BOM |

## Сквозные инварианты

| Тест | Ожидание |
| --- | --- |
| `test_error_body_always_has_error_and_message_keys` | В ошибке ровно два ключа |
| `test_not_found_http_404_error_code` | 404 и `not_found` |
| `test_invalid_transition_http_409_error_code` | 409 и `invalid_transition` |
| `test_validation_http_400_invalid_title_error_code` | 400 и `invalid_title` |
| `test_created_task_visible_in_list_and_get` | Созданная задача видна в списке и по ID |
| `test_full_pipeline_create_transition_transition_done` | Создание и два перехода приводят в Done |
| `test_update_not_visible_in_metrics_events_unchanged` | Правка текста не меняет метрики |
| `test_delete_removes_from_csv_and_list_metrics_keep_events` | Удаление убирает задачу из списка и CSV, метрики остаются |

## Корнер-кейсы

| Тест | Ожидание |
| --- | --- |
| `test_many_tasks_list_and_csv_consistent` | Длинный список и CSV совпадают по числу строк |
| `test_create_title_trim_reflected_in_response` | Ответ содержит Title уже без краевых пробелов |
| `test_list_filter_returns_empty_when_no_match` | Фильтр без совпадений — пустой массив |
| `test_transition_sequence_idempotent_failure_at_done` | Повтор перехода из Done снова 409 |
| `test_parallel_requests_serialize_no_corruption` | Параллельные создания не портят файл и не дублируют ID |
| `test_metrics_after_delete_still_counts_done_in_throughput` | Throughput после удаления тот же |
| `test_patch_description_to_empty_string` | Описание можно заменить пустой строкой |

## Риски

| Тест | Ожидание |
| --- | --- |
| `test_wrong_http_method_405_where_applicable` | Неподдерживаемый метод — 405 |
| `test_unsupported_media_type_on_post_patch` | Не JSON на запись — 415 или 400 |
| `test_oversized_payload_handling` | Большое тело не даёт 500 |
| `test_path_traversal_not_applicable_to_task_id` | `..` в пути не читает посторонний файл |
| `test_openapi_status_codes_match_implementation` | Коды ответа совпадают со спецификацией |
| `test_dashboard_and_api_share_single_service_state` | Дашборд и API видят одни данные |
| `test_restart_app_data_persists_from_file` | Новый процесс читает тот же `data.json` |
| `test_json_task_field_names_capitalized_as_spec` | Имена полей задачи с заглавной буквы, как в спецификации |
| `test_delete_metrics_lead_time_still_from_journal` | Lead Time после удаления считается по журналу |
