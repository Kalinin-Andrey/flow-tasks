# Планы запросов до и после индексов

Планы сняты на PostgreSQL 16.16 командой `EXPLAIN (ANALYZE, BUFFERS)`.
Схема на момент «до» совпадает с миграцией `0001_base`: первичные ключи,
внешние ключи и ограничения, без вторичных индексов.
Данные: 80 000 задач (Backlog 72 000, InProgress 6 400, Done 1 600),
400 тегов и 80 000 привязок, 90 400 событий.
Перед каждым прогоном выполнен `VACUUM ANALYZE`.

Индексы добавляет отдельная миграция `migrations/versions/0002_indexes.py`:

- `task_state_id_idx` на `task (state, id)` — список с фильтром по статусу;
- `task_done_recent_idx` на `task (current_state_at DESC, id DESC) WHERE state = 3` — топ-N Done;
- `task_tag_tag_id_idx` на `task_tag (tag_id, task_id)` — список с фильтром по тегу;
- `event_state_task_idx` на `event (state_to, task_id, id) INCLUDE (t, state_from)` — первые события для Cycle Time и Lead Time;
- `event_done_t_idx` на `event (t) WHERE state_to = 3` — Throughput за 7 суток.

Смена состояния — точечный `UPDATE` по `id`. Его обслуживает `task_pkey`.
План этого запроса ниже одинаковый по способу доступа и до, и после.

## Фильтр списка по состоянию

Запрос `PostgresTaskRepository.filter_tasks`, когда передан только статус. В замере `state = 3` (Done, 1 600 строк из 80 000).

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
WHERE state = :state
ORDER BY id
```

До индекса планировщик читает всю таблицу `task` и отбрасывает 78 400 строк. После `task_state_id_idx` условие `state = 3` выбирается `Bitmap Index Scan`, время падает с полного прохода до точечного отбора по индексу.

### До индексов

```text
Sort  (cost=1828.99..1832.82 rows=1531 width=37) (actual time=5.845..5.915 rows=1600 loops=1)
  Sort Key: id
  Sort Method: quicksort  Memory: 161kB
  Buffers: shared hit=748
  ->  Seq Scan on task  (cost=0.00..1748.00 rows=1531 width=37) (actual time=0.010..5.561 rows=1600 loops=1)
        Filter: (state = 3)
        Rows Removed by Filter: 78400
        Buffers: shared hit=748
Planning:
  Buffers: shared hit=12
Planning Time: 0.144 ms
Execution Time: 6.028 ms
```

### После индексов

```text
Sort  (cost=897.44..901.55 rows=1643 width=37) (actual time=1.192..1.289 rows=1600 loops=1)
  Sort Key: id
  Sort Method: quicksort  Memory: 161kB
  Buffers: shared hit=751 read=9
  ->  Bitmap Heap Scan on task  (cost=41.15..809.69 rows=1643 width=37) (actual time=0.350..0.960 rows=1600 loops=1)
        Recheck Cond: (state = 3)
        Heap Blocks: exact=748
        Buffers: shared hit=751 read=9
        ->  Bitmap Index Scan on task_state_id_idx  (cost=0.00..40.74 rows=1643 width=0) (actual time=0.224..0.225 rows=1600 loops=1)
              Index Cond: (state = 3)
              Buffers: shared hit=3 read=9
Planning:
  Buffers: shared hit=36
Planning Time: 0.323 ms
Execution Time: 1.439 ms
```

## Фильтр списка по InProgress

Тот же запрос при `state = 2` (6 400 строк). Индекс тот же: `task_state_id_idx`.

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
WHERE state = :state
ORDER BY id
```

До — `Seq Scan` и сортировка. После — `Bitmap Index Scan` по `state = 2`.

### До индексов

