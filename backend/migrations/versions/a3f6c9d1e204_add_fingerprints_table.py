"""add fingerprints table

Revision ID: a3f6c9d1e204
Revises: e091a69b5777
Create Date: 2026-12-28 15:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3f6c9d1e204'
down_revision: Union[str, None] = 'e091a69b5777'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('fingerprints',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('file_id', sa.String(length=36), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('phash_hex', sa.String(length=16), nullable=True),
    sa.Column('frame_hashes_json', sa.Text(), nullable=True),
    sa.Column('sampled_frame_count', sa.Integer(), nullable=True),
    sa.Column('sampled_duration_ms', sa.Integer(), nullable=True),
    sa.Column('chroma_raw_json', sa.Text(), nullable=True),
    sa.Column('chroma_duration_s', sa.Float(), nullable=True),
    sa.Column('algorithm_version', sa.String(length=16), nullable=False),
    sa.Column('input_signature', sa.String(length=128), nullable=False),
    sa.Column('extracted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['file_id'], ['files.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('file_id')
    )


def downgrade() -> None:
    op.drop_table('fingerprints')
