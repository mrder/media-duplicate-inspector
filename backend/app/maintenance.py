"""Betriebswartung (Phase E): Joblog-Grenzen und Index-Wartung.

Jobs/Scan-Fehler wachsen sonst unbegrenzt (docs/06, Phase E: "Cache-/
Joblog-Limits"). Nur abgeschlossene Jobs werden geprüft (erkennbar an
`finished_at` — laufende/wartende/pausierte Jobs haben das nie gesetzt,
siehe app.scanner.run_job_sync), nie ein aktiver Job. Löschen eines Jobs
löscht über ON DELETE CASCADE automatisch seine JobRoot-/ScanError-Zeilen
mit (siehe app/models.py); Treffer/Reviews/Dateien bleiben unberührt, das
sind keine "Joblogs" sondern Nutzerdaten.

`AuditLogEntry` (Admin-Aktionen) wird hier bewusst NICHT geprunt — das ist
ein Sicherheits-/Nachvollziehbarkeitsprotokoll, kein Scan-Joblog, und soll
nicht stillschweigend durch eine Wartungsautomatik verschwinden.

VACUUM ist SQLite-spezifisch (Phase E nennt "Indexwartung" explizit);
läuft außerhalb jeder offenen Transaktion und wird selten ausgeführt
(`maintenance_interval_hours`), da es die komplette Datei neu schreibt.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.models import Job, Setting

logger = logging.getLogger("mdi.maintenance")

LAST_VACUUM_KEY = "_maintenance_last_vacuum_at"
_VACUUM_MIN_INTERVAL_DAYS = 7


def effective_job_retention_days(db) -> int:
    """DB-Einstellung (Admin, per /settings) hat Vorrang vor der statischen
    Config-Datei — gleiches Muster wie bei den Namensabgleich-Schwellen
    (siehe app.scanner._effective_name_thresholds)."""
    row = db.get(Setting, "job_retention_days")
    if row is not None:
        try:
            return int(json.loads(row.value_json))
        except (TypeError, ValueError):
            pass
    return get_settings().scan.job_retention_days


def prune_old_jobs(db, retention_days: int) -> int:
    """Löscht abgeschlossene Jobs, deren `finished_at` älter als
    `retention_days` ist. `retention_days <= 0` deaktiviert das Aufräumen
    (Jobs bleiben für immer stehen) — explizite Admin-Entscheidung, keine
    stille Vorgabe."""
    if retention_days <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    old_jobs = db.query(Job).filter(Job.finished_at.isnot(None), Job.finished_at < cutoff).all()
    count = len(old_jobs)
    for job in old_jobs:
        db.delete(job)
    if count:
        db.commit()
    return count


def _should_vacuum(db) -> bool:
    row = db.get(Setting, LAST_VACUUM_KEY)
    if row is None:
        return True
    try:
        last = datetime.fromisoformat(json.loads(row.value_json))
    except (ValueError, TypeError):
        return True
    return datetime.now(timezone.utc) - last >= timedelta(days=_VACUUM_MIN_INTERVAL_DAYS)


def _mark_vacuumed(db) -> None:
    value = json.dumps(datetime.now(timezone.utc).isoformat())
    row = db.get(Setting, LAST_VACUUM_KEY)
    if row is None:
        db.add(Setting(key=LAST_VACUUM_KEY, value_json=value))
    else:
        row.value_json = value
    db.commit()


def vacuum_database() -> bool:
    """VACUUM gegen die SQLite-Datei — nur, wenn der letzte Lauf mindestens
    `_VACUUM_MIN_INTERVAL_DAYS` zurückliegt. Läuft in einer eigenen
    Verbindung außerhalb jeder offenen ORM-Transaktion (VACUUM verträgt
    sich nicht mit einer offenen Transaktion). Gibt zurück, ob VACUUM
    tatsächlich ausgeführt wurde."""
    engine = get_engine()
    if engine.dialect.name != "sqlite":
        return False  # docs/03: PostgreSQL-Option erst später, eigene Wartung
    session_local = get_sessionmaker()
    with session_local() as db:
        if not _should_vacuum(db):
            return False
    # AUTOCOMMIT: VACUUM verträgt keine von SQLAlchemy lazily geöffnete
    # Transaktion ("cannot VACUUM from within a transaction").
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM"))
    with session_local() as db:
        _mark_vacuumed(db)
    return True


def run_maintenance() -> dict:
    """Einmaliger Wartungsdurchlauf: aufräumen + ggf. VACUUM. Liest die
    Aufbewahrungsfrist live (Admin kann sie jederzeit über /settings ändern,
    ohne dass der Hintergrundtask neu gestartet werden müsste). Rückgabe für
    Logging/manuellen Admin-Trigger."""
    session_local = get_sessionmaker()
    with session_local() as db:
        retention_days = effective_job_retention_days(db)
        pruned = prune_old_jobs(db, retention_days)
    vacuumed = vacuum_database()
    if pruned:
        logger.info("Wartung: %s alte Job(s) gelöscht", pruned)
    if vacuumed:
        logger.info("Wartung: VACUUM ausgeführt")
    return {"pruned_jobs": pruned, "vacuumed": vacuumed}


async def maintenance_loop(stop_event: asyncio.Event, interval_hours: float) -> None:
    """Hintergrundtask (siehe app/scheduler.py für das gleiche Muster): läuft
    einmal pro `interval_hours` und ruft `run_maintenance` auf."""
    loop = asyncio.get_running_loop()
    interval_s = max(60.0, interval_hours * 3600.0)
    while not stop_event.is_set():
        try:
            await loop.run_in_executor(None, run_maintenance)
        except Exception:  # noqa: BLE001
            logger.exception("Unerwarteter Fehler bei der Wartung")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_s)
        except asyncio.TimeoutError:
            pass
