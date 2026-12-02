# База FlowTasks

PostgreSQL заменяет файл `data/data.json`. В базе лежат текущие задачи, полный журнал Event и теги. Пользователей нет.

Задача хранится, пока её не удалили. Удаление убирает строку задачи и её привязки к тегам, но не строки журнала. `id` задачи выдаёт `IDENTITY` с 1 и после удаления не переиспользуется.

Тег заводится отдельно от задачи. К задаче можно не привязывать теги или привязать любое число тегов, в том числе один. Одна и та же пара «задача — тег» не повторяется. Имя тега уникально.

Состояния задачи: `1` Backlog, `2` InProgress, `3` Done. В журнале `0` означает «состояния не было» или удаление и в таблицу `state` не входит.

Параметры ниже — это аргументы подготовленного запроса (`$1`, `$2`, …).

## Таблицы

```sql
CREATE TABLE state (
    id smallint PRIMARY KEY,
    name text NOT NULL UNIQUE
);

INSERT INTO state (id, name) VALUES
    (1, 'Backlog'),
    (2, 'InProgress'),
    (3, 'Done');

CREATE TABLE task (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL CHECK (title = btrim(title) AND title <> ''),
    description text NOT NULL DEFAULT '' CHECK (description = btrim(description)),
    created_at timestamptz NOT NULL,
    state smallint NOT NULL REFERENCES state (id),
    current_state_at timestamptz NOT NULL
);

CREATE TABLE event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id bigint NOT NULL,
    state_from smallint NOT NULL CHECK (state_from IN (0, 1, 2, 3)),
    state_to smallint NOT NULL CHECK (state_to IN (0, 1, 2, 3)),
    t timestamptz NOT NULL
);

CREATE TABLE tag (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (name = btrim(name) AND name <> '')
);

CREATE TABLE task_tag (
    task_id bigint NOT NULL REFERENCES task (id) ON DELETE CASCADE,
    tag_id bigint NOT NULL REFERENCES tag (id) ON DELETE RESTRICT,
    PRIMARY KEY (task_id, tag_id)
);

CREATE INDEX event_task_id_id_idx ON event (task_id, id);
CREATE INDEX event_done_t_idx ON event (t) WHERE state_to = 3;
CREATE INDEX task_state_id_idx ON task (state, id);
CREATE INDEX task_tag_tag_id_idx ON task_tag (tag_id);
```

У `event.task_id` нет внешнего ключа на `task`: событие остаётся после удаления задачи. Первичный ключ `task_tag` не даёт привязать один и тот же тег к задаче дважды.

## Завести тег

Имя обрезается по краям. Пустое имя не проходит `CHECK`. Повтор имени не проходит `UNIQUE`.

```sql
INSERT INTO tag (name)
VALUES (btrim($1))
RETURNING id, name;
```

## Список тегов

```sql
SELECT id, name
FROM tag
ORDER BY name;
```

## Привязать теги к задаче

`$1` — `id` задачи, `$2` — массив `id` тегов, которым задача должна обладать после вызова. Пустой массив оставляет задачу без тегов. Один тег допустим. Повтор одного и того же `id` внутри массива — отказ до записи. Чужая задача не находится: `DELETE` не меняет ни одной строки привязок, а приложение отвечает `404`, если `task` с таким `id` нет.

```sql
BEGIN;

SELECT id FROM task WHERE id = $1 FOR UPDATE;

SELECT tag_id
FROM unnest($2::bigint[]) AS tag_id
GROUP BY tag_id
HAVING count(*) > 1;

DELETE FROM task_tag WHERE task_id = $1;

INSERT INTO task_tag (task_id, tag_id)
SELECT $1, tag_id
FROM unnest($2::bigint[]) AS tag_id;

COMMIT;
```

Если запрос с `GROUP BY` вернул строку, тот же тег передан дважды: `ROLLBACK` и `400`. Если в массиве есть неизвестный тег, вставка нарушает внешний ключ.

## Снять теги с задачи

Тот же сценарий с пустым массивом. Удаление задачи тоже снимает привязки: у `task_tag` стоит `ON DELETE CASCADE`. Сами теги при этом остаются.

## Удалить неиспользуемый тег

Тег, который ещё привязан, не удаляется (`ON DELETE RESTRICT`).

```sql
DELETE FROM tag
WHERE id = $1
  AND NOT EXISTS (
      SELECT 1 FROM task_tag WHERE tag_id = $1
  );
```

Ноль строк — тег не найден или ещё висит на задаче.

## Создать задачу

`$1` — заголовок, `$2` — описание или `NULL`, `$3` — текущий момент UTC. Состояние всегда Backlog. В журнал пишется создание: `state_from = 0`, `state_to = 1`, время совпадает с `created_at`. Событие правки тегов сюда не входит: привязка тегов журнал не пополняет.

```sql
WITH created AS (
    INSERT INTO task (title, description, created_at, state, current_state_at)
    VALUES (
        btrim($1),
        btrim(COALESCE($2, '')),
        $3::timestamptz,
        1,
        $3::timestamptz
    )
    RETURNING id, title, description, created_at, state, current_state_at
),
logged AS (
    INSERT INTO event (task_id, state_from, state_to, t)
    SELECT id, 0, 1, created_at FROM created
)
SELECT * FROM created;
```

