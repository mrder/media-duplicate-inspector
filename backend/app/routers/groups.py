from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.cleanup import CleanupError, GroupNotFoundError, execute_quarantine_move, plan_quarantine_move
from app.db import get_db
from app.models import File, Group, GroupMember, MatchRecord, Review, User
from app.schemas import (
    FileOut,
    GroupDetailOut,
    GroupMemberOut,
    GroupOut,
    GroupsPage,
    PageMeta,
    QuarantinePlanItemOut,
    QuarantinePlanOut,
    QuarantineResultItemOut,
    QuarantineResultOut,
    ReviewOut,
)
from app.security import get_current_user, require_admin
from app.serializers import file_to_out, match_to_out

router = APIRouter(prefix="/api/v1/groups", tags=["groups"])


def _review_for(db: Session, target_type: str, target_id: str) -> Review | None:
    return (
        db.query(Review)
        .filter(Review.target_type == target_type, Review.target_id == target_id)
        .first()
    )


def _group_logical_bytes(db: Session, group_id: str) -> int:
    total = (
        db.query(func.coalesce(func.sum(File.size_bytes), 0))
        .join(GroupMember, GroupMember.file_id == File.id)
        .filter(GroupMember.group_id == group_id)
        .scalar()
    )
    return int(total or 0)


def _group_to_out(db: Session, group: Group) -> GroupOut:
    member_count = (
        db.query(func.count(GroupMember.id)).filter(GroupMember.group_id == group.id).scalar()
    )
    review = _review_for(db, "group", group.id)
    return GroupOut(
        id=group.id,
        type=group.type,
        stable_key=group.stable_key,
        representative_file_id=group.representative_file_id,
        member_count=int(member_count or 0),
        logical_total_bytes=_group_logical_bytes(db, group.id),
        review_status=review.status if review else "open",
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


@router.get("", response_model=GroupsPage)
def list_groups(
    group_type: str | None = None,
    review_status: str | None = None,
    min_total_bytes: int | None = Query(default=None, ge=0),
    sort: Literal["total_bytes", "member_count", "updated_at"] = "total_bytes",
    sort_direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=20, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> GroupsPage:
    q = db.query(Group)
    if group_type:
        q = q.filter(Group.type == group_type)
    all_groups = q.all()

    enriched = [_group_to_out(db, g) for g in all_groups]
    if review_status:
        enriched = [g for g in enriched if g.review_status == review_status]
    if min_total_bytes is not None:
        enriched = [g for g in enriched if g.logical_total_bytes >= min_total_bytes]

    reverse = sort_direction == "desc"
    if sort == "total_bytes":
        enriched.sort(key=lambda g: g.logical_total_bytes, reverse=reverse)
    elif sort == "member_count":
        enriched.sort(key=lambda g: g.member_count, reverse=reverse)
    else:
        enriched.sort(key=lambda g: g.updated_at, reverse=reverse)

    total = len(enriched)
    page_items = enriched[offset : offset + limit]
    return GroupsPage(items=page_items, page=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/{group_id}", response_model=GroupDetailOut)
def get_group(group_id: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> GroupDetailOut:
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Gruppe nicht gefunden")
    members = db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
    file_ids = [m.file_id for m in members]
    files_by_id = {f.id: f for f in db.query(File).filter(File.id.in_(file_ids)).all()}
    matches = (
        db.query(MatchRecord)
        .filter(MatchRecord.left_file_id.in_(file_ids), MatchRecord.right_file_id.in_(file_ids))
        .all()
    )
    review = _review_for(db, "group", group_id)
    base = _group_to_out(db, group)
    return GroupDetailOut(
        **base.model_dump(),
        members=[
            GroupMemberOut(file=file_to_out(db, files_by_id[m.file_id]), role=m.role)
            for m in members
            if m.file_id in files_by_id
        ],
        matches=[match_to_out(db, m) for m in matches],
        review=ReviewOut(
            target_type="group",
            target_id=group_id,
            status=review.status,
            note=review.note,
            chosen_keep_file_ids=json.loads(review.chosen_keep_file_ids_json or "[]"),
            updated_at=review.updated_at,
        )
        if review
        else None,
    )


@router.get("/{group_id}/members", response_model=list[FileOut])
def group_members(
    group_id: str,
    sort: Literal["name", "size"] = "size",
    sort_direction: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[FileOut]:
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Gruppe nicht gefunden")
    q = (
        db.query(File)
        .join(GroupMember, GroupMember.file_id == File.id)
        .filter(GroupMember.group_id == group_id)
    )
    sort_col = File.relative_path if sort == "name" else File.size_bytes
    order = sort_col.asc() if sort_direction == "asc" else sort_col.desc()
    rows = q.order_by(order, File.id.asc()).offset(offset).limit(limit).all()
    return [file_to_out(db, f) for f in rows]


@router.get("/{group_id}/quarantine-plan", response_model=QuarantinePlanOut)
def get_quarantine_plan(
    group_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> QuarantinePlanOut:
    """Zeigt, welche Dateien bei einer Bestätigung verschoben würden, wohin —
    ohne etwas zu verändern. Für den Bestätigungsdialog im Frontend."""
    try:
        items = plan_quarantine_move(db, group_id)
    except GroupNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CleanupError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return QuarantinePlanOut(
        group_id=group_id,
        items=[
            QuarantinePlanItemOut(
                file_id=i.file_id, relative_path=i.relative_path, quarantine_path=i.quarantine_path
            )
            for i in items
        ],
    )


@router.post("/{group_id}/quarantine", response_model=QuarantineResultOut)
def quarantine_group(
    group_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> QuarantineResultOut:
    """Verschiebt die nicht behaltenen aktiven Mitglieder dieser Exakt-Duplikat-
    Gruppe ins konfigurierte Quarantäneverzeichnis (siehe AGENTS.md Abschnitt 2,
    "Eng gefasste Ausnahme"). Löscht nie etwas, admin-only, jede Datei einzeln
    protokolliert; ein Fehler bei einer Datei blockiert die übrigen nicht."""
    try:
        results = execute_quarantine_move(db, group_id, admin.id)
    except GroupNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CleanupError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return QuarantineResultOut(
        group_id=group_id,
        items=[QuarantineResultItemOut(**r) for r in results],
    )
