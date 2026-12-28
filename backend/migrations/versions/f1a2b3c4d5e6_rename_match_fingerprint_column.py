"""rename name_match_fingerprint to match_input_signature

The column already stores a generic "signature of the inputs used for the
last evaluation of this pair" for change detection (see scanner.py's
_match_names). Phase D's fingerprint matching needs the exact same
mechanism, so the column is renamed to a method-neutral name instead of
adding a near-duplicate column.

Revision ID: f1a2b3c4d5e6
Revises: 9715d620a279
Create Date: 2026-12-28 18:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, None] = '9715d620a279'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.alter_column(
            'name_match_fingerprint',
            new_column_name='match_input_signature',
            existing_type=sa.String(length=512),
            existing_nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.alter_column(
            'match_input_signature',
            new_column_name='name_match_fingerprint',
            existing_type=sa.String(length=512),
            existing_nullable=True,
        )
