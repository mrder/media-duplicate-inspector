from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.bootstrap import ensure_bootstrap_token
from app.db import Base, get_engine
from app.routers import (
    auth,
    comparisons,
    dashboard,
    exports,
    files,
    groups,
    health,
    jobs,
    matches,
    reviews,
    roots,
    settings as settings_router,
    users,
)
from app.scanner import recover_interrupted_jobs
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
    try:
        yield
    finally:
        _stop_event.set()
        task.cancel()
        try:
            await task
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
    files.router,
    groups.router,
    matches.router,
    reviews.router,
    comparisons.router,
    exports.router,
    settings_router.router,
    users.router,
):
    app.include_router(router)


_frontend_dist = Path(os.environ.get("MDI_FRONTEND_DIST", "/app/frontend_dist"))
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
