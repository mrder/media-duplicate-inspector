from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AuditLogEntry, File, Root, User
from app.path_safety import (
    PathSafetyError,
    iter_dir_safe,
    resolve_root_path,
    validate_relative_browse_path,
    validate_root_cleanup_mount,
    validate_root_is_usable,
)
from app.schemas import (
    BrowseEntryOut,
    BrowseResultOut,
    DirectoryEntryOut,
    DiscoveredRootOut,
    RootContentTypeHintOut,
    RootCreate,
    RootOut,
    RootUpdate,
)
from app.security import get_current_user, require_admin
from app.serializers import root_to_out

router = APIRouter(prefix="/api/v1/roots", tags=["roots"])


@router.get("/discover", response_model=list[DiscoveredRootOut])
def discover_roots(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> list[DiscoveredRootOut]:
    """Listet Verzeichnisse direkt unterhalb von scan_base, die noch keine Root sind.

    Rein lesend: schlägt nur vor, legt nichts an. Das Anlegen bleibt ein
    expliziter Admin-Klick (siehe AGENTS.md: "explizite Allowlist").
    """
    scan_base = get_settings().scan_base
    configured_paths = {r.container_path for r in db.query(Root).all()}
    discovered: list[DiscoveredRootOut] = []
    try:
        entries = iter_dir_safe(scan_base)
    except OSError:
        return []
    for entry in sorted(entries, key=lambda e: e.name.lower()):
        if not entry.is_dir or entry.is_symlink:
            continue
        candidate_path = scan_base / entry.name
        if str(candidate_path) in configured_paths:
            continue
        _resolved, val_status, val_message = validate_root_is_usable(str(candidate_path))
        discovered.append(
            DiscoveredRootOut(
                name=entry.name,
                container_path=str(candidate_path),
                validation_status=val_status,
                validation_message=val_message,
            )
        )
    return discovered


@router.get("/browse", response_model=BrowseResultOut)
def browse_scan_base(
    relative_path: str = Query(default=""),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> BrowseResultOut:
    """Sicherer Verzeichnis-Browser ab scan_base, um beim Anlegen einer Root
    den Pfad durch Klicken statt blindem Eintippen auszuwählen.

    Rein lesend, keine neue Sicherheitslogik: nutzt dieselbe geprüfte
    Pfad-Sandbox wie der bereits bestehende, root-interne Browser
    (`/{root_id}/directories`) — hier aber ab scan_base selbst, auch bevor
    überhaupt eine Root existiert. Zeigt pro Unterordner zusätzlich an, ob er
    bereits (als Ganzes) eine konfigurierte Root ist, damit nicht wieder eine
    Root versehentlich doppelt oder auf dem falschen Pfad entsteht.
    """
    scan_base = get_settings().scan_base
    try:
        target = validate_relative_browse_path(scan_base, relative_path)
        raw_entries = iter_dir_safe(target)
    except PathSafetyError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Verzeichnis nicht lesbar: {exc}") from exc

    roots_by_path = {r.container_path: r.label for r in db.query(Root).all()}
    target_str = str(target)
    entries = [
        BrowseEntryOut(
            name=e.name,
            container_path=str(target / e.name),
            already_root=str(target / e.name) in roots_by_path,
            already_root_label=roots_by_path.get(str(target / e.name)),
        )
        for e in sorted(raw_entries, key=lambda e: e.name.lower())
        if e.is_dir and not e.is_symlink
    ]
    return BrowseResultOut(
        relative_path=relative_path,
        container_path=target_str,
        is_scan_base=(target == scan_base),
        already_root=target_str in roots_by_path,
        already_root_label=roots_by_path.get(target_str),
        entries=entries,
    )


def _check_overlap(db: Session, resolved_path: str, exclude_root_id: str | None = None) -> None:
    # Path.is_relative_to() statt manueller String-Prefix-Vergleiche: korrekt
    # unabhängig vom Pfadtrennzeichen des Betriebssystems (Docker/Linux "/"
    # in Produktion, ggf. "\" bei lokalen Windows-Tests) und ohne die Falle,
    # dass "/scan/wurzel1" sonst fälschlich als Präfix von "/scan/wurzel10"
    # durchgehen könnte.
    candidate = Path(resolved_path)
    for other in db.query(Root).all():
        if exclude_root_id and other.id == exclude_root_id:
            continue
        other_path = Path(other.container_path)
        if candidate == other_path:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Root-Pfad bereits konfiguriert")
        if candidate.is_relative_to(other_path) or other_path.is_relative_to(candidate):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"Root überschneidet sich mit bestehender Root '{other.label}'",
            )


@router.get("", response_model=list[RootOut])
def list_roots(db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> list[RootOut]:
    return [root_to_out(r) for r in db.query(Root).order_by(Root.created_at.asc()).all()]


@router.post("", response_model=RootOut, status_code=status.HTTP_201_CREATED)
def create_root(
    payload: RootCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> RootOut:
    try:
        pre_resolved = resolve_root_path(payload.container_path)
    except PathSafetyError as exc:
        # Harte Sicherheitsgrenze (außerhalb scan_base, Traversal, kein Verzeichnis):
        # kein DB-Eintrag, kein Soft-Fallback. Der RO-Mount-Status ist davon getrennt
        # und wird unten weich (ok/unconfirmed_ro/error) behandelt.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if pre_resolved == get_settings().scan_base:
        # Der gesamte Scan-Basisordner selbst (nicht einer seiner Unterordner)
        # wurde schon einmal versehentlich als Root angelegt (z. B. per
        # falsch belassenem Default-Wert "/scan/" im manuellen Eingabefeld)
        # und blockierte danach dauerhaft jede korrekt abgegrenzte Root über
        # die Überschneidungsprüfung (siehe PROJEKTSTATUS.md). Das ist nie
        # beabsichtigt — jede Scan-Wurzel-Umgebungsvariable mountet laut
        # docs/03 bereits einen eigenen Unterordner (/scan/wurzel1, ...).
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=(
                "Dies ist der gesamte Scan-Basisordner, kein Unterordner — das ist "
                "so gut wie nie beabsichtigt (jede Freigabe hängt laut Docker-Vorlage "
                "unter einem eigenen Unterordner, z. B. /scan/wurzel1). Bitte über den "
                "Verzeichnis-Browser einen konkreten Unterordner auswählen."
            ),
        )

    resolved, val_status, val_message = validate_root_is_usable(payload.container_path)
    _check_overlap(db, str(resolved))

    root = Root(
        label=payload.label,
        container_path=str(resolved),
        host_display_hint=payload.host_display_hint,
        view_mode=payload.view_mode,
        enabled=payload.enabled and val_status != "error",
        exclude_globs_json=json.dumps(payload.exclude_globs, ensure_ascii=False),
        validation_status=val_status,
        validation_message=val_message,
        last_validated_at=datetime.now(timezone.utc),
    )
    db.add(root)
    db.commit()
    db.refresh(root)
    db.add(AuditLogEntry(user_id=_admin.id, action="root_created", detail_json=json.dumps({"root_id": root.id})))
    db.commit()
    return root_to_out(root)


@router.patch("/{root_id}", response_model=RootOut)
def update_root(
    root_id: str,
    payload: RootUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> RootOut:
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    if payload.label is not None:
        root.label = payload.label
    if payload.host_display_hint is not None:
        root.host_display_hint = payload.host_display_hint
    if payload.exclude_globs is not None:
        root.exclude_globs_json = json.dumps(payload.exclude_globs, ensure_ascii=False)
    if payload.enabled is not None:
        if payload.enabled:
            _resolved, val_status, val_message = validate_root_is_usable(root.container_path)
            root.validation_status = val_status
            root.validation_message = val_message
            root.last_validated_at = datetime.now(timezone.utc)
            if val_status == "error":
                raise HTTPException(
                    status.HTTP_409_CONFLICT, detail=f"Root kann nicht aktiviert werden: {val_message}"
                )
        root.enabled = payload.enabled
    db.commit()
    db.refresh(root)
    return root_to_out(root)


@router.delete("/{root_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_root(
    root_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> None:
    """Entfernt eine Scan-Wurzel samt ihres Index (Files/Media/Treffer/Belege).

    Betrifft ausschließlich die App-eigene Datenbank (Inventar, was gescannt
    wurde) — keine Quelldatei auf dem Host wird berührt oder gar gelöscht.
    Vor allem gedacht, um eine falsch angelegte Root (z. B. Container-Pfad
    versehentlich auf den gesamten scan_base statt einen Unterordner gesetzt)
    wieder loszuwerden, damit sie nicht dauerhaft neue, korrekt abgegrenzte
    Roots über `_check_overlap` blockiert.
    """
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    db.add(AuditLogEntry(user_id=_admin.id, action="root_deleted", detail_json=json.dumps({"root_id": root.id, "label": root.label, "container_path": root.container_path})))
    db.delete(root)
    db.commit()


@router.post("/{root_id}/validate", response_model=RootOut)
def validate_root(
    root_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> RootOut:
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    _resolved, val_status, val_message = validate_root_is_usable(root.container_path)
    root.validation_status = val_status
    root.validation_message = val_message
    root.last_validated_at = datetime.now(timezone.utc)
    if val_status == "error" and root.enabled:
        root.enabled = False
    db.commit()
    db.refresh(root)
    return root_to_out(root)


@router.post("/{root_id}/cleanup-enable", response_model=RootOut)
def enable_root_cleanup(
    root_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> RootOut:
    """Pro-Root-Schalter der Aufräumfunktion (siehe AGENTS.md Abschnitt 2,
    "Eng gefasste Ausnahme"). Erlaubt nur, wenn der Mount dieser Root JETZT
    bestätigt beschreibbar ist — ein unbestätigter oder read-only Mount wird
    abgelehnt, fail-closed, damit hier nie versehentlich ein read-only
    Quell-Mount als "aufräumbar" markiert werden kann."""
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    if get_settings().quarantine_dir is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Aufräumfunktion ist deaktiviert (MDI_QUARANTINE_DIR ist nicht gesetzt)",
        )
    _resolved, mount_status, mount_detail = validate_root_cleanup_mount(root.container_path)
    if mount_status != "ok":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=mount_detail)
    root.cleanup_enabled = True
    db.add(
        AuditLogEntry(
            user_id=_admin.id,
            action="root_cleanup_enabled",
            detail_json=json.dumps({"root_id": root.id, "label": root.label}),
        )
    )
    db.commit()
    db.refresh(root)
    return root_to_out(root)


@router.post("/{root_id}/cleanup-disable", response_model=RootOut)
def disable_root_cleanup(
    root_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> RootOut:
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    root.cleanup_enabled = False
    db.add(
        AuditLogEntry(
            user_id=_admin.id,
            action="root_cleanup_disabled",
            detail_json=json.dumps({"root_id": root.id, "label": root.label}),
        )
    )
    db.commit()
    db.refresh(root)
    return root_to_out(root)


@router.get("/{root_id}/directories", response_model=list[DirectoryEntryOut])
def browse_directories(
    root_id: str,
    relative_path: str = Query(default=""),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> list[DirectoryEntryOut]:
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")
    try:
        resolved_root, val_status, val_message = validate_root_is_usable(root.container_path)
        if val_status == "error":
            raise HTTPException(status.HTTP_409_CONFLICT, detail=val_message)
        target = validate_relative_browse_path(resolved_root, relative_path)
        entries = iter_dir_safe(target)
    except PathSafetyError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Verzeichnis nicht lesbar: {exc}") from exc
    return [
        DirectoryEntryOut(name=e.name, is_dir=e.is_dir, is_symlink=e.is_symlink)
        for e in sorted(entries, key=lambda e: (not e.is_dir, e.name.lower()))
    ]


@router.get("/{root_id}/content-type-hint", response_model=RootContentTypeHintOut)
def get_root_content_type_hint(
    root_id: str, db: Session = Depends(get_db), _user: User = Depends(get_current_user),
) -> RootContentTypeHintOut:
    """Rein lesender Hinweis (kein Automatismus, keine Pflichtfolge), welcher
    Medientyp unter diesem Root laut bereits gescannten, aktiven Dateien
    überwiegt — nützlich zur Orientierung beim Einrichten, siehe Ordner-/
    Dateitypen-Erkennung. Beeinflusst keine Scan-/Review-Logik."""
    root = db.get(Root, root_id)
    if root is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Root nicht gefunden")

    rows = (
        db.query(File.media_type, func.count(File.id))
        .filter(File.root_id == root_id, File.state == "active")
        .group_by(File.media_type)
        .all()
    )
    counts = {media_type: count for media_type, count in rows}
    sample_size = sum(counts.values())
    if sample_size == 0:
        dominant = None
    else:
        top_type, top_count = max(counts.items(), key=lambda item: item[1])
        dominant = top_type if top_count > sample_size / 2 else "mixed"
    return RootContentTypeHintOut(dominant=dominant, counts=counts, sample_size=sample_size)
