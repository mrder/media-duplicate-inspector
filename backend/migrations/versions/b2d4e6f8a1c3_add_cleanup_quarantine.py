"""add cleanup_enabled to roots and quarantine_entries table

Revision ID: b2d4e6f8a1c3
Revises: f1a2b3c4d5e6
Create Date: 2026-12-29 10:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2d4e6f8a1c3'
down_revision: Union[str, None] = 'f1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('roots', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('cleanup_enabled', sa.Boolean(), nullable=False, server_default=sa.text('0'))
        )

    op.create_table(
        'quarantine_entries',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('file_id', sa.String(length=36), nullable=False),
        sa.Column('root_id', sa.String(length=36), nullable=False),
        sa.Column('group_id', sa.String(length=36), nullable=False),
        sa.Column('original_relative_path', sa.Text(), nullable=False),
        sa.Column('quarantine_path', sa.Text(), nullable=False),
        sa.Column('performed_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['file_id'], ['files.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['root_id'], ['roots.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('quarantine_entries')
    with op.batch_alter_table('roots', schema=None) as batch_op:
        batch_op.drop_column('cleanup_enabled')
