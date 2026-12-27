from __future__ import annotations

import logging

from app.config import ensure_secret_file, get_settings
from app.db import get_sessionmaker
from app.models import User

logger = logging.getLogger("mdi.bootstrap")


def ensure_bootstrap_token() -> None:
    """Erzeugt beim Start einen einmaligen Setup-Token, solange kein Admin existiert.

    Der Token wird ausschließlich als Datei unter /config/secrets abgelegt (0600) und
    im Log referenziert, niemals im Klartext geloggt oder über die API ausgegeben.
    """
    session_local = get_sessionmaker()
    with session_local() as db:
        if db.query(User).count() > 0:
            return
    settings = get_settings()
    token_existed = settings.bootstrap_token_path.exists()
    ensure_secret_file(settings.bootstrap_token_path)
    if not token_existed:
        logger.warning(
            "Noch kein Admin vorhanden. Einmaliger Setup-Token wurde unter %s abgelegt.",
            settings.bootstrap_token_path,
        )
