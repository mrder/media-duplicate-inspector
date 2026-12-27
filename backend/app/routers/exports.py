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
from app.models import File, Group, GroupMember, Review, Root, User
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


@router.get("/matches")
def export_matches(
    review_status: str | None = None,
    group_type: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> StreamingResponse:
    settings = get_settings()
    columns = [
        "group_id", "group_type", "review_status", "file_id", "root", "relative_path",
        "size_bytes", "media_type", "extension", "full_hash", "is_empty", "state",
        "first_seen_at", "last_seen_at",
    ]

    def generate():
        buf = io.StringIO()
        buf.write("﻿")  # BOM für Excel/UTF-8
        writer = csv.DictWriter(buf, fieldnames=columns, delimiter=settings.reports.csv_delimiter)
        header_meta = {
            "export_time_utc": datetime.now(timezone.utc).isoformat(),
            "filter_review_status": review_status or "alle",
            "filter_group_type": group_type or "alle",
        }
        buf.write(f"# {json.dumps(header_meta, ensure_ascii=False)}\n")
        writer.writeheader()
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        for row in _rows(db, review_status, group_type):
            safe_row = {k: _csv_safe(v) for k, v in row.items()}
            writer.writerow(safe_row)
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    return StreamingResponse(
        generate(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=mdi_matches_export.csv"},
    )
