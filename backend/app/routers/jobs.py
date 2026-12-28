from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Job, JobRoot, Root, ScanError, User
from app.schemas import JobCreateRequest, JobOut, ScanErrorOut
from app.security import get_current_user, require_admin
from app.serializers import job_to_out

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def create_job(
    payload: JobCreateRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> JobOut:
    roots = db.query(Root).filter(Root.id.in_(payload.root_ids)).all()
    found_ids = {r.id for r in roots}
    missing = set(payload.root_ids) - found_ids
    if missing:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Unbekannte Root-IDs: {sorted(missing)}")
    disabled = [r.label for r in roots if not r.enabled]
    if disabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"Root(s) nicht aktiviert/validiert: {disabled}"
        )

    filters: dict[str, object] = {}
    if payload.media_types:
        filters["media_types"] = payload.media_types
    if payload.extensions:
        filters["extensions"] = payload.extensions
    if payload.min_size_bytes is not None:
        filters["min_size_bytes"] = payload.min_size_bytes
    if payload.name_threshold is not None:
        filters["name_threshold"] = payload.name_threshold
    if payload.candidate_limit_per_file is not None:
        filters["candidate_limit_per_file"] = payload.candidate_limit_per_file

    job = Job(
        profile=payload.profile,
        triggered_by_user_id=admin.id,
        state="queued",
        stage="discover",
        options_json=json.dumps(filters, ensure_ascii=False),
    )
    db.add(job)
    db.flush()
    for root in roots:
        db.add(JobRoot(job_id=job.id, root_id=root.id))
    db.commit()
    db.refresh(job)
    return job_to_out(db, job)


@router.get("", response_model=list[JobOut])
def list_jobs(
    limit: int = Query(default=20, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[JobOut]:
    jobs = (
        db.query(Job).order_by(Job.created_at.desc()).offset(offset).limit(limit).all()
    )
    return [job_to_out(db, j) for j in jobs]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job nicht gefunden")
    return job_to_out(db, job)


@router.post("/{job_id}/pause", response_model=JobOut)
def pause_job(job_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job nicht gefunden")
    if job.state != "running":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Nur laufende Jobs können pausiert werden")
    job.pause_requested = True
    job.state = "pausing"
    db.commit()
    db.refresh(job)
    return job_to_out(db, job)


@router.post("/{job_id}/resume", response_model=JobOut)
def resume_job(job_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job nicht gefunden")
    if job.state != "paused":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Nur pausierte Jobs können fortgesetzt werden")
    job.state = "queued"
    job.pause_requested = False
    db.commit()
    db.refresh(job)
    return job_to_out(db, job)


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job nicht gefunden")
    if job.state == "queued":
        job.state = "canceled"
        job.finished_at = datetime.now(timezone.utc)
    elif job.state in ("running", "pausing"):
        job.cancel_requested = True
        job.state = "canceling"
    else:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Job kann nicht abgebrochen werden")
    db.commit()
    db.refresh(job)
    return job_to_out(db, job)


@router.get("/{job_id}/errors", response_model=list[ScanErrorOut])
def job_errors(
    job_id: str,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[ScanErrorOut]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job nicht gefunden")
    errors = (
        db.query(ScanError)
        .filter(ScanError.job_id == job_id)
        .order_by(ScanError.created_at.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [ScanErrorOut.model_validate(e) for e in errors]
