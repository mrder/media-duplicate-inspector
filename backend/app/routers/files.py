from __future__ import annotations

from typing import Literal

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import File, Media, Root, User
from app.schemas import FileOut, FilesPage, PageMeta
from app.security import get_current_user
from app.serializers import file_to_out
from app.thumbnails import (
    THUMBNAIL_LARGE_DIM,
    THUMBNAIL_MAX_DIM,
    ThumbnailError,
    render_image_thumbnail,
    render_video_frame,
)

router = APIRouter(prefix="/api/v1/files", tags=["files"])

SORT_FIELDS = {
    "name": File.relative_path,
    "size": File.size_bytes,
    "last_seen": File.last_seen_at,
    "duration": Media.duration_ms,
    "modified": File.mtime_ns,
}


@router.get("", response_model=FilesPage)
def list_files(
    root_id: str | None = None,
    media_type: str | None = None,
    state: str | None = None,
    search: str | None = None,
    min_size_bytes: int | None = Query(default=None, ge=0),
    max_size_bytes: int | None = Query(default=None, ge=0),
    has_full_hash: bool | None = None,
    is_empty: bool | None = None,
    min_duration_ms: int | None = Query(default=None, ge=0),
    max_duration_ms: int | None = Query(default=None, ge=0),
    sort: Literal["name", "size", "last_seen", "duration", "modified"] = "name",
    sort_direction: Literal["asc", "desc"] = "asc",
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> FilesPage:
    q = db.query(File).outerjoin(Media, Media.file_id == File.id)
    if root_id:
        q = q.filter(File.root_id == root_id)
    if media_type:
        q = q.filter(File.media_type == media_type)
    if state:
        q = q.filter(File.state == state)
    if search:
        like = f"%{search}%"
        q = q.filter(or_(File.relative_path.ilike(like), File.extension.ilike(like)))
    if min_size_bytes is not None:
        q = q.filter(File.size_bytes >= min_size_bytes)
    if max_size_bytes is not None:
        q = q.filter(File.size_bytes <= max_size_bytes)
    if has_full_hash is not None:
        q = q.filter(File.full_hash.isnot(None) if has_full_hash else File.full_hash.is_(None))
    if is_empty is not None:
        q = q.filter(File.is_empty.is_(is_empty))
    if min_duration_ms is not None:
        q = q.filter(Media.duration_ms >= min_duration_ms)
    if max_duration_ms is not None:
        q = q.filter(Media.duration_ms <= max_duration_ms)

    total = q.count()
    sort_col = SORT_FIELDS[sort]
    order = sort_col.asc() if sort_direction == "asc" else sort_col.desc()
    rows = q.order_by(order, File.id.asc()).offset(offset).limit(limit).all()

    root_labels = {r.id: r.label for r in db.query(Root).all()}
    media_by_file = {
        m.file_id: m
        for m in db.query(Media).filter(Media.file_id.in_([f.id for f in rows])).all()
    }
    items = [
        file_to_out(db, f, root_labels.get(f.root_id, "?"), media_by_file.get(f.id))
        for f in rows
    ]
    return FilesPage(items=items, page=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/{file_id}", response_model=FileOut)
def get_file(file_id: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> FileOut:
    f = db.get(File, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Datei nicht gefunden")
    return file_to_out(db, f)


@router.get("/{file_id}/thumbnail")
def get_file_thumbnail(
    file_id: str,
    size: Literal["thumb", "large"] = Query("thumb"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Response:
    """Vorschaubild für die Vergleichsmatrix: Bild-Thumbnail bzw. ein einzelner
    Videoframe. Wird bei jeder Anfrage neu erzeugt, nichts wird dauerhaft als
    Vollkopie des Quellmediums gespeichert (AGENTS.md Abschnitt 2). `size=large`
    liefert eine größere, aber weiterhin serverseitig gedeckelte Auflösung für
    das Vergleichsbild-Popup — nie das unbegrenzte Original."""
    f = db.get(File, file_id)
    if f is None or f.state != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Datei nicht gefunden oder nicht mehr aktiv")
    if f.media_type not in ("image", "video"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Keine Vorschau für diesen Medientyp")
    root = db.get(Root, f.root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")

    abs_path = Path(root.container_path) / f.relative_path
    max_dim = THUMBNAIL_LARGE_DIM if size == "large" else THUMBNAIL_MAX_DIM
    scan = get_settings().scan
    try:
        if f.media_type == "image":
            data = render_image_thumbnail(abs_path, scan.max_image_pixels, max_dim)
        else:
            data = render_video_frame(abs_path, scan.ffprobe_timeout_seconds, max_dim)
    except ThumbnailError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return Response(content=data, media_type="image/jpeg")
