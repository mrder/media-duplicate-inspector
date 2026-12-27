#!/bin/sh
# Startet DB-Migrationen (Alembic) und danach den API-/Worker-Prozess.
# Scannt nie automatisch; Root-Konfiguration bleibt Sache des Admins (API/UI).
set -eu

cd /app

echo "[entrypoint] Wende Datenbankmigrationen an (MDI_DATA_DIR=${MDI_DATA_DIR:-/config}) ..."
python -m alembic upgrade head

echo "[entrypoint] Starte Media Duplicate Inspector auf Port 8080 ..."
# Kein --proxy-headers/--forwarded-allow-ips per Default: Reverse-Proxy-
# Vertrauensstellung (z. B. hinter Unraid SWAG/NPM) bewusst separat
# konfigurieren, nicht pauschal allen Absendern vertrauen.
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
