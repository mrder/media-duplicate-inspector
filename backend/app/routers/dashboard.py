from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import File, Group, Job, Review, Root, User
from app.schemas import DashboardOut
from app.security import get_current_user
from app.serializers import estimated_open_duplicate_saving_bytes, job_to_out, root_to_out

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> DashboardOut:
    setup_complete = db.query(User).count() > 0
    indexed_files = db.query(func.count(File.id)).filter(File.state == "active").scalar() or 0
    logical_bytes = (
        db.query(func.coalesce(func.sum(File.size_bytes), 0)).filter(File.state == "active").scalar() or 0
    )
    empty_files = (
        db.query(func.count(File.id)).filter(File.state == "active", File.is_empty.is_(True)).scalar() or 0
    )
    exact_groups = db.query(func.count(Group.id)).filter(Group.type == "exact_duplicate").scalar() or 0
    open_reviews = db.query(func.count(Review.id)).filter(Review.status == "open").scalar() or 0
    estimated_saving_bytes = estimated_open_duplicate_saving_bytes(db)
    last_job = (
        db.query(Job)
        .filter(Job.state.in_(["completed", "completed_with_errors"]))
        .order_by(Job.finished_at.desc())
        .first()
    )
    active_job = (
        db.query(Job)
        .filter(Job.state.in_(["queued", "running", "pausing", "canceling"]))
        .order_by(Job.created_at.desc())
        .first()
    )
    roots = db.query(Root).order_by(Root.created_at.asc()).all()

    return DashboardOut(
        setup_complete=setup_complete,
        indexed_files=int(indexed_files),
        logical_bytes=int(logical_bytes),
        empty_files=int(empty_files),
        exact_duplicate_groups=int(exact_groups),
        open_reviews=int(open_reviews),
        estimated_saving_bytes=int(estimated_saving_bytes),
        last_completed_job_at=last_job.finished_at if last_job else None,
        active_job=job_to_out(db, active_job) if active_job else None,
        root_status=[root_to_out(r) for r in roots],
    )
