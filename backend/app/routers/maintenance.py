from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.maintenance import LAST_VACUUM_KEY, effective_job_retention_days, run_maintenance
from app.models import Setting, User
from app.schemas import MaintenanceRunOut, MaintenanceStatusOut
from app.security import require_admin

router = APIRouter(prefix="/api/v1/maintenance", tags=["maintenance"])


def _last_vacuum_at(db: Session) -> datetime | None:
    row = db.get(Setting, LAST_VACUUM_KEY)
    if row is None:
        return None
    try:
        return datetime.fromisoformat(json.loads(row.value_json))
    except (TypeError, ValueError):
        return None


@router.get("/status", response_model=MaintenanceStatusOut)
def get_maintenance_status(
    db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> MaintenanceStatusOut:
    return MaintenanceStatusOut(
        job_retention_days=effective_job_retention_days(db),
        last_vacuum_at=_last_vacuum_at(db),
    )


@router.post("/run", response_model=MaintenanceRunOut)
def trigger_maintenance(_admin: User = Depends(require_admin)) -> MaintenanceRunOut:
    """Sofortiger, manueller Wartungslauf (sonst läuft das automatisch alle
    `maintenance_interval_hours`, siehe app.main/app.maintenance) — admin-only,
    damit Nutzer das nicht abwarten müssen, z.B. direkt nach einer Änderung
    der Aufbewahrungsfrist."""
    return MaintenanceRunOut(**run_maintenance())
