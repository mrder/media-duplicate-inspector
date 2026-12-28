from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Job, User
from app.schemas import HealthOut
from app.security import require_admin
from app.version import APP_BUILD, APP_VERSION, RELEASE_DATE

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    # setup_complete ist bewusst unauthentifiziert sichtbar: das Frontend muss vor dem
    # Login wissen, ob der Erstadmin-Setup-Bildschirm oder der Login-Bildschirm zu zeigen
    # ist. Es werden keine Pfade, Secrets oder Benutzerdaten preisgegeben.
    setup_complete = db.query(User).count() > 0
    return HealthOut(
        status="ok" if db_ok else "degraded",
        detail={
            "database": db_ok,
            "setup_complete": setup_complete,
            "version": APP_VERSION,
            "build": APP_BUILD,
            "release_date": RELEASE_DATE,
        },
    )


@router.get("/health/detailed", response_model=HealthOut)
def health_detailed(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> HealthOut:
    setup_done = db.query(User).count() > 0
    running_job = db.query(Job).filter(Job.state == "running").first()
    return HealthOut(
        status="ok",
        detail={
            "setup_complete": setup_done,
            "worker_active_job_id": running_job.id if running_job else None,
        },
    )
