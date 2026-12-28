from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import MatchRecord, User
from app.schemas import PageMeta
from app.security import get_current_user
from app.serializers import build_file_summaries, match_to_out

router = APIRouter(prefix="/api/v1/matches", tags=["matches"])

SORT_FIELDS = {
    "evaluated_at": MatchRecord.evaluated_at,
    # Namensähnlichkeit (0-100, nur für method="name_fuzzy" gesetzt) — rein zur
    # Übersicht/Priorisierung durch den Nutzer, kein automatisches Kriterium
    # (AGENTS.md: "Ähnliche Namen niemals als Beweis deklarieren").
    "name_score": MatchRecord.name_score,
}


@router.get("", response_model=dict)
def list_matches(
    file_id: str | None = None,
    category: str | None = None,
    method: str | None = None,
    sort: Literal["evaluated_at", "name_score"] = "evaluated_at",
    sort_direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    q = db.query(MatchRecord)
    if file_id:
        q = q.filter(or_(MatchRecord.left_file_id == file_id, MatchRecord.right_file_id == file_id))
    if category:
        q = q.filter(MatchRecord.category == category)
    if method:
        q = q.filter(MatchRecord.method == method)
    total = q.count()
    sort_col = SORT_FIELDS[sort]
    order = sort_col.asc() if sort_direction == "asc" else sort_col.desc()
    rows = q.order_by(order, MatchRecord.id.asc()).offset(offset).limit(limit).all()
    file_ids = list({m.left_file_id for m in rows} | {m.right_file_id for m in rows})
    summaries = build_file_summaries(db, file_ids)
    return {
        "items": [match_to_out(db, m, summaries).model_dump() for m in rows],
        "page": PageMeta(total=total, limit=limit, offset=offset).model_dump(),
    }
