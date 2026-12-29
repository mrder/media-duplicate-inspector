from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.db import get_sessionmaker
from app.models import Job, JobRoot, Root, Schedule

logger = logging.getLogger("mdi.scheduler")

# Eingabezeit ist Europe/Berlin-Wanduhrzeit, konsistent mit der sonstigen
# UI-Zeitdarstellung (docs/03: "Zeit UTC, UI Europe/Berlin").
_BERLIN = ZoneInfo("Europe/Berlin")

POLL_INTERVAL_SECONDS = 30.0


def check_and_trigger_schedules(now: datetime | None = None) -> int:
    """Prüft alle aktiven Zeitpläne und startet fällige Scans.

    Fällig = aktueller Wochentag passt (oder `weekdays` leer = täglich) UND
    die aktuelle Europe/Berlin-Uhrzeit (Minutengenau) stimmt mit `time_of_day`
    überein UND der Plan wurde heute (Europe/Berlin) noch nicht ausgelöst.
    Eine deaktivierte oder gelöschte Root wird übersprungen und als
    `last_error` vermerkt (sichtbar in der UI), statt den Job fehlschlagen zu
    lassen oder den Fehler stillschweigend zu verschlucken (AGENTS.md: Fehler
    sichtbar melden). `last_triggered_at` wird auch beim Überspringen gesetzt,
    damit an diesem Tag nicht wiederholt (erfolglos) versucht wird.

    `now` (für Tests): ein konkreter Zeitpunkt statt der echten Systemzeit;
    muss tz-aware sein.

    Gibt die Anzahl der tatsächlich gestarteten Jobs zurück (für Tests).
    """
    session_local = get_sessionmaker()
    # Ein einziger Zeitpunkt für die gesamte Prüfung: `last_triggered_at` muss aus
    # demselben "jetzt" stammen wie `now_berlin`/`today_key` unten, sonst erkennt die
    # Dedup-Prüfung ("heute bereits ausgelöst?") einen späteren Aufruf mit demselben
    # `now`-Parameter (Tests) nicht zuverlässig als Duplikat — ein zweiter, hiervon
    # unabhängiger `datetime.now(timezone.utc)`-Aufruf lag bisher einen echten
    # Kalendertag hinter dem simulierten `now`, sobald die reale Systemzeit vom in
    # Tests fest verdrahteten Datum abwich.
    effective_now = now or datetime.now(timezone.utc)
    now_berlin = effective_now.astimezone(_BERLIN)
    hhmm = now_berlin.strftime("%H:%M")
    weekday = now_berlin.weekday()  # Montag=0 .. Sonntag=6
    today_key = now_berlin.strftime("%Y-%m-%d")

    started = 0
    with session_local() as db:
        schedules = db.query(Schedule).filter(Schedule.enabled.is_(True), Schedule.time_of_day == hhmm).all()
        for schedule in schedules:
            weekdays = json.loads(schedule.weekdays_json or "[]")
            if weekdays and weekday not in weekdays:
                continue
            if schedule.last_triggered_at is not None:
                last_key = schedule.last_triggered_at.astimezone(_BERLIN).strftime("%Y-%m-%d")
                if last_key == today_key:
                    continue  # heute bereits ausgelöst (oder übersprungen)

            root = db.get(Root, schedule.root_id)
            now_utc = effective_now.astimezone(timezone.utc)
            if root is None:
                schedule.last_error = "Root existiert nicht mehr — Zeitplan übersprungen"
                schedule.last_triggered_at = now_utc
                db.commit()
                logger.warning("Zeitplan %s: Root %s existiert nicht mehr", schedule.id, schedule.root_id)
                continue
            if not root.enabled:
                schedule.last_error = f'Root "{root.label}" ist deaktiviert — Scan übersprungen'
                schedule.last_triggered_at = now_utc
                db.commit()
                logger.warning("Zeitplan %s: Root %s ist deaktiviert", schedule.id, root.label)
                continue

            job = Job(
                profile=schedule.profile,
                triggered_by_schedule_id=schedule.id,
                state="queued",
                stage="discover",
                options_json="{}",
            )
            db.add(job)
            db.flush()
            db.add(JobRoot(job_id=job.id, root_id=root.id))
            schedule.last_error = None
            schedule.last_triggered_at = now_utc
            db.commit()
            started += 1
            logger.info("Zeitplan %s hat Job %s für Root %s gestartet", schedule.id, job.id, root.label)
    return started


async def scheduler_loop(stop_event: asyncio.Event) -> None:
    """Hintergrundtask (siehe app/worker.py für den Scan-Worker): prüft
    periodisch fällige Zeitpläne und legt dafür neue Jobs an, die der
    normale Worker dann wie jeden anderen Job abarbeitet."""
    loop = asyncio.get_running_loop()
    while not stop_event.is_set():
        try:
            await loop.run_in_executor(None, check_and_trigger_schedules)
        except Exception:  # noqa: BLE001
            logger.exception("Unerwarteter Fehler im Scheduler")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            pass
