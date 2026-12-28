from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import File, MatchRecord, Media, User
from app.quality_rules import PROFILES, QualityEntry, evaluate_profile, list_profiles
from app.schemas import (
    ComparisonFileOut,
    ComparisonOut,
    ComparisonRequest,
    CriterionResultOut,
    QualityProfileOut,
)
from app.security import get_current_user
from app.serializers import file_to_out

router = APIRouter(prefix="/api/v1/comparisons", tags=["comparisons"])


@router.get("/quality-profiles", response_model=list[QualityProfileOut])
def get_quality_profiles(_user: User = Depends(get_current_user)) -> list[QualityProfileOut]:
    return [QualityProfileOut(id=p.id, label=p.label, description=p.description) for p in list_profiles()]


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

    if payload.quality_profile not in PROFILES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"Unbekanntes quality_profile: {payload.quality_profile}"
        )

    media_by_file_id = {
        m.file_id: m for m in db.query(Media).filter(Media.file_id.in_(unique_ids)).all()
    }
    quality_results = evaluate_profile(
        payload.quality_profile,
        [
            QualityEntry(file_id=fid, size_bytes=files_by_id[fid].size_bytes, media=media_by_file_id.get(fid))
            for fid in unique_ids
        ],
    )
    quality_results_by_file_id = dict(zip(unique_ids, quality_results))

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
        match_category: str | None = None
        match_conflicts: list[dict] = []
        match_evaluated_at = None
        match_stale = False
        if not is_ref:
            m = match_by_other.get(file_id)
            if m is not None:
                evidence = json.loads(m.evidence_json or "[]")
                match_category = m.category
                match_conflicts = json.loads(m.conflicts_json or "[]")
                match_evaluated_at = m.evaluated_at
                match_stale = m.stale
                if m.stale:
                    stale = True
            else:
                evidence = [{"type": "direct_pair", "relation": "unknown", "reason": "kein Treffer zur Referenz indiziert"}]
        comparison_files.append(
            ComparisonFileOut(
                file=file_to_out(db, f),
                is_reference=is_ref,
                evidence_vs_reference=evidence,
                match_category=match_category,
                match_conflicts=match_conflicts,
                match_evaluated_at=match_evaluated_at,
                match_stale=match_stale,
                quality_results=[CriterionResultOut(**vars(r)) for r in quality_results_by_file_id[file_id]],
            )
        )

    logical_total = sum(f.size_bytes for f in files_by_id.values())
    hypothetical_saving = None
    if payload.chosen_keep_file_ids:
        kept_ids = set(payload.chosen_keep_file_ids)
        # Hardlinks belegen keinen zusätzlichen Speicherplatz (docs/02 §5): eine
        # verworfene Datei spart nur dann wirklich Bytes, wenn ihr Inode nicht
        # über eine behaltene Datei weiterlebt und sein Speicherplatz nicht schon
        # über eine andere verworfene Datei mit demselben Inode gezählt wurde.
        kept_inodes = {
            (f.dev, f.inode)
            for fid, f in files_by_id.items()
            if fid in kept_ids and f.inode is not None and f.dev is not None
        }
        seen_inodes: set[tuple[int, int]] = set()
        hypothetical_saving = 0
        for fid, f in files_by_id.items():
            if fid in kept_ids:
                continue
            inode_key = (f.dev, f.inode) if f.inode is not None and f.dev is not None else None
            if inode_key is not None:
                if inode_key in kept_inodes or inode_key in seen_inodes:
                    continue
                seen_inodes.add(inode_key)
            hypothetical_saving += f.size_bytes

    return ComparisonOut(
        files=comparison_files,
        logical_total_bytes=logical_total,
        hypothetical_saving_bytes=hypothetical_saving,
        stale=stale,
        quality_profile=payload.quality_profile,
    )
