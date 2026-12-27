from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Setting, User
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

ALLOWED_KEYS = {"theme", "locale"}
DEFAULTS = {"theme": "dark", "locale": "de-DE"}


class SettingsUpdate(BaseModel):
    values: dict[str, str]


@router.get("")
def get_settings_values(db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> dict:
    stored = {s.key: json.loads(s.value_json) for s in db.query(Setting).filter(Setting.key.in_(ALLOWED_KEYS)).all()}
    return {**DEFAULTS, **stored}


@router.patch("")
def patch_settings(
    payload: SettingsUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> dict:
    invalid = set(payload.values) - ALLOWED_KEYS
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Unbekannte Einstellungen: {sorted(invalid)}")
    for key, value in payload.values.items():
        row = db.get(Setting, key)
        if row is None:
            row = Setting(key=key, value_json=json.dumps(value))
            db.add(row)
        else:
            row.value_json = json.dumps(value)
    db.commit()
    return get_settings_values(db=db, _user=_admin)
