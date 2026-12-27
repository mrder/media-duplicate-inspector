#!/bin/sh
# Erzeugt synthetische Testmedien für den lokalen Docker-Probelauf
# (docker-compose.yml im Repo-Root). Keine echten Mediendateien, siehe
# AGENTS.md ("Testmedien synthetisch generieren").
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(CDPATH= cd -- "${SCRIPT_DIR}/../.." && pwd)"
SCAN_DIR="${REPO_ROOT}/docker/dev-data/scan/filme"
CONFIG_DIR="${REPO_ROOT}/docker/dev-data/config"

mkdir -p "${SCAN_DIR}" "${CONFIG_DIR}"

PYTHON_BIN="python3"
command -v "${PYTHON_BIN}" >/dev/null 2>&1 || PYTHON_BIN="python"

"${PYTHON_BIN}" - "${SCAN_DIR}" <<'PY'
import os
import sys

scan_dir = sys.argv[1]

def write_repeating(path, size, seed):
    chunk = (seed * 997).to_bytes(4, "big") * 256
    with open(path, "wb") as fh:
        written = 0
        while written < size:
            take = min(len(chunk), size - written)
            fh.write(chunk[:take])
            written += take

write_repeating(os.path.join(scan_dir, "Testfilm.2024.1080p.mkv"), 140_000, seed=1)
write_repeating(os.path.join(scan_dir, "Testfilm_Kopie.mkv"), 140_000, seed=1)
write_repeating(os.path.join(scan_dir, "Einzigartig.mkv"), 19_500, seed=2)
PY

echo "Synthetische Testdateien angelegt unter: ${SCAN_DIR}"
echo "Appdata-Verzeichnis (RW, config/secrets/db): ${CONFIG_DIR}"