```text
Sort  (cost=2150.14..2166.05 rows=6365 width=37) (actual time=6.653..6.930 rows=6400 loops=1)
  Sort Key: id
  Sort Method: quicksort  Memory: 643kB
  Buffers: shared hit=748
  ->  Seq Scan on task  (cost=0.00..1748.00 rows=6365 width=37) (actual time=0.008..5.649 rows=6400 loops=1)
        Filter: (state = 2)
        Rows Removed by Filter: 73600
        Buffers: shared hit=748
Planning Time: 0.075 ms
Execution Time: 7.270 ms
```

### После индексов

```text
Sort  (cost=1382.35..1398.34 rows=6397 width=37) (actual time=2.663..2.975 rows=6400 loops=1)
  Sort Key: id
  Sort Method: quicksort  Memory: 643kB
  Buffers: shared hit=751 read=25
  ->  Bitmap Heap Scan on task  (cost=149.99..977.96 rows=6397 width=37) (actual time=0.499..1.674 rows=6400 loops=1)
        Recheck Cond: (state = 2)
        Heap Blocks: exact=748
        Buffers: shared hit=751 read=25
        ->  Bitmap Index Scan on task_state_id_idx  (cost=0.00..148.39 rows=6397 width=0) (actual time=0.426..0.427 rows=6400 loops=1)
              Index Cond: (state = 2)
              Buffers: shared hit=3 read=25
Planning Time: 0.071 ms
Execution Time: 3.337 ms
```

## Фильтр списка по тегу

Запрос `filter_tasks`, когда передан только тег. В замере `tag_id = 7` (200 задач).

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
WHERE EXISTS (
    SELECT 1
    FROM task_tag
    WHERE task_tag.task_id = task.id
      AND task_tag.tag_id = :tag_id
)
ORDER BY id
```

До индекса привязки читаются последовательно: из 80 000 строк остаётся 200. После `task_tag_tag_id_idx` это `Index Only Scan` без обращений к куче (`Heap Fetches: 0`), затем точечный `Index Scan` по `task_pkey`. Порядок `task_id` в индексе совпадает с `ORDER BY id`, отдельной сортировки нет.

### До индексов

```text
Sort  (cost=2762.64..2763.14 rows=200 width=37) (actual time=4.699..4.712 rows=200 loops=1)
  Sort Key: task.id
  Sort Method: quicksort  Memory: 39kB
  Buffers: shared hit=1033
  ->  Nested Loop  (cost=0.29..2755.00 rows=200 width=37) (actual time=0.020..4.627 rows=200 loops=1)
        Buffers: shared hit=1033
        ->  Seq Scan on task_tag  (cost=0.00..1433.00 rows=200 width=8) (actual time=0.008..4.102 rows=200 loops=1)
              Filter: (tag_id = 7)
              Rows Removed by Filter: 79800
              Buffers: shared hit=433
        ->  Index Scan using task_pkey on task  (cost=0.29..6.61 rows=1 width=37) (actual time=0.002..0.002 rows=1 loops=200)
              Index Cond: (id = task_tag.task_id)
              Buffers: shared hit=600
Planning:
  Buffers: shared hit=33
Planning Time: 0.440 ms
Execution Time: 4.756 ms
```

### После индексов

```text
Nested Loop  (cost=0.71..1329.92 rows=200 width=37) (actual time=0.065..0.632 rows=200 loops=1)
  Buffers: shared hit=601 read=4
  ->  Index Only Scan using task_tag_tag_id_idx on task_tag  (cost=0.42..7.92 rows=200 width=8) (actual time=0.047..0.085 rows=200 loops=1)
        Index Cond: (tag_id = 7)
        Heap Fetches: 0
        Buffers: shared hit=1 read=4
  ->  Index Scan using task_pkey on task  (cost=0.29..6.61 rows=1 width=37) (actual time=0.002..0.002 rows=1 loops=200)
        Index Cond: (id = task_tag.task_id)
        Buffers: shared hit=600
Planning:
  Buffers: shared hit=30
