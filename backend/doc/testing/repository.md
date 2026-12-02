# План: repository

Тесты файла `data.json`, lock и атомарной записи. Файл: `tests/test_repository.py`.

Модули: `repository`, `repository.json_store`, `repository.snapshot`, `repository.exceptions`.
Отдельного модуля блокировки нет: lock живёт в `JsonFileRepository`.

Инструменты: `pytest`, `tmp_path`, `threading`. Время lock при необходимости подменяется.

## Фикстуры

| Имя | Что даёт |
| --- | --- |
| `isolated_data_dir` | Свой каталог данных |
| `repository` | `JsonFileRepository` в этом каталоге |
| `valid_snapshot_file` | Уже записанный корректный `data.json` |
| `corrupt_files` | Битый JSON, пустой файл, массив вместо объекта |
| `lock_helper` | Файл `.lock` с заданным временем изменения |

## Позитивные сценарии

| Тест | Ожидание |
| --- | --- |
| `test_bootstrap_missing_file_writes_empty_snapshot` | Нет файла — создаётся пустой снимок |
| `test_bootstrap_valid_file_loads_without_rewrite` | Верный файл читается и не переписывается |
| `test_read_current_matches_disk_after_load` | Чтение совпадает с диском |
| `test_mutate_appends_event_and_task_persists` | Задача и событие сохраняются |
| `test_mutate_increments_version_field` | Каждая запись обновляет `version` |
| `test_write_uses_temp_data_timestamp_json_then_replaces_data_json` | Запись идёт во временный файл и заменяет `data.json` |
| `test_lock_released_after_successful_mutate` | После успеха `.lock` нет |
| `test_ensure_data_dir_creates_when_absent` | Каталог данных создаётся сам |
| `test_save_snapshot_via_mutate_path` | Полная замена снимка идёт через тот же путь записи |
| `test_utf8_content_roundtrip` | UTF-8 читается и пишется без потерь |

## Негативные сценарии

| Тест | Ожидание |
| --- | --- |
| `test_bootstrap_invalid_json_archives_and_recreates` | Битый JSON архивируется, создаётся пустой снимок |
| `test_bootstrap_missing_required_keys_archives` | Нет обязательных ключей — файл архивируется |
| `test_bootstrap_wrong_types_archives` | Неверные типы — файл архивируется |
| `test_parse_snapshot_reports_error_without_partial_state` | Ошибка разбора не возвращает полусобранный снимок |
| `test_mutate_write_error_preserves_old_data_json` | Ошибка записи оставляет прежний `data.json` |
| `test_mutate_rename_error_preserves_old_data_json` | Ошибка замены оставляет прежний файл |
| `test_release_lock_on_exception_in_update_fn` | Исключение в функции обновления снимает lock |
| `test_release_lock_on_exception_in_serialize` | Исключение при сериализации снимает lock |

## Инварианты

| Тест | Ожидание |
| --- | --- |
| `test_events_never_shrink_on_successful_mutate` | Успешная запись не укорачивает журнал |
| `test_tasks_replaced_only_as_whole_snapshot_from_domain` | Задачи заменяются снимком целиком |
| `test_next_id_unchanged_unless_domain_changed_it` | `next_id` меняется только если его сменил домен |
| `test_version_always_present_and_string_after_write` | После записи `version` — непустая строка |
| `test_lock_file_absent_after_success_and_after_failed_mutate` | Lock снят и после успеха, и после ошибки |
| `test_corrupt_file_never_left_as_only_active_copy_after_bootstrap` | После bootstrap активный файл — валидный снимок |
| `test_archived_corrupt_not_deleted_automatically` | Архив порчи сам не удаляется |

## Корнер-кейсы

