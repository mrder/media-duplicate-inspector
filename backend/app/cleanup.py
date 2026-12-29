"""Aufräumfunktion (Quarantäne) für bestätigte Exakt-Duplikate.

Siehe AGENTS.md Abschnitt 2, "Eng gefasste Ausnahme": standardmäßig deaktiviert
(MDI_QUARANTINE_DIR nicht gesetzt), wirkt ausschließlich auf
Group.type == "exact_duplicate"-Mitglieder mit bereits gespeicherter,
"reviewed"-Review und nicht-leeren chosen_keep_file_ids. Verschiebt Dateien,
löscht nie etwas. Jede Datei wird einzeln behandelt, ein Fehler bei einer
Datei blockiert die übrigen nicht (siehe AGENTS.md: Fehler sichtbar melden).
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLogEntry, File, Group, GroupMember, QuarantineEntry, Review, Root
from app.path_safety import resolve_quarantine_dir, validate_root_cleanup_mount


class CleanupError(ValueError):
    """Die Aktion ist nicht erlaubt (Feature aus, Gruppe nicht geeignet, Mount nicht bereit, ...)."""


class GroupNotFoundError(CleanupError):
    """Die Gruppen-ID existiert nicht (→ 404 statt 403)."""


@dataclass
class QuarantinePlanItem:
    file_id: str
    relative_path: str
    quarantine_path: str


def get_quarantine_dir() -> Path:
    """Liefert das konfigurierte, aktuell bestätigt beschreibbare Quarantäneverzeichnis.

    Wird bei jedem Aufruf frisch geprüft statt einmalig beim Start gecacht,
    damit ein nachträglich unbrauchbar gewordenes Ziel (z. B. Mount ausgehängt)
    nicht unbemerkt weiterverwendet wird.
    """
    configured = get_settings().quarantine_dir
    if configured is None:
        raise CleanupError("Aufräumfunktion ist deaktiviert (MDI_QUARANTINE_DIR ist nicht gesetzt)")
    resolved, detail = resolve_quarantine_dir(configured)
    if resolved is None:
        raise CleanupError(f"Quarantäneverzeichnis nicht nutzbar: {detail}")
    return resolved


def _safe_label(label: str, fallback: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_." else "_" for c in label).strip("_")
    return cleaned or fallback


def _quarantine_destination(quarantine_dir: Path, root: Root, file: File) -> Path:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    rel = Path(file.relative_path)
    dest_dir = quarantine_dir / _safe_label(root.label, root.id) / rel.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    return dest_dir / f"{timestamp}_{rel.name}"


def _eligible_group_and_review(db: Session, group_id: str) -> tuple[Group, Review, list[File]]:
    group = db.get(Group, group_id)
    if group is None:
        raise GroupNotFoundError("Gruppe nicht gefunden")
    if group.type != "exact_duplicate":
        raise CleanupError(
            "Aufräumen ist nur für bestätigte Exakt-Duplikate (Vollhash) möglich, "
            "nie für Namens- oder Fingerprint-Ähnlichkeitshinweise"
        )
    review = (
        db.query(Review).filter(Review.target_type == "group", Review.target_id == group_id).first()
    )
    if review is None or review.status != "reviewed":
        raise CleanupError("Gruppe muss zuerst mit Status 'reviewed' geprüft werden")
    keep_ids = set(json.loads(review.chosen_keep_file_ids_json or "[]"))
    if not keep_ids:
        raise CleanupError("Review muss mindestens eine zu behaltende Datei festlegen")
    member_ids = {
        m.file_id for m in db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
    }
    if keep_ids - member_ids:
        raise CleanupError("chosen_keep_file_ids enthält gruppenfremde Dateien")
    active_files = db.query(File).filter(File.id.in_(member_ids), File.state == "active").all()
    to_quarantine = [f for f in active_files if f.id not in keep_ids]
    if not to_quarantine:
        raise CleanupError("Keine Datei zum Verschieben: alle aktiven Mitglieder sind als 'behalten' markiert")
    if len(to_quarantine) >= len(active_files):
        raise CleanupError(
            "Aktion würde die Gruppe vollständig leeren – mindestens eine aktive Datei muss erhalten bleiben"
        )
    return group, review, to_quarantine


def plan_quarantine_move(db: Session, group_id: str) -> list[QuarantinePlanItem]:
    """Reine Berechnung für die Bestätigungsanzeige, kein I/O an echten Dateien.

    Der hier gezeigte Zielpfad ist indikativ (Verzeichnis + Dateiname-Schema) —
    `execute_quarantine_move` berechnet beim tatsächlichen Verschieben einen
    eigenen, aktuellen Zeitstempel, damit nichts kollidiert.
    """
    quarantine_dir = get_quarantine_dir()
    _group, _review, files = _eligible_group_and_review(db, group_id)
    items: list[QuarantinePlanItem] = []
    for f in files:
        root = db.get(Root, f.root_id)
        if root is None:
            continue
        dest = _quarantine_destination(quarantine_dir, root, f)
        items.append(
            QuarantinePlanItem(file_id=f.id, relative_path=f.relative_path, quarantine_path=str(dest))
        )
    return items


def execute_quarantine_move(db: Session, group_id: str, user_id: str) -> list[dict]:
    """Führt das Verschieben durch. Gibt pro Datei einen Erfolgs-/Fehlereintrag
    zurück statt beim ersten Fehler abzubrechen."""
    quarantine_dir = get_quarantine_dir()
    group, _review, files = _eligible_group_and_review(db, group_id)
    results: list[dict] = []
    for f in files:
        root = db.get(Root, f.root_id)
        if root is None or not root.cleanup_enabled:
            results.append(
                {
                    "file_id": f.id,
                    "relative_path": f.relative_path,
                    "status": "error",
                    "detail": "Root ist nicht für Aufräumen freigegeben",
                }
            )
            continue
        mount_resolved, mount_status, mount_detail = validate_root_cleanup_mount(root.container_path)
        if mount_status != "ok":
            results.append(
                {"file_id": f.id, "relative_path": f.relative_path, "status": "error", "detail": mount_detail}
            )
            continue
        src = mount_resolved / f.relative_path
        if os.path.islink(src) or not src.is_file():
            results.append(
                {
                    "file_id": f.id,
                    "relative_path": f.relative_path,
                    "status": "error",
                    "detail": "Quelle ist kein Symlink-freier regulärer Dateipfad mehr",
                }
            )
            continue
        dest = _quarantine_destination(quarantine_dir, root, f)
        try:
            shutil.move(str(src), str(dest))
        except OSError as exc:
            results.append(
                {"file_id": f.id, "relative_path": f.relative_path, "status": "error", "detail": str(exc)}
            )
            continue
        f.state = "quarantined"
        db.add(
            QuarantineEntry(
                file_id=f.id,
                root_id=root.id,
                group_id=group.id,
                original_relative_path=f.relative_path,
                quarantine_path=str(dest),
                performed_by_user_id=user_id,
            )
        )
        db.add(
            AuditLogEntry(
                user_id=user_id,
                action="file_quarantined",
                detail_json=json.dumps(
                    {"file_id": f.id, "group_id": group.id, "from": str(src), "to": str(dest)}
                ),
            )
        )
        # Pro Datei sofort committen, nicht erst nach der ganzen Schleife: die
        # physische Verschiebung ist bereits geschehen (nicht rückgängig zu
        # machen) - ein Absturz vor einem gesammelten Commit am Ende würde
        # sonst eine bereits real verschobene Datei ohne jeden DB-Nachweis
        # (kein quarantined-Status, kein QuarantineEntry, kein Audit-Log)
        # zurücklassen und sie dadurch effektiv "verschwinden" lassen.
        db.commit()
        results.append(
            {"file_id": f.id, "relative_path": f.relative_path, "status": "moved", "detail": str(dest)}
        )
    return results
