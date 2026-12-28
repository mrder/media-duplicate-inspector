"""add tmdb fields to media

Revision ID: 9715d620a279
Revises: ccc90ce7aecb
Create Date: 2026-12-28 17:30:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9715d620a279'
down_revision: Union[str, None] = 'ccc90ce7aecb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('media', schema=None) as batch_op:
        batch_op.add_column(sa.Column('tmdb_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('tmdb_title', sa.String(length=256), nullable=True))
        batch_op.add_column(sa.Column('tmdb_year', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('tmdb_confirmed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('tmdb_confirmed_by_user_id', sa.String(length=36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('media', schema=None) as batch_op:
        batch_op.drop_column('tmdb_confirmed_by_user_id')
        batch_op.drop_column('tmdb_confirmed_at')
        batch_op.drop_column('tmdb_year')
        batch_op.drop_column('tmdb_title')
        batch_op.drop_column('tmdb_id')
