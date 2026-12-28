# syntax=docker/dockerfile:1
#
# Media Duplicate Inspector — Phase A
#
# Einzelnes Image für API + Worker (gemeinsamer Prozess, siehe docs/03) und
# die statisch gebaute Web-UI. Build-Kontext ist das Repository-Root:
#   docker build -f docker/Dockerfile -t media-duplicate-inspector:local .
#
# Sicherheitsrelevant (AGENTS.md Abschnitt 2): kein Docker-Socket, kein
# Gerätezugriff, nicht privilegiert; Laufzeit-User/Read-only-RootFS/Caps
# werden über docker-compose.yml bzw. das Unraid-Template gesetzt, nicht
# hier fest verdrahtet, da docker-compose.example.yml einen beliebigen
# PUID/PGID über "user:" erlaubt.

# ---- Stage 1: Frontend bauen -------------------------------------------
FROM node:22-alpine AS frontend-build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Laufzeit-Image --------------------------------------------
FROM python:3.13-slim AS runtime

# Beispiel-PUID/PGID gemäß docs/03 (Unraid nobody:users); beim Start per
# "user:" in docker-compose.yml überschreibbar.
ARG MDI_UID=1000
ARG MDI_GID=100

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MDI_DATA_DIR=/config \
    MDI_SCAN_BASE=/scan \
    MDI_FRONTEND_DIST=/app/frontend_dist \
    MDI_COOKIE_SECURE=1

# ffmpeg (liefert ffprobe) für die technische Metadatenextraktion (Phase B,
# Slice 1) sowie libchromaprint-tools (liefert fpcalc) für die Audio-
# Fingerprints (Phase D); --no-install-recommends hält das Image schlank.
RUN apt-get update \
    && apt-get install --no-install-recommends -y ffmpeg libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && rm -rf /root/.cache

COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

COPY --from=frontend-build /src/frontend/dist ./frontend_dist

# /config (Appdata, RW) und /scan (Quell-Mounts, RO von außen) werden vom
# Betreiber gemountet; hier nur sicherstellen, dass sie als Verzeichnis
# existieren, falls kein Volume gebunden wird (z. B. lokaler Probelauf).
RUN mkdir -p /config /scan \
    && groupadd -g "${MDI_GID}" mdi 2>/dev/null || true \
    && useradd -u "${MDI_UID}" -g "${MDI_GID}" -M -s /usr/sbin/nologin mdi 2>/dev/null || true \
    && chown -R "${MDI_UID}:${MDI_GID}" /app /config

USER ${MDI_UID}:${MDI_GID}

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=3).status == 200 else 1)"

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
