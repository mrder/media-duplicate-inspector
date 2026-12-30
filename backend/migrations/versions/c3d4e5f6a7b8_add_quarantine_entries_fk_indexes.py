"""add missing fk indexes on quarantine_entries

Revision ID: c3d4e5f6a7b8
Revises: b2d4e6f8a1c3
Create Date: 2026-12-30 00:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'b2d4e6f8a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # file_id/root_id/group_id tragen alle ondelete="CASCADE", waren aber ohne
    # eigenen Index -- kaskadierendes Löschen einer Root/Datei/Gruppe hätte pro
    # gelöschter Zeile einen vollen Tabellenscan auf quarantine_entries
    # ausgelöst (dieselbe Fehlerklasse wie zuvor bei group_members/matches,
    # siehe e091a69b5777).
    with op.batch_alter_table('quarantine_entries', schema=None) as batch_op:
        batch_op.create_index('ix_quarantine_entries_file_id', ['file_id'], unique=False)
        batch_op.create_index('ix_quarantine_entries_root_id', ['root_id'], unique=False)
        batch_op.create_index('ix_quarantine_entries_group_id', ['group_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('quarantine_entries', schema=None) as batch_op:
        batch_op.drop_index('ix_quarantine_entries_group_id')
        batch_op.drop_index('ix_quarantine_entries_root_id')
        batch_op.drop_index('ix_quarantine_entries_file_id')
