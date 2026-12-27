from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import GroupMember, MatchRecord, Review, User
from app.models import Group as GroupModel
from app.schemas import ReviewOut, ReviewUpdate
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


@router.put("/{target_type}/{target_id}", response_model=ReviewOut)
def upsert_review(
    target_type: Literal["group", "pair"],
    target_id: str,
    payload: ReviewUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReviewOut:
    valid_file_ids: set[str] = set()
    if target_type == "group":
        group = db.get(GroupModel, target_id)
        if group is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Gruppe nicht gefunden")
        valid_file_ids = {
            m.file_id for m in db.query(GroupMember).filter(GroupMember.group_id == target_id).all()
        }
    else:
        match = db.get(MatchRecord, target_id)
        if match is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Treffer nicht gefunden")
        valid_file_ids = {match.left_file_id, match.right_file_id}

    invalid = set(payload.chosen_keep_file_ids) - valid_file_ids
    if invalid:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"chosen_keep_file_ids enthält dateifremde IDs: {sorted(invalid)}",
        )

    review = (
        db.query(Review)
        .filter(Review.target_type == target_type, Review.target_id == target_id)
        .first()
    )
    if review is None:
        review = Review(target_type=target_type, target_id=target_id)
        db.add(review)
    review.status = payload.status
    review.note = payload.note
    review.chosen_keep_file_ids_json = json.dumps(payload.chosen_keep_file_ids, ensure_ascii=False)
    review.reviewed_by_user_id = user.id
    db.commit()
    db.refresh(review)
    return ReviewOut(
        target_type=review.target_type,
        target_id=review.target_id,
        status=review.status,
        note=review.note,
        chosen_keep_file_ids=json.loads(review.chosen_keep_file_ids_json or "[]"),
        updated_at=review.updated_at,
    )
