"""V1.1 schema sync — indexes present on freshly bootstrapped DBs.

Databases created before Alembic `0000_baseline_schema` (the V1.0 operational DB and its test DB)
lack two baseline indexes that are declared in `0000_baseline_schema.py` / ORM metadata. This
idempotent revision brings them to full parity with a DB bootstrapped from scratch.

Revision ID: 0003_v11_schema_sync
Revises: 0002_backfill_v31
Create Date: 2026-12-26
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_v11_schema_sync"
down_revision: Union[str, None] = "0002_backfill_v31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def sql(stmt: str) -> None:
    op.execute(sa.text(stmt))


def upgrade() -> None:
    # Idempotent: no-op if already created by `0000_baseline_schema` on a fresh DB.
    sql("CREATE INDEX IF NOT EXISTS ix_data_runs_status ON data_runs (status)")
    sql("CREATE INDEX IF NOT EXISTS ix_shortlist_items_shortlist_id ON shortlist_items (shortlist_id)")


def downgrade() -> None:
    sql("DROP INDEX IF EXISTS ix_shortlist_items_shortlist_id")
    sql("DROP INDEX IF EXISTS ix_data_runs_status")
