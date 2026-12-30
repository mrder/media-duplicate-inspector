"""GPU-Erkennung für Video-Fingerprinting (Phase D, Nutzerwunsch 30.12.2026).

Rein informative, best-effort Erkennung, ob die aktuell installierte ffmpeg-
Binärdatei Hardware-Decoding nutzen *kann* (NVDEC bei Nvidia, VAAPI bei
Intel/AMD) — niemals Pflicht, niemals stillschweigend als aktiv behauptet,
wenn sie es nicht ist (AGENTS.md: keine Vortäuschung). Der Container kann
Hardware-Zugriff weder selbst anfragen noch Treiber installieren; das bleibt
host-seitige Docker-Konfiguration (NVIDIA Container Toolkit bzw.
/dev/dri-Mapping, siehe examples/compose.example.yml). Diese Erkennung prüft
nur, ob das bereits durchgereicht wurde.

Gleiche Sicherheitsregeln wie metadata_extractor.py/fingerprint_extractor.py:
keine Shell-Interpolation (Argumentliste), begrenzte Timeouts, keine
dauerhaften Testdateien (temporäres Verzeichnis, danach gelöscht).
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

AccelMethod = Literal["nvdec", "vaapi"]

# ffmpeg-interner Name für "-hwaccel" je Methode (auch für scanner.py/
# fingerprint_extractor.py, die das erkannte GpuCapability.method in diesen
# Wert übersetzen müssen, bevor sie ihn an ffmpeg übergeben).
FFMPEG_HWACCEL_NAME: dict[AccelMethod, str] = {"nvdec": "cuda", "vaapi": "vaapi"}


@dataclass(frozen=True)
class GpuCapability:
    available: bool
    method: AccelMethod | None
    detail: str


def _run(cmd: list[str], timeout_s: int) -> subprocess.CompletedProcess[bytes] | None:
    try:
        return subprocess.run(  # noqa: S603 - Argumentliste, kein Shell
            cmd, capture_output=True, timeout=timeout_s, check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def _ffmpeg_hwaccels(timeout_s: int = 5) -> list[str]:
    """Von dieser ffmpeg-Installation unterstützte `-hwaccel`-Werte. Leere
    Liste bei jedem Fehler (kein ffmpeg, Timeout, ...) — nie werfen."""
    proc = _run(["ffmpeg", "-hide_banner", "-hwaccels"], timeout_s)
    if proc is None or proc.returncode != 0:
        return []
    lines = [line.strip() for line in proc.stdout.decode("utf-8", errors="replace").splitlines()]
    # Erste Zeile ist die Überschrift ("Hardware acceleration methods:").
    return [line for line in lines[1:] if line]


def _nvidia_present(timeout_s: int) -> bool:
    if not list(Path("/dev").glob("nvidia*")):
        return False
    proc = _run(["nvidia-smi", "-L"], timeout_s)
    return proc is not None and proc.returncode == 0


def _vaapi_device_present() -> bool:
    dri = Path("/dev/dri")
    if not dri.is_dir():
        return False
    return any(dri.glob("renderD*"))


def _hwaccel_decode_smoke_test(method: AccelMethod, timeout_s: int) -> bool:
    """Echter, kleiner Testdecode: erst ein winziges, rein synthetisch per
    ffmpeg-lavfi erzeugtes Einzelbild software-kodieren (keine echten
    Nutzerdaten, kein mitgeliefertes Sample nötig), dann genau das mit dem
    zu prüfenden `-hwaccel`-Flag wieder dekodieren. Deckt den in der Praxis
    häufigen Fall ab, dass Gerätedateien zwar sichtbar sind, dem Container
    aber die passenden Treiberbibliotheken fehlen (unvollständiges
    GPU-Passthrough) — Geräteprüfung allein würde das fälschlich als
    verfügbar melden."""
    ffmpeg_name = FFMPEG_HWACCEL_NAME[method]
    with tempfile.TemporaryDirectory(prefix="mdi_gpu_probe_") as tmp_dir:
        sample = Path(tmp_dir) / "sample.mp4"
        encode = _run(
            [
                "ffmpeg", "-hide_banner", "-v", "error",
                "-f", "lavfi", "-i", "testsrc=size=64x64:rate=1:duration=1",
                "-frames:v", "1", "-y", str(sample),
            ],
            timeout_s,
        )
        if encode is None or encode.returncode != 0 or not sample.exists():
            return False
        out = Path(tmp_dir) / "out.jpg"
        decode = _run(
            ["ffmpeg", "-hide_banner", "-v", "error", "-hwaccel", ffmpeg_name, "-i", str(sample), "-frames:v", "1", "-y", str(out)],
            timeout_s,
        )
        return decode is not None and decode.returncode == 0 and out.exists()


def detect_gpu_capability(mode: str | None = None, timeout_s: int = 8) -> GpuCapability:
    """`mode`: `auto` (Default, aus `MDI_GPU_ACCEL`) | `off` | `nvdec` | `vaapi`.
    `off` überspringt jede Erkennung (Regressionstest/bewusstes Abschalten)."""
    if mode is None:
        mode = os.environ.get("MDI_GPU_ACCEL", "auto").strip().lower()
    if mode == "off":
        return GpuCapability(
            available=False, method=None, detail="GPU-Beschleunigung per MDI_GPU_ACCEL=off deaktiviert"
        )

    hwaccels = _ffmpeg_hwaccels(timeout_s)
    if not hwaccels:
        return GpuCapability(
            available=False,
            method=None,
            detail="ffmpeg nicht gefunden, zu alt oder Abfrage fehlgeschlagen (keine Hwaccel-Liste erhalten)",
        )

    candidates: list[AccelMethod] = [mode] if mode in ("nvdec", "vaapi") else ["nvdec", "vaapi"]  # type: ignore[list-item]
    skipped: list[str] = []
    for method in candidates:
        ffmpeg_name = FFMPEG_HWACCEL_NAME[method]
        if ffmpeg_name not in hwaccels:
            skipped.append(f"{method}: ffmpeg unterstützt kein '{ffmpeg_name}'")
            continue
        device_present = _nvidia_present(timeout_s) if method == "nvdec" else _vaapi_device_present()
        if not device_present:
            skipped.append(f"{method}: kein passendes Gerät durchgereicht")
            continue
        if not _hwaccel_decode_smoke_test(method, timeout_s):
            skipped.append(f"{method}: Testdecode fehlgeschlagen (Gerät sichtbar, aber nicht nutzbar)")
            continue
        return GpuCapability(available=True, method=method, detail=f"{method} erkannt und per Testdecode bestätigt")

    return GpuCapability(available=False, method=None, detail="; ".join(skipped) or "keine Hardware-Beschleunigung nutzbar")