Planning Time: 0.426 ms
Execution Time: 0.678 ms
```

## Фильтр по состоянию и тегу вместе

Оба предиката сразу: `state = 2` и `tag_id = 13`. В выборке 67 задач.

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
WHERE state = :state
  AND EXISTS (
      SELECT 1
      FROM task_tag
      WHERE task_tag.task_id = task.id
        AND task_tag.tag_id = :tag_id
  )
ORDER BY id
```

До — последовательный проход `task_tag` и проверка `state` по `task_pkey`. После статус берётся из `task_state_id_idx`, тег — из `task_tag_tag_id_idx` (`Index Only Scan`, `Heap Fetches: 0`), строки соединяются по `id`.

### До индексов

```text
Sort  (cost=2755.82..2755.86 rows=16 width=37) (actual time=7.294..7.301 rows=67 loops=1)
  Sort Key: task.id
  Sort Method: quicksort  Memory: 29kB
  Buffers: shared hit=1033
  ->  Nested Loop  (cost=0.29..2755.50 rows=16 width=37) (actual time=0.022..7.236 rows=67 loops=1)
        Buffers: shared hit=1033
        ->  Seq Scan on task_tag  (cost=0.00..1433.00 rows=200 width=8) (actual time=0.009..6.418 rows=200 loops=1)
              Filter: (tag_id = 13)
              Rows Removed by Filter: 79800
              Buffers: shared hit=433
        ->  Index Scan using task_pkey on task  (cost=0.29..6.61 rows=1 width=37) (actual time=0.003..0.003 rows=0 loops=200)
              Index Cond: (id = task_tag.task_id)
              Filter: (state = 2)
              Rows Removed by Filter: 1
              Buffers: shared hit=600
Planning:
  Buffers: shared hit=12
Planning Time: 0.294 ms
Execution Time: 7.395 ms
```

### После индексов

```text
Sort  (cost=1005.49..1005.53 rows=16 width=37) (actual time=3.550..3.557 rows=67 loops=1)
  Sort Key: task.id
  Sort Method: quicksort  Memory: 29kB
  Buffers: shared hit=779 read=1
  ->  Hash Join  (cost=160.41..1005.17 rows=16 width=37) (actual time=0.609..3.491 rows=67 loops=1)
        Hash Cond: (task.id = task_tag.task_id)
        Buffers: shared hit=779 read=1
        ->  Bitmap Heap Scan on task  (cost=149.99..977.96 rows=6397 width=37) (actual time=0.510..2.311 rows=6400 loops=1)
              Recheck Cond: (state = 2)
              Heap Blocks: exact=748
              Buffers: shared hit=776
              ->  Bitmap Index Scan on task_state_id_idx  (cost=0.00..148.39 rows=6397 width=0) (actual time=0.312..0.313 rows=6400 loops=1)
                    Index Cond: (state = 2)
                    Buffers: shared hit=28
        ->  Hash  (cost=7.92..7.92 rows=200 width=8) (actual time=0.090..0.091 rows=200 loops=1)
              Buckets: 1024  Batches: 1  Memory Usage: 16kB
              Buffers: shared hit=3 read=1
              ->  Index Only Scan using task_tag_tag_id_idx on task_tag  (cost=0.42..7.92 rows=200 width=8) (actual time=0.036..0.054 rows=200 loops=1)
                    Index Cond: (tag_id = 13)
                    Heap Fetches: 0
                    Buffers: shared hit=3 read=1
Planning:
  Buffers: shared hit=13
Planning Time: 0.358 ms
Execution Time: 3.702 ms
```

## Топ-N последних Done

