from __future__ import annotations

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.models import User
from app.schemas import CleanupStatusOut
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/cleanup", tags=["cleanup"])


@router.get("/status", response_model=CleanupStatusOut)
def get_cleanup_status(_user: User = Depends(get_current_user)) -> CleanupStatusOut:
    """Globaler Status der Aufräumfunktion, für den Hinweistext im Frontend
    ("erst MDI_QUARANTINE_DIR setzen"). Für alle angemeldeten Rollen lesbar —
    kein Secret, nur ob/wohin konfiguriert."""
    quarantine_dir = get_settings().quarantine_dir
    return CleanupStatusOut(
        enabled=quarantine_dir is not None, quarantine_dir=str(quarantine_dir) if quarantine_dir else None
    )
