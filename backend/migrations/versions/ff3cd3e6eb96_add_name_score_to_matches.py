"""add name_score to matches

Revision ID: ff3cd3e6eb96
Revises: 30191dd68173
Create Date: 2026-12-28 10:55:00.000000

"""
from __future__ import annotations

import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'ff3cd3e6eb96'
down_revision: Union[str, None] = '30191dd68173'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.add_column(sa.Column('name_score', sa.Integer(), nullable=True))

    # Bestandsdaten (bereits vor diesem Update gelaufene Scans) nachtragen: der Wert
    # steckt für method="name_fuzzy"-Zeilen bereits in evidence_json, hier nur in die
    # neue, sortierbare Spalte kopiert — evidence_json bleibt unverändert die Quelle.
    conn = op.get_bind()
    matches = sa.table(
        'matches',
        sa.column('id', sa.String),
        sa.column('method', sa.String),
        sa.column('evidence_json', sa.Text),
        sa.column('name_score', sa.Integer),
    )
    rows = conn.execute(
        sa.select(matches.c.id, matches.c.evidence_json).where(matches.c.method == 'name_fuzzy')
    ).fetchall()
    for row_id, evidence_json in rows:
        try:
            evidence = json.loads(evidence_json or "[]")
        except (TypeError, ValueError):
            continue
        score = next((e.get("value") for e in evidence if e.get("type") == "name_score"), None)
        if isinstance(score, int):
            conn.execute(matches.update().where(matches.c.id == row_id).values(name_score=score))


def downgrade() -> None:
    with op.batch_alter_table('matches', schema=None) as batch_op:
        batch_op.drop_column('name_score')