## Прочитать задачу

Нет строки — задача не создавалась или уже удалена. Снаружи это один и тот же `404`.

```sql
SELECT
    t.id,
    t.title,
    t.description,
    t.created_at,
    t.state,
    t.current_state_at,
    COALESCE(
        array_agg(g.id ORDER BY g.name) FILTER (WHERE g.id IS NOT NULL),
        '{}'
    ) AS tag_ids,
    COALESCE(
        array_agg(g.name ORDER BY g.name) FILTER (WHERE g.id IS NOT NULL),
        '{}'
    ) AS tag_names
FROM task AS t
LEFT JOIN task_tag AS tt ON tt.task_id = t.id
LEFT JOIN tag AS g ON g.id = tt.tag_id
WHERE t.id = $1
GROUP BY t.id;
```

## Список задач

`$1` — состояние или `NULL` (все неудалённые). `$2` — тег или `NULL`. `$3` — `limit` или `NULL`, `$4` — `offset`. Порядок — по возрастанию `id`. Удалённых строк в `task` нет, отдельный фильтр не нужен.

```sql
SELECT
    t.id,
    t.title,
    t.description,
    t.created_at,
    t.state,
    t.current_state_at,
    COALESCE(
        array_agg(g.name ORDER BY g.name) FILTER (WHERE g.id IS NOT NULL),
        '{}'
    ) AS tag_names
FROM task AS t
LEFT JOIN task_tag AS tt ON tt.task_id = t.id
LEFT JOIN tag AS g ON g.id = tt.tag_id
WHERE ($1::smallint IS NULL OR t.state = $1)
  AND (
      $2::bigint IS NULL
      OR EXISTS (
          SELECT 1
          FROM task_tag AS filter_tag
          WHERE filter_tag.task_id = t.id
            AND filter_tag.tag_id = $2
      )
  )
GROUP BY t.id
ORDER BY t.id
LIMIT $3 OFFSET COALESCE($4, 0);
```

## Изменить заголовок и описание

Меняются только текст. Состояние, оба времени и журнал не трогаются. Ноль строк — `404`.

```sql
UPDATE task
SET title = btrim($2),
    description = btrim(COALESCE($3, ''))
WHERE id = $1
RETURNING id, title, description, created_at, state, current_state_at;
```

## Перевести в следующее состояние

Допустимы только Backlog → InProgress и InProgress → Done. `$2` — состояние, которое задача имеет сейчас, `$3` — единственное следующее, `$4` — момент перехода. Условие `state = $2` не даёт двум параллельным переводам пройти оба. Ноль строк при существующей задаче — `409`. Задачи нет — `404`. Запись журнала пишется только вместе с обновлением строки.

```sql
WITH moved AS (
    UPDATE task
    SET state = $3,
        current_state_at = $4::timestamptz
    WHERE id = $1
      AND state = $2
    RETURNING id, state
)
INSERT INTO event (task_id, state_from, state_to, t)
SELECT id, $2, state, $4::timestamptz
FROM moved
RETURNING task_id;
```

## Удалить задачу

В журнал дописывается событие с `state_to = 0` и прежним состоянием. Строка задачи удаляется, привязки тегов уходят каскадом, более ранние события этой `task_id` остаются. Повторное удаление не находит строку — `404`.

```sql
WITH gone AS (
    DELETE FROM task
    WHERE id = $1
    RETURNING id, state
)
INSERT INTO event (task_id, state_from, state_to, t)
SELECT id, state, 0, $2::timestamptz
FROM gone
RETURNING task_id;
```

## Метрики

Считаются по всему журналу, включая события уже удалённых задач. Для длительностей берётся первое по порядку `event.id` создание (`state_from = 0`, `state_to = 1`), первый вход в InProgress и первый вход в Done. Cycle Time — среднее число секунд от InProgress до Done. Lead Time — среднее от создания до Done. Нет таких задач — `0`. Throughput — число событий Done за 7 суток до `$1` включительно, повторный Done той же задачи тоже считается.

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
          AND t >= $1::timestamptz - interval '7 days'
          AND t <= $1::timestamptz
    ) AS throughput;
```

## Экспорт CSV

Только текущие задачи, без журнала и без метрик. Колонки те же, что у файла: `id`, `title`, `description`, `created_at`, `state`, `current_state_at`. Теги в эту выгрузку не входят.

```sql
SELECT id, title, description, created_at, state, current_state_at
FROM task
ORDER BY id;
```

## Дашборд

Три колонки — это те же строки `task`, разложенные по `state` (`1`, `2`, `3`). Карточка показывает заголовок, непустое описание и имена тегов. Цифры метрик берутся из запроса раздела «Метрики».

```sql
SELECT
    t.id,
    t.title,
    t.description,
    t.state,
    COALESCE(
        array_agg(g.name ORDER BY g.name) FILTER (WHERE g.id IS NOT NULL),
        '{}'
    ) AS tag_names
FROM task AS t
LEFT JOIN task_tag AS tt ON tt.task_id = t.id
LEFT JOIN tag AS g ON g.id = tt.tag_id
GROUP BY t.id
ORDER BY t.state, t.id;
```
