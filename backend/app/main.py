from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import Scope

from app.bootstrap import ensure_bootstrap_token
from app.config import get_settings
from app.db import Base, get_engine
from app.maintenance import maintenance_loop
from app.routers import (
    auth,
    cleanup,
    comparisons,
    dashboard,
    exports,
    files,
    groups,
    health,
    jobs,
    maintenance as maintenance_router,
    matches,
    reviews,
    roots,
    schedules,
    settings as settings_router,
    tmdb,
    users,
)
from app.scanner import recover_interrupted_jobs
from app.scheduler import scheduler_loop
from app.worker import worker_loop

logging.basicConfig(level=os.environ.get("MDI_LOG_LEVEL", "INFO"))
logger = logging.getLogger("mdi.main")

_stop_event = asyncio.Event()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=get_engine())
    ensure_bootstrap_token()
    recovered = recover_interrupted_jobs()
    if recovered:
        logger.warning("%s unterbrochene Job(s) nach Neustart markiert", recovered)
    _stop_event.clear()
    task = asyncio.create_task(worker_loop(_stop_event))
    scheduler_task = asyncio.create_task(scheduler_loop(_stop_event))
    maintenance_task = asyncio.create_task(
        maintenance_loop(_stop_event, get_settings().scan.maintenance_interval_hours)
    )
    try:
        yield
    finally:
        _stop_event.set()
        task.cancel()
        scheduler_task.cancel()
        maintenance_task.cancel()
        for t in (task, scheduler_task, maintenance_task):
            try:
                await t
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass


app = FastAPI(
    title="Media Duplicate Inspector",
    version="0.1.0-phaseA",
    lifespan=lifespan,
)

dev_cors_origin = os.environ.get("MDI_DEV_CORS_ORIGIN")
if dev_cors_origin:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[dev_cors_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

for router in (
    auth.router,
    health.router,
    dashboard.router,
    roots.router,
    jobs.router,
    schedules.router,
    files.router,
    groups.router,
    maintenance_router.router,
    matches.router,
    reviews.router,
    comparisons.router,
    exports.router,
    settings_router.router,
    tmdb.router,
    users.router,
    cleanup.router,
):
    app.include_router(router)


class _SPAStaticFiles(StaticFiles):
    """Liefert für unbekannte, nicht-API-GET-Pfade index.html aus.

    Nötig, damit client-seitige React-Router-Routen (z. B. /setup, /scans,
    /treffer) beim Direktaufruf oder Neuladen (F5) nicht mit 404 vom Server
    abgewiesen werden, bevor React Router sie im Browser übernehmen kann.
    Echte, falsch getippte API-Pfade (/api/v1/...) bleiben ein normaler 404,
    kein irreführendes HTML-200.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            # Starlette normalisiert Pfadtrenner plattformabhängig (os.path.normpath),
            # auf Windows also mit "\" statt "/" - erster Pfadabschnitt daher
            # getrennt vom Trenner geprüft statt per startswith("api/").
            first_segment = path.replace("\\", "/").split("/", 1)[0]
            if exc.status_code == 404 and first_segment != "api":
                return await super().get_response("index.html", scope)
            raise


_frontend_dist = Path(os.environ.get("MDI_FRONTEND_DIST", "/app/frontend_dist"))
if _frontend_dist.is_dir():
    app.mount("/", _SPAStaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
