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

# libchromaprint-tools (liefert fpcalc) für die Audio-Fingerprints
# (Phase D); --no-install-recommends hält das Image schlank. ca-certificates
# wird für den folgenden HTTPS-Download gebraucht und bleibt danach
# installiert (TLS-Verifikation anderer HTTPS-Aufrufe).
RUN apt-get update \
    && apt-get install --no-install-recommends -y libchromaprint-tools ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ffmpeg/ffprobe: gepinnter, per SHA256 geprüfter Static-Build mit NVDEC- UND
# VAAPI-Unterstützung (Nutzerwunsch 30.12.2026, siehe app/gpu_accel.py).
# Bewusste Abweichung von "nur Debian-Pakete": Debians eigenes ffmpeg-Paket
# ist zwar mit VAAPI kompiliert, aber OHNE NVDEC/CUDA (Debian baut ohne die
# unfreien nv-codec-headers) — für Nvidia-GPUs reicht das Debian-Paket nicht.
# Quelle: FFmpeg-Builds/FFmpeg-Builds (vormals BtbN/FFmpeg-Builds), ein
# etablierter, verbreiteter Anbieter statischer ffmpeg-Builds; hier bewusst
# der stabile "n9.1"-Versionstag, nicht der rollierende "latest"/"master"-
# Build, damit Build-URL und Prüfsumme dauerhaft gültig bleiben.
# **Lizenzhinweis:** "-gpl"-Variante = GPL+nonfree (patentbehaftete Codecs,
# nicht-freie Bestandteile) statt des bisherigen schlanken Debian-Pakets —
# bewusst in Kauf genommen für Hardware-Decoding-Unterstützung, siehe
# PROJEKTSTATUS.md. Prüfsumme ist fest verdrahtet; eine Abweichung lässt den
# Build kontrolliert fehlschlagen (sha256sum -c), nie eine unverifizierte
# Binärdatei stillschweigend verwenden.
ARG FFMPEG_BUILD_URL=https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-29-12-42/ffmpeg-n9.1-69-g8cae55430e-linux64-gpl-9.1.tar.xz
ARG FFMPEG_BUILD_SHA256=ad0c9e2a015ce1643316ed990c4cf0dc1218ef2b5608047697c0fee842bc3f7c

RUN apt-get update \
    && apt-get install --no-install-recommends -y curl xz-utils \
    && curl -fsSL -o /tmp/ffmpeg.tar.xz "${FFMPEG_BUILD_URL}" \
    && echo "${FFMPEG_BUILD_SHA256}  /tmp/ffmpeg.tar.xz" | sha256sum -c - \
    && mkdir -p /tmp/ffmpeg-extract \
    && tar -xJf /tmp/ffmpeg.tar.xz -C /tmp/ffmpeg-extract --strip-components=1 \
    && install -m 755 /tmp/ffmpeg-extract/bin/ffmpeg /usr/local/bin/ffmpeg \
    && install -m 755 /tmp/ffmpeg-extract/bin/ffprobe /usr/local/bin/ffprobe \
    && rm -rf /tmp/ffmpeg.tar.xz /tmp/ffmpeg-extract \
    && apt-get purge -y curl xz-utils \
    && apt-get autoremove -y \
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
