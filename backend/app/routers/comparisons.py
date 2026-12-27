from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import File, MatchRecord, User
from app.schemas import ComparisonFileOut, ComparisonOut, ComparisonRequest
from app.security import get_current_user
from app.serializers import file_to_out

router = APIRouter(prefix="/api/v1/comparisons", tags=["comparisons"])


@router.post("", response_model=ComparisonOut)
def create_comparison(
    payload: ComparisonRequest, db: Session = Depends(get_db), _user: User = Depends(get_current_user)
) -> ComparisonOut:
    unique_ids = list(dict.fromkeys(payload.file_ids))
    files = db.query(File).filter(File.id.in_(unique_ids)).all()
    files_by_id = {f.id: f for f in files}
    missing = set(unique_ids) - set(files_by_id)
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unbekannte file_ids: {sorted(missing)}")

    reference_id = payload.reference_file_id or unique_ids[0]
    if reference_id not in files_by_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="reference_file_id nicht in file_ids enthalten")

    invalid_keep = set(payload.chosen_keep_file_ids) - set(unique_ids)
    if invalid_keep:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"chosen_keep_file_ids enthält dateifremde IDs: {sorted(invalid_keep)}"
        )

    matches = (
        db.query(MatchRecord)
        .filter(
            or_(
                MatchRecord.left_file_id == reference_id,
                MatchRecord.right_file_id == reference_id,
            )
        )
        .all()
    )
    match_by_other: dict[str, MatchRecord] = {}
    for m in matches:
        other = m.right_file_id if m.left_file_id == reference_id else m.left_file_id
        match_by_other[other] = m

    stale = False
    comparison_files: list[ComparisonFileOut] = []
    for file_id in unique_ids:
        f = files_by_id[file_id]
        is_ref = file_id == reference_id
        if f.full_hash is None or f.hash_input_signature != f.stat_signature:
            stale = True
        evidence: list[dict] = []
        if not is_ref:
            m = match_by_other.get(file_id)
            if m is not None:
                evidence = json.loads(m.evidence_json or "[]")
                if m.stale:
                    stale = True
            else:
                evidence = [{"type": "direct_pair", "relation": "unknown", "reason": "kein Treffer zur Referenz indiziert"}]
        comparison_files.append(
            ComparisonFileOut(file=file_to_out(db, f), is_reference=is_ref, evidence_vs_reference=evidence)
        )

    logical_total = sum(f.size_bytes for f in files_by_id.values())
    hypothetical_saving = None
    if payload.chosen_keep_file_ids:
        kept = set(payload.chosen_keep_file_ids)
        hypothetical_saving = sum(
            f.size_bytes for fid, f in files_by_id.items() if fid not in kept
        )

    return ComparisonOut(
        files=comparison_files,
        logical_total_bytes=logical_total,
        hypothetical_saving_bytes=hypothetical_saving,
        stale=stale,
    )