Запрос `PostgresTaskRepository.latest_done_tasks`. В замере `limit = 10`.

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
WHERE state = 3
ORDER BY current_state_at DESC, id DESC
LIMIT :limit
```

До индекса читаются все 1 600 Done и сортируются. После `task_done_recent_idx` план — `Index Scan` ровно на 10 строк, без сортировки.

### До индексов

```text
Limit  (cost=1781.08..1781.11 rows=10 width=37) (actual time=13.445..13.449 rows=10 loops=1)
  Buffers: shared hit=748
  ->  Sort  (cost=1781.08..1784.91 rows=1531 width=37) (actual time=13.443..13.445 rows=10 loops=1)
        Sort Key: current_state_at DESC, id DESC
        Sort Method: top-N heapsort  Memory: 26kB
        Buffers: shared hit=748
        ->  Seq Scan on task  (cost=0.00..1748.00 rows=1531 width=37) (actual time=0.016..12.812 rows=1600 loops=1)
              Filter: (state = 3)
              Rows Removed by Filter: 78400
              Buffers: shared hit=748
Planning:
  Buffers: shared hit=15
Planning Time: 0.178 ms
Execution Time: 13.743 ms
```

### После индексов

```text
Limit  (cost=0.28..8.68 rows=10 width=37) (actual time=0.035..0.042 rows=10 loops=1)
  Buffers: shared hit=5 read=2
  ->  Index Scan using task_done_recent_idx on task  (cost=0.28..1380.61 rows=1643 width=37) (actual time=0.034..0.040 rows=10 loops=1)
        Buffers: shared hit=5 read=2
Planning Time: 0.103 ms
Execution Time: 0.058 ms
```

## Метрики по журналу

Запрос `PostgresTaskRepository.metrics_at`. `DISTINCT ON (task_id)` берёт первое по `id` событие создания, входа в InProgress и входа в Done. Throughput считает события Done за 7 суток до момента замера `2026-11-18 00:00:00+00` (151 событие).

```sql
WITH started AS (
    SELECT DISTINCT ON (task_id) task_id, t AS started_at
    FROM event
    WHERE state_to = 2
    ORDER BY task_id, id
),
created AS (
    SELECT DISTINCT ON (task_id) task_id, t AS created_at
    FROM event
    WHERE state_from = 0 AND state_to = 1
    ORDER BY task_id, id
),
finished AS (
    SELECT DISTINCT ON (task_id) task_id, t AS finished_at
    FROM event
    WHERE state_to = 3
    ORDER BY task_id, id
)
SELECT
    COALESCE((
        SELECT avg(EXTRACT(EPOCH FROM (finished.finished_at - started.started_at)))
        FROM finished
        JOIN started USING (task_id)
    ), 0) AS cycle_time,
    COALESCE((
        SELECT avg(EXTRACT(EPOCH FROM (finished.finished_at - created.created_at)))
        FROM finished
        JOIN created USING (task_id)
    ), 0) AS lead_time,
    (
        SELECT count(*)::int
        FROM event
        WHERE state_to = 3
          AND t >= :moment - interval '7 days'
          AND t <= :moment
    ) AS throughput
