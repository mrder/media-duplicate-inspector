"""add schedules table

Revision ID: ccc90ce7aecb
Revises: a3f6c9d1e204
Create Date: 2026-12-28 16:20:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'ccc90ce7aecb'
down_revision: Union[str, None] = 'a3f6c9d1e204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('schedules',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('root_id', sa.String(length=36), nullable=False),
    sa.Column('profile', sa.String(length=32), nullable=False),
    sa.Column('time_of_day', sa.String(length=5), nullable=False),
    sa.Column('weekdays_json', sa.Text(), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('last_triggered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['root_id'], ['roots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )

    with op.batch_alter_table('jobs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('triggered_by_schedule_id', sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            'fk_jobs_triggered_by_schedule_id', 'schedules', ['triggered_by_schedule_id'], ['id'], ondelete='SET NULL'
        )


def downgrade() -> None:
    with op.batch_alter_table('jobs', schema=None) as batch_op:
        batch_op.drop_constraint('fk_jobs_triggered_by_schedule_id', type_='foreignkey')
        batch_op.drop_column('triggered_by_schedule_id')

    op.drop_table('schedules')
