from __future__ import annotations

import logging

from app.config import ensure_secret_file, get_settings
from app.db import get_sessionmaker
from app.models import User

logger = logging.getLogger("mdi.bootstrap")


def ensure_bootstrap_token() -> None:
    """Erzeugt beim Start einen einmaligen Setup-Token, solange kein Admin existiert.

    Der Token wird als Datei unter /config/secrets abgelegt (0600) UND bei jedem
    Start ohne vorhandenen Admin im Klartext geloggt (z. B. über Unraids
    Docker-Logs ohne Konsolenzugriff abrufbar). Das ist bewusst unkritisch:
    POST /api/v1/auth/setup lehnt jeden Versuch pauschal ab, sobald irgendein
    User existiert (siehe app/routers/auth.py), unabhängig vom Tokenwert, und
    die Tokendatei wird direkt nach erfolgreichem Setup gelöscht. Der Token ist
    also nur bis zum ersten Admin-Anlegen gültig; wer die Logs des Containers
    lesen kann, hat ohnehin schon volle Kontrolle über den Host.
    """
    session_local = get_sessionmaker()
    with session_local() as db:
        if db.query(User).count() > 0:
            return
    settings = get_settings()
    token = ensure_secret_file(settings.bootstrap_token_path)
    logger.warning(
        "Noch kein Admin vorhanden. Einmaliger Setup-Token (auch unter %s abgelegt): %s",
        settings.bootstrap_token_path,
        token,
    )