```

До индексов каждый подзапрос — `Seq Scan` по 90 400 событиям, для первого создания ещё и внешняя сортировка на диске. После `event_state_task_idx` три `DISTINCT ON` идут как `Index Only Scan` (`Heap Fetches: 0`) по `state_to`. Окно Throughput идёт по частичному `event_done_t_idx`: `Index Only Scan` с условием на `t`, 3 страницы вместо всей таблицы.

### До индексов

```text
Result  (cost=16109.18..16109.19 rows=1 width=68) (actual time=96.514..96.523 rows=1 loops=1)
  Buffers: shared hit=2660, temp read=334 written=335
  CTE finished
    ->  Unique  (cost=1930.06..1942.09 rows=2398 width=24) (actual time=7.666..8.179 rows=1600 loops=1)
          Buffers: shared hit=665
          ->  Sort  (cost=1930.06..1936.08 rows=2405 width=24) (actual time=7.664..7.799 rows=2400 loops=1)
                Sort Key: event.task_id, event.id
                Sort Method: quicksort  Memory: 209kB
                Buffers: shared hit=665
                ->  Seq Scan on event  (cost=0.00..1795.00 rows=2405 width=24) (actual time=6.416..6.907 rows=2400 loops=1)
                      Filter: (state_to = 3)
                      Rows Removed by Filter: 88000
                      Buffers: shared hit=665
  InitPlan 2 (returns $1)
    ->  Aggregate  (cost=2606.47..2606.48 rows=1 width=32) (actual time=22.393..22.397 rows=1 loops=1)
          Buffers: shared hit=1330
          ->  Hash Join  (cost=2534.23..2588.48 rows=2398 width=16) (actual time=20.567..21.901 rows=1600 loops=1)
                Hash Cond: (finished.task_id = started.task_id)
                Buffers: shared hit=1330
                ->  CTE Scan on finished  (cost=0.00..47.96 rows=2398 width=16) (actual time=7.671..8.585 rows=1600 loops=1)
                      Buffers: shared hit=665
                ->  Hash  (cost=2434.97..2434.97 rows=7941 width=16) (actual time=12.841..12.843 rows=8000 loops=1)
                      Buckets: 8192  Batches: 1  Memory Usage: 439kB
                      Buffers: shared hit=665
                      ->  Subquery Scan on started  (cost=2315.43..2434.97 rows=7941 width=16) (actual time=8.633..11.523 rows=8000 loops=1)
                            Buffers: shared hit=665
                            ->  Unique  (cost=2315.43..2355.56 rows=7941 width=24) (actual time=8.631..10.406 rows=8000 loops=1)
                                  Buffers: shared hit=665
                                  ->  Sort  (cost=2315.43..2335.50 rows=8025 width=24) (actual time=8.628..9.137 rows=8000 loops=1)
                                        Sort Key: event_1.task_id, event_1.id
                                        Sort Method: quicksort  Memory: 568kB
                                        Buffers: shared hit=665
                                        ->  Seq Scan on event event_1  (cost=0.00..1795.00 rows=8025 width=24) (actual time=5.854..7.325 rows=8000 loops=1)
                                              Filter: (state_to = 2)
                                              Rows Removed by Filter: 82400
                                              Buffers: shared hit=665
  InitPlan 3 (returns $2)
    ->  Aggregate  (cost=9087.54..9087.55 rows=1 width=32) (actual time=65.928..65.930 rows=1 loops=1)
          Buffers: shared hit=665, temp read=334 written=335
          ->  Merge Join  (cost=7902.21..9069.55 rows=2398 width=16) (actual time=37.982..65.398 rows=1600 loops=1)
                Merge Cond: (finished_1.task_id = event_2.task_id)
                Buffers: shared hit=665, temp read=334 written=335
                ->  Sort  (cost=182.58..188.57 rows=2398 width=16) (actual time=0.433..0.530 rows=1600 loops=1)
                      Sort Key: finished_1.task_id
                      Sort Method: quicksort  Memory: 111kB
                      ->  CTE Scan on finished finished_1  (cost=0.00..47.96 rows=2398 width=16) (actual time=0.001..0.188 rows=1600 loops=1)
                ->  Unique  (cost=7719.63..8073.36 rows=62212 width=24) (actual time=37.525..57.887 rows=80000 loops=1)
                      Buffers: shared hit=665, temp read=334 written=335
                      ->  Sort  (cost=7719.63..7896.49 rows=70745 width=24) (actual time=37.523..46.322 rows=80000 loops=1)
                            Sort Key: event_2.task_id, event_2.id
                            Sort Method: external merge  Disk: 2672kB
                            Buffers: shared hit=665, temp read=334 written=335
                            ->  Seq Scan on event event_2  (cost=0.00..2021.00 rows=70745 width=24) (actual time=0.012..15.656 rows=80000 loops=1)
                                  Filter: ((state_from = 0) AND (state_to = 1))
                                  Rows Removed by Filter: 10400
                                  Buffers: shared hit=665
  InitPlan 4 (returns $3)
    ->  Aggregate  (cost=2473.05..2473.06 rows=1 width=4) (actual time=8.181..8.181 rows=1 loops=1)
          Buffers: shared hit=665
          ->  Seq Scan on event event_3  (cost=0.00..2473.00 rows=18 width=0) (actual time=7.945..8.164 rows=151 loops=1)
                Filter: ((t <= '2026-11-18 00:00:00+00'::timestamp with time zone) AND (state_to = 3) AND (t >= ('2026-11-18 00:00:00+00'::timestamp with time zone - '7 days'::interval)))
                Rows Removed by Filter: 90249
                Buffers: shared hit=665
