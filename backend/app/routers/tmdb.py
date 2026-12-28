from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import File, Media, Setting, User
from app.schemas import TmdbCandidateOut, TmdbConfirmRequest, TmdbSettingsOut, TmdbSettingsUpdate
from app.security import require_admin
from app.tmdb_client import TmdbError, search_movies

router = APIRouter(prefix="/api/v1/tmdb", tags=["tmdb"])

_ENABLED_KEY = "tmdb_enabled"
_API_KEY_KEY = "tmdb_api_key"


def _get_setting(db: Session, key: str) -> object | None:
    row = db.get(Setting, key)
    return json.loads(row.value_json) if row is not None else None


def _set_setting(db: Session, key: str, value: object) -> None:
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value_json=json.dumps(value))
        db.add(row)
    else:
        row.value_json = json.dumps(value)


@router.get("/settings", response_model=TmdbSettingsOut)
def get_tmdb_settings(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> TmdbSettingsOut:
    enabled = bool(_get_setting(db, _ENABLED_KEY) or False)
    api_key = _get_setting(db, _API_KEY_KEY)
    return TmdbSettingsOut(enabled=enabled, has_api_key=bool(api_key))


@router.put("/settings", response_model=TmdbSettingsOut)
def update_tmdb_settings(
    payload: TmdbSettingsUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> TmdbSettingsOut:
    _set_setting(db, _ENABLED_KEY, payload.enabled)
    if payload.api_key is not None:
        _set_setting(db, _API_KEY_KEY, payload.api_key)
    db.commit()
    api_key = _get_setting(db, _API_KEY_KEY)
    return TmdbSettingsOut(enabled=payload.enabled, has_api_key=bool(api_key))


def _require_enabled_and_key(db: Session) -> str:
    enabled = bool(_get_setting(db, _ENABLED_KEY) or False)
    if not enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="TMDb-Anbindung ist deaktiviert — in den Einstellungen aktivieren.")
    api_key = _get_setting(db, _API_KEY_KEY)
    if not api_key:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Kein TMDb-API-Schlüssel hinterlegt.")
    return str(api_key)


@router.get("/search", response_model=list[TmdbCandidateOut])
def search_tmdb(
    query: str = Query(min_length=1, max_length=256),
    year: int | None = Query(default=None, ge=1870, le=2200),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[TmdbCandidateOut]:
    api_key = _require_enabled_and_key(db)
    try:
        results = search_movies(api_key, query, year)
    except TmdbError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return [
        TmdbCandidateOut(tmdb_id=c.tmdb_id, title=c.title, year=c.year, overview=c.overview) for c in results
    ]


def _get_media_for_file(db: Session, file_id: str) -> Media:
    f = db.get(File, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Datei nicht gefunden")
    media = db.query(Media).filter(Media.file_id == file_id).first()
    if media is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Keine Metadaten für diese Datei vorhanden")
    return media


@router.post("/files/{file_id}/confirm")
def confirm_tmdb_match(
    file_id: str,
    payload: TmdbConfirmRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    media = _get_media_for_file(db, file_id)
    media.tmdb_id = payload.tmdb_id
    media.tmdb_title = payload.title
    media.tmdb_year = payload.year
    media.tmdb_confirmed_at = datetime.now(timezone.utc)
    media.tmdb_confirmed_by_user_id = admin.id
    db.commit()
    return {"ok": True}


@router.delete("/files/{file_id}/match", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def clear_tmdb_match(file_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> None:
    media = _get_media_for_file(db, file_id)
    media.tmdb_id = None
    media.tmdb_title = None
    media.tmdb_year = None
    media.tmdb_confirmed_at = None
    media.tmdb_confirmed_by_user_id = None
    db.commit()
