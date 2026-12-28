from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import File, Group, GroupMember, MatchRecord, Review, Root, User
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if text and text[0] in FORMULA_PREFIXES:
        text = "'" + text
    return text


def _rows(db: Session, review_status: str | None, group_type: str | None):
    root_labels = {r.id: r.label for r in db.query(Root).all()}
    q = db.query(Group)
    if group_type:
        q = q.filter(Group.type == group_type)
    for group in q.all():
        review = (
            db.query(Review)
            .filter(Review.target_type == "group", Review.target_id == group.id)
            .first()
        )
        status = review.status if review else "open"
        if review_status and status != review_status:
            continue
        members = db.query(GroupMember).filter(GroupMember.group_id == group.id).all()
        for member in members:
            f = db.get(File, member.file_id)
            if f is None:
                continue
            yield {
                "group_id": group.id,
                "group_type": group.type,
                "review_status": status,
                "file_id": f.id,
                "root": root_labels.get(f.root_id, "?"),
                "relative_path": f.relative_path,
                "size_bytes": f.size_bytes,
                "media_type": f.media_type,
                "extension": f.extension,
                "full_hash": f.full_hash or "",
                "is_empty": f.is_empty,
                "state": f.state,
                "first_seen_at": f.first_seen_at.isoformat(),
                "last_seen_at": f.last_seen_at.isoformat(),
            }


def _evidence_summary(evidence_json: str) -> str:
    try:
        items = json.loads(evidence_json or "[]")
    except (TypeError, ValueError):
        return ""
    parts = []
    for item in items:
        value = item.get("value")
        parts.append(f"{item.get('type')}={value}" if value is not None else str(item.get("type")))
    return "; ".join(parts)


def _name_fuzzy_rows(db: Session, review_status: str | None, category: str | None):
    """Namens-Kandidatenpaare (method="name_fuzzy") für den Export — bewusst
    eigene Zeilenform (Paar statt Gruppenmitgliedschaft), da diese Treffer nie
    transitiv zu Gruppen vereinigt werden (docs/02 §3)."""
    root_labels = {r.id: r.label for r in db.query(Root).all()}
    q = db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy")
    if category:
        q = q.filter(MatchRecord.category == category)
    for m in q.all():
        review = (
            db.query(Review).filter(Review.target_type == "pair", Review.target_id == m.id).first()
        )
        status = review.status if review else "open"
        if review_status and status != review_status:
            continue
        left = db.get(File, m.left_file_id)
        right = db.get(File, m.right_file_id)
        if left is None or right is None:
            continue
        yield {
            "match_id": m.id,
            "category": m.category,
            "name_score": m.name_score,
            "review_status": status,
            "stale": m.stale,
            "evaluated_at": m.evaluated_at.isoformat(),
            "left_root": root_labels.get(left.root_id, "?"),
            "left_relative_path": left.relative_path,
            "left_size_bytes": left.size_bytes,
            "right_root": root_labels.get(right.root_id, "?"),
            "right_relative_path": right.relative_path,
            "right_size_bytes": right.size_bytes,
            "evidence": _evidence_summary(m.evidence_json),
            "conflicts": _evidence_summary(m.conflicts_json),
        }


def _rows(db: Session, review_status: str | None, group_type: str | None):
    root_labels = {r.id: r.label for r in db.query(Root).all()}
    q = db.query(Group)
    if group_type:
        q = q.filter(Group.type == group_type)
    for group in q.all():
        review = (
            db.query(Review)
            .filter(Review.target_type == "group", Review.target_id == group.id)
            .first()
        )
        status = review.status if review else "open"
        if review_status and status != review_status:
            continue
        members = db.query(GroupMember).filter(GroupMember.group_id == group.id).all()
        for member in members:
            f = db.get(File, member.file_id)
            if f is None:
                continue
            yield {
                "group_id": group.id,
                "group_type": group.type,
                "review_status": status,
                "file_id": f.id,
                "root": root_labels.get(f.root_id, "?"),
                "relative_path": f.relative_path,
                "size_bytes": f.size_bytes,
                "media_type": f.media_type,
                "extension": f.extension,
                "full_hash": f.full_hash or "",
                "is_empty": f.is_empty,
                "state": f.state,
                "first_seen_at": f.first_seen_at.isoformat(),
                "last_seen_at": f.last_seen_at.isoformat(),
            }


@router.get("/matches")
def export_matches(
    method: str | None = None,
    review_status: str | None = None,
    group_type: str | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> StreamingResponse:
    settings = get_settings()
    is_name_fuzzy = method == "name_fuzzy"
    if is_name_fuzzy:
        columns = [
            "match_id", "category", "name_score", "review_status", "stale", "evaluated_at",
            "left_root", "left_relative_path", "left_size_bytes",
            "right_root", "right_relative_path", "right_size_bytes", "evidence", "conflicts",
        ]
        filename = "mdi_name_candidates_export.csv"
    else:
        columns = [
            "group_id", "group_type", "review_status", "file_id", "root", "relative_path",
            "size_bytes", "media_type", "extension", "full_hash", "is_empty", "state",
            "first_seen_at", "last_seen_at",
        ]
        filename = "mdi_matches_export.csv"

    def generate():
        buf = io.StringIO()
        buf.write("﻿")  # BOM für Excel/UTF-8
        writer = csv.DictWriter(buf, fieldnames=columns, delimiter=settings.reports.csv_delimiter)
        header_meta = {
            "export_time_utc": datetime.now(timezone.utc).isoformat(),
            "filter_method": method or "full_hash (exakte Gruppen)",
            "filter_review_status": review_status or "alle",
            "filter_group_type": group_type or "alle",
            "filter_category": category or "alle",
        }
        buf.write(f"# {json.dumps(header_meta, ensure_ascii=False)}\n")
        writer.writeheader()
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        row_source = (
            _name_fuzzy_rows(db, review_status, category)
            if is_name_fuzzy
            else _rows(db, review_status, group_type)
        )
        for row in row_source:
            safe_row = {k: _csv_safe(v) for k, v in row.items()}
            writer.writerow(safe_row)
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    return StreamingResponse(
        generate(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
