from __future__ import annotations

import json
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.gpu_accel import detect_gpu_capability
from app.models import Setting, User
from app.schemas import GpuStatusOut
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

# key -> (min, max) für ganzzahlige Fuzzy-Namensabgleich-Schwellen (Slice 2).
# Admin-editierbar, damit andere Nutzer das nicht über die Config-Datei im
# Container anpassen müssen; wirkt erst auf den nächsten Scan (siehe
# app.scanner._effective_name_thresholds), bestehende Treffer bleiben
# unverändert stehen.
_INT_RANGES: dict[str, tuple[int, int]] = {
    "name_candidate_min_score": (0, 100),
    "name_strong_min_score": (0, 100),
    "name_match_top_k": (1, 50),
    "name_match_max_pairs": (100, 200_000),
    # 0 = Aufräumen deaktiviert, Jobs bleiben für immer stehen (Phase E:
    # app/maintenance.py).
    "job_retention_days": (0, 3650),
}

ALLOWED_KEYS = {"theme", "locale", *_INT_RANGES.keys()}
DEFAULTS: dict[str, Any] = {"theme": "dark", "locale": "de-DE"}


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


def _defaults_with_scan_thresholds() -> dict[str, Any]:
    scan = get_settings().scan
    return {
        **DEFAULTS,
        "name_candidate_min_score": scan.name_candidate_min_score,
        "name_strong_min_score": scan.name_strong_min_score,
        "name_match_top_k": scan.name_match_top_k,
        "name_match_max_pairs": scan.name_match_max_pairs,
        "job_retention_days": scan.job_retention_days,
    }


@router.get("")
def get_settings_values(db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> dict:
    stored = {s.key: json.loads(s.value_json) for s in db.query(Setting).filter(Setting.key.in_(ALLOWED_KEYS)).all()}
    return {**_defaults_with_scan_thresholds(), **stored}


@router.patch("")
def patch_settings(
    payload: SettingsUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> dict:
    invalid = set(payload.values) - ALLOWED_KEYS
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Unbekannte Einstellungen: {sorted(invalid)}")

    for key, value in payload.values.items():
        if key in _INT_RANGES:
            lo, hi = _INT_RANGES[key]
            if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail=f"{key} muss eine ganze Zahl zwischen {lo} und {hi} sein",
                )

    merged = {**get_settings_values(db=db, _user=_admin), **payload.values}
    if merged["name_strong_min_score"] < merged["name_candidate_min_score"]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="name_strong_min_score darf nicht kleiner als name_candidate_min_score sein",
        )

    for key, value in payload.values.items():
        row = db.get(Setting, key)
        if row is None:
            row = Setting(key=key, value_json=json.dumps(value))
            db.add(row)
        else:
            row.value_json = json.dumps(value)
    db.commit()
    return get_settings_values(db=db, _user=_admin)


@router.get("/gpu-status", response_model=GpuStatusOut)
def get_gpu_status(_user: User = Depends(get_current_user)) -> GpuStatusOut:
    """Ehrlicher Klartext-Status der optionalen GPU-Erkennung fürs
    Video-Fingerprinting (Nutzerwunsch 30.12.2026, app/gpu_accel.py) — nie
    stillschweigend GPU-Nutzung behaupten, die nicht läuft. Für alle
    angemeldeten Rollen lesbar, keine Mutation."""
    accel_mode = os.environ.get("MDI_GPU_ACCEL", "auto").strip().lower()
    cap = detect_gpu_capability(mode=accel_mode)
    return GpuStatusOut(
        accel_mode=accel_mode, available=cap.available, method=cap.method, detail=cap.detail
    )