Planning:
  Buffers: shared hit=27
Planning Time: 0.610 ms
Execution Time: 97.343 ms
```

### После индексов

```text
Result  (cost=5857.87..5857.88 rows=1 width=68) (actual time=57.209..57.215 rows=1 loops=1)
  Buffers: shared hit=8 read=652
  CTE finished
    ->  Result  (cost=0.42..114.58 rows=2301 width=24) (actual time=0.036..1.066 rows=1600 loops=1)
          Buffers: shared hit=1 read=20
          ->  Unique  (cost=0.42..114.58 rows=2301 width=24) (actual time=0.035..0.820 rows=1600 loops=1)
                Buffers: shared hit=1 read=20
                ->  Index Only Scan using event_state_task_idx on event  (cost=0.42..108.81 rows=2308 width=24) (actual time=0.034..0.376 rows=2400 loops=1)
                      Index Cond: (state_to = 3)
                      Heap Fetches: 0
                      Buffers: shared hit=1 read=20
  InitPlan 2 (returns $1)
    ->  Aggregate  (cost=630.71..630.72 rows=1 width=32) (actual time=8.511..8.513 rows=1 loops=1)
          Buffers: shared hit=4 read=78
          ->  Hash Join  (cost=561.39..613.45 rows=2301 width=16) (actual time=6.143..8.057 rows=1600 loops=1)
                Hash Cond: (finished.task_id = started.task_id)
                Buffers: shared hit=4 read=78
                ->  CTE Scan on finished  (cost=0.00..46.02 rows=2301 width=16) (actual time=0.038..1.570 rows=1600 loops=1)
                      Buffers: shared hit=1 read=20
                ->  Hash  (cost=463.93..463.93 rows=7797 width=16) (actual time=6.072..6.074 rows=8000 loops=1)
                      Buckets: 8192  Batches: 1  Memory Usage: 439kB
                      Buffers: shared hit=3 read=58
                      ->  Subquery Scan on started  (cost=0.42..463.93 rows=7797 width=16) (actual time=0.021..4.916 rows=8000 loops=1)
                            Buffers: shared hit=3 read=58
                            ->  Result  (cost=0.42..385.96 rows=7797 width=24) (actual time=0.020..3.911 rows=8000 loops=1)
                                  Buffers: shared hit=3 read=58
                                  ->  Unique  (cost=0.42..385.96 rows=7797 width=24) (actual time=0.020..2.706 rows=8000 loops=1)
                                        Buffers: shared hit=3 read=58
                                        ->  Index Only Scan using event_state_task_idx on event event_1  (cost=0.42..366.26 rows=7877 width=24) (actual time=0.019..1.187 rows=8000 loops=1)
                                              Index Cond: (state_to = 2)
                                              Heap Fetches: 0
                                              Buffers: shared hit=3 read=58
  InitPlan 3 (returns $2)
    ->  Aggregate  (cost=5107.88..5107.89 rows=1 width=32) (actual time=48.618..48.619 rows=1 loops=1)
          Buffers: shared hit=3 read=572
          ->  Merge Join  (cost=174.93..5090.62 rows=2301 width=16) (actual time=0.567..47.999 rows=1600 loops=1)
                Merge Cond: (finished_1.task_id = event_2.task_id)
                Buffers: shared hit=3 read=572
                ->  Sort  (cost=174.51..180.26 rows=2301 width=16) (actual time=0.492..0.640 rows=1600 loops=1)
                      Sort Key: finished_1.task_id
                      Sort Method: quicksort  Memory: 111kB
                      ->  CTE Scan on finished finished_1  (cost=0.00..46.02 rows=2301 width=16) (actual time=0.001..0.266 rows=1600 loops=1)
                ->  Result  (cost=0.42..4098.66 rows=62635 width=24) (actual time=0.046..41.124 rows=80000 loops=1)
                      Buffers: shared hit=3 read=572
                      ->  Unique  (cost=0.42..4098.66 rows=62635 width=24) (actual time=0.045..29.274 rows=80000 loops=1)
                            Buffers: shared hit=3 read=572
                            ->  Index Only Scan using event_state_task_idx on event event_2  (cost=0.42..3920.72 rows=71177 width=24) (actual time=0.044..13.845 rows=80000 loops=1)
                                  Index Cond: (state_to = 1)
                                  Filter: (state_from = 0)
                                  Heap Fetches: 0
                                  Buffers: shared hit=3 read=572
  InitPlan 4 (returns $3)
    ->  Aggregate  (cost=4.67..4.68 rows=1 width=4) (actual time=0.073..0.074 rows=1 loops=1)
          Buffers: shared hit=1 read=2
          ->  Index Only Scan using event_done_t_idx on event event_3  (cost=0.28..4.62 rows=17 width=0) (actual time=0.053..0.063 rows=151 loops=1)
                Index Cond: ((t >= ('2026-11-18 00:00:00+00'::timestamp with time zone - '7 days'::interval)) AND (t <= '2026-11-18 00:00:00+00'::timestamp with time zone))
                Heap Fetches: 0
                Buffers: shared hit=1 read=2
