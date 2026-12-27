from __future__ import annotations

import asyncio
import logging

from app.scanner import claim_next_job, run_job_sync

logger = logging.getLogger("mdi.worker")

POLL_INTERVAL_SECONDS = 1.0


async def worker_loop(stop_event: asyncio.Event) -> None:
    """Einzelner Hintergrund-Worker (MVP: genau ein Worker-Prozess, siehe docs/03)."""
    loop = asyncio.get_running_loop()
    while not stop_event.is_set():
        job_id = await loop.run_in_executor(None, claim_next_job)
        if job_id is None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=POLL_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                pass
            continue
        try:
            await loop.run_in_executor(None, run_job_sync, job_id)
        except Exception:  # noqa: BLE001
            logger.exception("Unerwarteter Fehler im Job-Worker für Job %s", job_id)
