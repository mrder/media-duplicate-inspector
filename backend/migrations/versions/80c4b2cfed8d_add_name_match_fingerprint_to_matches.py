"""add name_match_fingerprint to matches

Revision ID: 80c4b2cfed8d
Revises: ff3cd3e6eb96
Create Date: 2026-12-28 11:30:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '80c4b2cfed8d'
down_revision: Union[str, None] = 'ff3cd3e6eb96'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.add_column(sa.Column('name_match_fingerprint', sa.String(length=512), nullable=True))
    # Bestandsdaten bleiben bewusst NULL: der nächste Scan erkennt das als
    # "noch nie bewertet" und berechnet den Fingerabdruck beim ersten
    # Durchlauf nach dem Update frisch (kein falsches "stale", kein Datenverlust).


def downgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.drop_column('name_match_fingerprint')
