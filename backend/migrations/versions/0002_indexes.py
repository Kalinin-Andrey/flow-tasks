"""Индексы под листинг, фильтр, последние Done и метрики.

Revision ID: 0002_indexes
Revises: 0001_base
Create Date: 2026-11-18
"""

from __future__ import annotations

from alembic import op

revision = "0002_indexes"
down_revision = "0001_base"
branch_labels = None
depends_on = None

_UPGRADE = (
    """
    CREATE INDEX task_state_id_idx ON task (state, id)
    """,
    """
    CREATE INDEX task_done_recent_idx
        ON task (current_state_at DESC, id DESC)
        WHERE state = 3
    """,
    """
    CREATE INDEX task_tag_tag_id_idx ON task_tag (tag_id, task_id)
    """,
    """
    CREATE INDEX event_state_task_idx
        ON event (state_to, task_id, id)
        INCLUDE (t, state_from)
    """,
    """
    CREATE INDEX event_done_t_idx ON event (t) WHERE state_to = 3
    """,
)

_DOWNGRADE = (
    "DROP INDEX IF EXISTS event_done_t_idx",
    "DROP INDEX IF EXISTS event_state_task_idx",
    "DROP INDEX IF EXISTS task_tag_tag_id_idx",
    "DROP INDEX IF EXISTS task_done_recent_idx",
    "DROP INDEX IF EXISTS task_state_id_idx",
)


def upgrade() -> None:
    for statement in _UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in _DOWNGRADE:
        op.execute(statement)
