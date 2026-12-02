"""Базовая схема FlowTasks: задачи, журнал, теги.

Revision ID: 0001_base
Revises:
Create Date: 2026-11-18
"""

from __future__ import annotations

from alembic import op

revision = "0001_base"
down_revision = None
branch_labels = None
depends_on = None

_UPGRADE = (
    """
    CREATE TABLE state (
        id smallint PRIMARY KEY,
        name text NOT NULL UNIQUE
    )
    """,
    """
    INSERT INTO state (id, name) VALUES
        (1, 'Backlog'),
        (2, 'InProgress'),
        (3, 'Done')
    """,
    """
    CREATE TABLE task (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        title text NOT NULL CHECK (title = btrim(title) AND title <> ''),
        description text NOT NULL DEFAULT '' CHECK (description = btrim(description)),
        created_at timestamptz NOT NULL,
        state smallint NOT NULL REFERENCES state (id),
        current_state_at timestamptz NOT NULL
    )
    """,
    """
    CREATE TABLE event (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        task_id bigint NOT NULL,
        state_from smallint NOT NULL CHECK (state_from IN (0, 1, 2, 3)),
        state_to smallint NOT NULL CHECK (state_to IN (0, 1, 2, 3)),
        t timestamptz NOT NULL
    )
    """,
    """
    CREATE TABLE tag (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name text NOT NULL UNIQUE CHECK (name = btrim(name) AND name <> '')
    )
    """,
    """
    CREATE TABLE task_tag (
        task_id bigint NOT NULL REFERENCES task (id) ON DELETE CASCADE,
        tag_id bigint NOT NULL REFERENCES tag (id) ON DELETE RESTRICT,
        PRIMARY KEY (task_id, tag_id)
    )
    """,
)

_DOWNGRADE = (
    "DROP TABLE IF EXISTS task_tag",
    "DROP TABLE IF EXISTS event",
    "DROP TABLE IF EXISTS task",
    "DROP TABLE IF EXISTS tag",
    "DROP TABLE IF EXISTS state",
)


def upgrade() -> None:
    for statement in _UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in _DOWNGRADE:
        op.execute(statement)
