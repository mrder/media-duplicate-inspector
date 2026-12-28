"""add missing cascade delete indexes

Revision ID: e091a69b5777
Revises: 80c4b2cfed8d
Create Date: 2026-12-28 13:29:14.554378

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e091a69b5777'
down_revision: Union[str, None] = '80c4b2cfed8d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Beide Spalten waren bisher nur als *zweite* Spalte eines Unique-Index
    # abgedeckt (group_members: group_id+file_id: matches: left_file_id+...),
    # für ein Lookup/Kaskaden-Löschen nach dieser Spalte allein also nicht
    # nutzbar. Beim Entfernen einer Root mit vielen Dateien (DELETE CASCADE
    # über roots -> files -> group_members/matches) führte das pro gelöschter
    # Datei zu einem vollen Tabellenscan auf group_members bzw. matches —
    # bei einer großen Bibliothek praktisch nie fertig werdend.
    with op.batch_alter_table('group_members', schema=None) as batch_op:
        batch_op.create_index('ix_group_members_file_id', ['file_id'], unique=False)

    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.create_index('ix_matches_right_file_id', ['right_file_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.drop_index('ix_matches_right_file_id')

    with op.batch_alter_table('group_members', schema=None) as batch_op:
        batch_op.drop_index('ix_group_members_file_id')
