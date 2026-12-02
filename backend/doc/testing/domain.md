# План: домен

Юнит-тесты `TaskService`, переходов и метрик. Файл: `tests/test_domain.py`.

Модули: `domain.task`, `domain.event`, `domain.service`, `domain.metrics`, `domain.repository`.

Тесты не открывают `data.json` и не импортируют `repository.snapshot`.
Хранилище — фейк с `bootstrap`, `read_tasks`, `read_events`, `next_id` и `update`.
Часы фиксированы: `2026-11-12T12:00:00Z`.

## Фикстуры

| Имя | Что даёт |
| --- | --- |
| `fake_repository` | Память: задачи, события, следующий ID, число вызовов `update` |
| `service` | `TaskService` на этом фейке и фиксированных часах |
| `service_with_done` | Задача прошла Backlog, InProgress и Done |

## Позитивные сценарии

| Тест | Ожидание |
| --- | --- |
| `test_service_bootstrap_called_on_init` | Конструктор один раз вызывает `bootstrap` |
| `test_create_task_assigns_monotonic_id_and_backlog` | ID растёт, состояние — Backlog |
| `test_create_task_appends_creation_event` | В журнал пишется создание: `0 → 1` |
| `test_create_task_description_defaults_to_empty` | Нет описания — пустая строка |
| `test_get_task_returns_existing` | Чтение возвращает созданную задачу |
| `test_list_tasks_sorted_by_id` | Список по возрастанию ID |
| `test_list_tasks_filters_by_state` | Фильтр оставляет только выбранное состояние |
| `test_update_title_keeps_state_and_timestamps` | Правка заголовка не трогает состояние и время |
| `test_update_description_only` | Можно изменить только описание |
| `test_transition_backlog_to_in_progress` | Backlog переходит в InProgress |
| `test_transition_in_progress_to_done` | InProgress переходит в Done |
| `test_delete_removes_task_and_appends_zero_event` | Задача исчезает, в журнал пишется `StateTo = 0` |
| `test_metrics_zero_on_empty_journal` | Пустой журнал даёт нули |
| `test_metrics_cycle_and_lead_for_completed_task` | Cycle Time и Lead Time считаются по событиям |
| `test_metrics_throughput_counts_done_inside_seven_days` | Throughput считает Done внутри 7 суток |
| `test_repository_protocol_has_no_snapshot_in_signature` | Порт репозитория не знает `Snapshot` |

## Негативные сценарии

| Тест | Ожидание |
| --- | --- |
| `test_create_blank_title_raises_validation` | Пустой Title — `ValidationError`, код `invalid_title` |
| `test_create_whitespace_title_raises_validation` | Title из пробелов — `invalid_title` |
| `test_update_without_fields_raises_validation` | Правка без полей — `invalid_body` |
| `test_update_blank_title_raises_validation` | Пустой Title при правке — `invalid_title` |
| `test_get_missing_task_raises_not_found` | Нет задачи — `not_found` |
| `test_get_deleted_task_raises_not_found` | Удалённая задача — `not_found` |
| `test_delete_missing_raises_not_found` | Удаление отсутствующей — `not_found` |
| `test_delete_twice_raises_not_found` | Повторное удаление — `not_found` |
| `test_transition_from_done_raises_invalid_transition` | Переход из Done — `invalid_transition` |
| `test_list_tasks_rejects_state_outside_1_2_3` | Фильтр вне 1, 2, 3 — `invalid_state` |
| `test_error_codes_are_not_found_invalid_transition_invalid_input` | Коды: `not_found`, `invalid_transition`, `invalid_input` |

## Инварианты

| Тест | Ожидание |
| --- | --- |
| `test_update_does_not_append_event` | Правка текста не пишет событие |
| `test_events_only_grow` | Журнал только дополняется |
| `test_create_state_is_always_backlog` | Новая задача всегда в Backlog |
| `test_delete_keeps_prior_events` | Удаление не стирает прошлые события |
| `test_metrics_use_events_not_task_fields` | Метрики читают журнал, не поля Task |
| `test_next_id_increases_only_on_create` | Следующий ID растёт только при создании |
| `test_transition_does_not_change_title` | Переход не меняет заголовок |

## Корнер-кейсы

| Тест | Ожидание |
| --- | --- |
| `test_two_creates_get_ids_1_and_2` | Два создания получают ID 1 и 2 |
| `test_description_strip` | Пробелы по краям описания обрезаются |
| `test_throughput_includes_boundary_seven_days_ago` | Событие ровно 7 суток назад входит в Throughput |
| `test_throughput_excludes_older_event` | Более старое событие не входит |
| `test_cycle_time_ignores_task_without_done` | Нет Done — задача не в Cycle Time |
| `test_lead_time_ignores_done_without_creation_event` | Done без создания не в Lead Time |
| `test_average_cycle_time_of_two_tasks` | Cycle Time — среднее по двум задачам |
| `test_list_tasks_empty` | Пустое хранилище даёт пустой список |
| `test_delete_from_each_state_records_state_from` | `StateFrom` удаления равен состоянию задачи |
| `test_update_can_set_description_to_empty_string` | Описание можно обнулить |

## Риски

| Тест | Ожидание |
| --- | --- |
| `test_update_fn_failure_does_not_commit` | Исключение в `update` не сохраняет изменения |
| `test_fake_repository_isolates_two_services` | Два сервиса не делят память |
| `test_malformed_event_timestamp_in_metrics` | Битая метка времени в метриках — ошибка разбора |
| `test_clock_injection_controls_created_at` | Подменённые часы задают `CreatedAt` |
| `test_domain_package_does_not_import_repository_snapshot` | Пакет `domain` не экспортирует `Snapshot` |
| `test_task_and_event_live_in_separate_modules` | `Task` и `Event` в разных модулях |
| `test_large_event_journal_metrics` | Большой журнал считается без ошибки |
| `test_concurrent_update_retries_are_repository_concern_not_service` | Повтор lock — забота repository, не сервиса |