| Тест | Ожидание |
| --- | --- |
| `test_two_processes_mutate_serialize_no_lost_events` | Две записи подряд не теряют события |
| `test_waiter_reloads_snapshot_after_lock_disappears` | После чужого lock читается новый снимок |
| `test_update_fn_rerun_sees_concurrent_append` | Повтор функции видит уже дописанное событие |
| `test_lock_younger_than_ttl_waits_no_steal` | Свежий lock не отбирается |
| `test_lock_older_than_ttl_removed_and_acquired` | Lock старше TTL снимается и берётся заново |
| `test_lock_poll_interval_respected_under_contention` | Ожидание lock идёт с заданным интервалом |
| `test_bootstrap_twice_on_same_valid_file_no_duplicate_corrupt` | Повторный bootstrap верного файла не плодит архивы |
| `test_archive_filename_collision_adds_extra_suffix` | Занятое имя архива получает суффикс |
| `test_read_current_while_writer_active_returns_parseable_json` | Чтение во время записи даёт целый JSON |
| `test_empty_tasks_and_large_events_journal` | Пустой список задач и длинный журнал сохраняются |
| `test_data_json_missing_mid_process_triggers_storage_error` | Пропавший файл при чтении — ошибка хранилища |
| `test_temp_file_left_on_crash_does_not_break_next_mutate` | Оставшийся временный файл не ломает следующую запись |
| `test_idempotent_mutate_no_op_behavior_documented` | Повтор той же записи не портит снимок |

## Риски

| Тест | Ожидание |
| --- | --- |
| `test_race_lock_released_between_reload_and_write_triggers_retry` | Lock, снятый между чтением и записью, приводит к повтору |
| `test_infinite_contention_hits_max_attempts_lock_timeout` | Бесконечное ожидание упирается в лимит попыток |
| `test_stale_temp_files_accumulation_policy` | Временные файлы не копятся после записи |
| `test_disk_full_enospc` | Нет места — ошибка хранилища, старый файл цел |
| `test_permission_denied_on_data_or_lock` | Нет прав на файл или lock — ошибка хранилища |
| `test_readonly_data_json_on_write` | Файл только для чтения не затирается частично |
| `test_symbolic_link_in_data_dir_if_platform` | Симлинк в каталоге данных не обходит каталог |
| `test_clock_skew_affects_version_but_not_corruption` | Сдвиг часов меняет `version`, но не помечает файл порчей |
| `test_partial_read_before_atomic_replace_not_exposed_as_valid` | Недописанный временный файл не становится `data.json` |
| `test_windows_replace_vs_posix_rename_semantics` | Замена файла работает на Windows и POSIX |
| `test_docker_volume_persistence_paths_relative_to_cwd` | Путь данных задаётся явно, не зависит от случайного cwd |
| `test_manual_edit_data_json_overwritten_by_mutate` | Следующая запись заменяет ручную правку целиком |
| `test_bootstrap_does_not_truncate_events_in_valid_file` | Верный журнал при старте не обрезается |
| `test_lock_ttl_exactly_10_seconds_boundary` | Граница TTL 10 секунд трактуется однозначно |
| `test_double_release_lock_harmless` | Повторное снятие lock ничего не ломает |
| `test_acquire_after_self_release_succeeds` | После своего release lock берётся снова |

## PostgreSQL

Фикстура `pg_repo`: своя схема в PostgreSQL, в неё накатывается базовая миграция. Нет сервера — тесты этой секции пропускаются. Файл тот же, `tests/test_repository.py`.

| Тест | Ожидание |
| --- | --- |
| `test_postgres_repository_satisfies_protocol` | Репозиторий подходит под `TaskRepository` |
| `test_postgres_task_roundtrip_and_next_id` | Задача читается обратно, следующий ID растёт |
| `test_task_accepts_zero_one_or_many_tags` | У задачи 0, 1 или несколько тегов |
| `test_same_tag_cannot_be_attached_twice` | Один и тот же тег нельзя передать дважды |
| `test_tag_name_is_unique_and_not_blank` | Имя тега уникально и не пустое |
| `test_one_tag_can_mark_several_tasks` | Один тег помечает несколько задач |
| `test_replacing_tags_drops_the_previous_set` | Новый набор тегов заменяет старый |
| `test_unknown_tag_does_not_change_existing_links` | Неизвестный тег не меняет уже привязанные |
| `test_delete_task_keeps_tag_and_journal` | Удаление задачи оставляет тег и журнал |
| `test_used_tag_cannot_be_deleted` | Тег, привязанный к задаче, не удаляется |
| `test_duplicate_task_tag_pair_rejected_by_database` | Повторная пара задача–тег отвергается ограничением базы |
| `test_task_rejects_status_outside_state_table` | Статус вне таблицы `state` не записывается, строка задачи остаётся прежней |