Planning:
  Buffers: shared hit=29
Planning Time: 0.511 ms
Execution Time: 57.500 ms
```

## Смена состояния

Репозиторий обновляет строку задачи по первичному ключу. Замер — тот же доступ: одна строка `id = 101`, которая сейчас в Backlog.

```sql
UPDATE task
SET state = :state,
    current_state_at = :current_state_at
WHERE id = :id
  AND state = :expected
```

И до, и после миграции `0002` план — `Index Scan` по `task_pkey`. Точечное изменение состояния уже обслуживается первичным ключом из `0001_base`. Второй индекс по `id` план не улучшает, поэтому `0002_indexes` его не создаёт.

### До индексов

```text
Update on task  (cost=0.29..8.31 rows=0 width=0) (actual time=0.194..0.194 rows=0 loops=1)
  Buffers: shared hit=24
  ->  Index Scan using task_pkey on task  (cost=0.29..8.31 rows=1 width=16) (actual time=0.048..0.049 rows=1 loops=1)
        Index Cond: (id = 101)
        Filter: (state = 1)
        Buffers: shared hit=6
Planning Time: 0.088 ms
Trigger for constraint task_state_fkey: time=0.325 calls=1
Execution Time: 0.644 ms
```

### После индексов

```text
Update on task  (cost=0.29..8.31 rows=0 width=0) (actual time=0.133..0.134 rows=0 loops=1)
  Buffers: shared hit=20 dirtied=1
  ->  Index Scan using task_pkey on task  (cost=0.29..8.31 rows=1 width=16) (actual time=0.027..0.039 rows=1 loops=1)
        Index Cond: (id = 101)
        Filter: (state = 1)
        Buffers: shared hit=5
Planning Time: 0.114 ms
Trigger for constraint task_state_fkey: time=0.109 calls=1
Execution Time: 0.281 ms
```
