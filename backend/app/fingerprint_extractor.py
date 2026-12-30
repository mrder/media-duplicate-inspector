"""Perzeptuelle Fingerprint-Extraktion (Phase D).

Bild: direkter pHash über Pillow/ImageHash. Video: ffmpeg extrahiert N
gleichmäßig verteilte Einzelbilder (Zeitpunkte aus der bereits per ffprobe
bekannten Laufzeit, siehe Media.duration_ms), je ein pHash pro Frame; nahezu
einfarbige Frames (Schwarzbild/Letterbox) werden verworfen, nicht ersetzt
(docs/02 §4: "Start/Ende/Schwarzbilder/Letterbox prüfen"). Audio: fpcalc
(Chromaprint) liefert einen rohen Fingerprint (Liste 32-Bit-Ints) über die
ersten `fpcalc_max_length_seconds` Sekunden.

Gleiche Sicherheitsregeln wie metadata_extractor.py: keine Shell-Interpolation
(Argumentliste), begrenzte Timeouts/Ausgabegröße, Symlinks nicht öffnen,
fehlende Werte bleiben None statt erfunden, keine dauerhaften Bildkopien
(Frames landen in einem temporären Verzeichnis und werden danach gelöscht).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import imagehash
from PIL import Image, ImageStat, UnidentifiedImageError

ALGORITHM_VERSION = "v1"


@dataclass
class FrameHash:
    t_ms: int
    phash_hex: str


@dataclass
class FingerprintResult:
    kind: str  # image|video|audio
    status: str = "ok"  # ok|error|unsupported
    error_message: str | None = None
    phash_hex: str | None = None
    frame_hashes: list[FrameHash] = field(default_factory=list)
    sampled_duration_ms: int | None = None
    chroma_raw: list[int] = field(default_factory=list)
    chroma_duration_s: float | None = None


def _error(kind: str, message: str) -> FingerprintResult:
    return FingerprintResult(kind=kind, status="error", error_message=message[:1000])


def _phash_hex_of_image(path: Path, max_pixels: int) -> str:
    """Wirft bei nicht lesbarem Bild; Aufrufer entscheidet über den Fehlerstatus."""
    original_max_pixels = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = max_pixels
        with Image.open(path) as img:
            img.load()
            return str(imagehash.phash(img))
    finally:
        Image.MAX_IMAGE_PIXELS = original_max_pixels


def extract_image_fingerprint(path: Path, max_pixels: int) -> FingerprintResult:
    if os.path.islink(path):
        return _error("image", "Symlink wird nicht geöffnet")
    try:
        phash_hex = _phash_hex_of_image(path, max_pixels)
    except Image.DecompressionBombError as exc:
        return _error("image", f"Bild zu groß (Limit {max_pixels} Pixel): {exc}")
    except UnidentifiedImageError as exc:
        return _error("image", f"Kein erkennbares Bildformat: {exc}")
    except OSError as exc:
        return _error("image", f"Bild nicht lesbar: {exc}")
    return FingerprintResult(kind="image", phash_hex=phash_hex)


def _is_near_solid(path: Path, min_stddev: float) -> bool:
    """Schwarzbild-/Standbild-Filter: nahezu einfarbige Frames liefern keinen
    brauchbaren Hash (jedes Schwarzbild hätte denselben pHash wie jedes andere)."""
    with Image.open(path) as img:
        gray = img.convert("L")
        stat = ImageStat.Stat(gray)
        return stat.stddev[0] < min_stddev


def _extract_one_frame(
    video_path: Path, out_path: Path, t_seconds: float, timeout_s: int, hwaccel: str | None = None
) -> tuple[bool, str | None]:
    cmd = ["ffmpeg", "-v", "error"]
    if hwaccel:
        cmd += ["-hwaccel", hwaccel]
    cmd += [
        "-ss", f"{t_seconds:.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-vf", "scale=320:-1",
        "-y",
        str(out_path),
    ]
    try:
        proc = subprocess.run(  # noqa: S603 - Argumentliste, kein Shell
            cmd, capture_output=True, timeout=timeout_s, check=False,
        )
    except FileNotFoundError:
        return False, "ffmpeg nicht installiert"
    except subprocess.TimeoutExpired:
        return False, f"Timeout nach {timeout_s}s"
    except OSError as exc:
        return False, f"Prozessfehler: {exc}"
    if proc.returncode != 0 or not out_path.exists():
        stderr_text = proc.stderr.decode("utf-8", errors="replace")
        return False, f"ffmpeg returncode {proc.returncode}: {stderr_text}"[:500]
    return True, None


def extract_video_fingerprint(
    path: Path,
    duration_ms: int | None,
    frame_count: int,
    frame_timeout_s: int,
    min_frame_stddev: float,
    hwaccel: str | None = None,
) -> FingerprintResult:
    if os.path.islink(path):
        return _error("video", "Symlink wird nicht geöffnet")
    if not duration_ms or duration_ms <= 0:
        return _error("video", "Keine Laufzeit bekannt (Metadaten zuerst erforderlich)")

    duration_s = duration_ms / 1000.0
    # Innere 80% der Laufzeit abtasten (10%..90%): Vor-/Abspann/Logos an den
    # Rändern sind unterschiedlicher zwischen Veröffentlichungen als die
    # eigentliche Szene (docs/02 §4: "Start/Ende... prüfen").
    fractions = [0.1 + 0.8 * i / max(1, frame_count - 1) for i in range(frame_count)]
    timestamps_s = [duration_s * f for f in fractions]

    frame_hashes: list[FrameHash] = []
    last_error: str | None = None
    with tempfile.TemporaryDirectory(prefix="mdi_fp_") as tmp_dir:
        for idx, t_s in enumerate(timestamps_s):
            out_path = Path(tmp_dir) / f"frame_{idx:03d}.jpg"
            ok, err = _extract_one_frame(path, out_path, t_s, frame_timeout_s, hwaccel)
            if not ok and hwaccel:
                # Automatischer Software-Fallback (Nutzerwunsch 30.12.2026,
                # GPU-Erkennung): Hwaccel kann für einzelne Dateien/Codecs
                # scheitern, obwohl die Erkennung grundsätzlich positiv war
                # (app/gpu_accel.py) — nie als harten Scan-Fehler zählen,
                # einfach den langsameren Software-Pfad für diesen Frame nutzen.
                ok, err = _extract_one_frame(path, out_path, t_s, frame_timeout_s, None)
            if not ok:
                last_error = err
                continue
            try:
                if _is_near_solid(out_path, min_frame_stddev):
                    continue
                phash_hex = str(imagehash.phash(Image.open(out_path)))
            except (UnidentifiedImageError, OSError) as exc:
                last_error = f"Frame nicht lesbar: {exc}"
                continue
            frame_hashes.append(FrameHash(t_ms=int(t_s * 1000), phash_hex=phash_hex))

    if not frame_hashes:
        return _error("video", last_error or "Keine verwertbaren Frames extrahiert")

    return FingerprintResult(
        kind="video",
        frame_hashes=frame_hashes,
        sampled_duration_ms=duration_ms,
    )


def extract_audio_fingerprint(path: Path, timeout_s: int, max_length_s: int) -> FingerprintResult:
    if os.path.islink(path):
        return _error("audio", "Symlink wird nicht geöffnet")

    cmd = ["fpcalc", "-raw", "-json", "-length", str(max_length_s), str(path)]
    try:
        proc = subprocess.run(  # noqa: S603 - Argumentliste, kein Shell
            cmd, capture_output=True, timeout=timeout_s, check=False,
        )
    except FileNotFoundError:
        return _error("audio", "fpcalc nicht installiert")
    except subprocess.TimeoutExpired:
        return _error("audio", f"Timeout nach {timeout_s}s")
    except OSError as exc:
        return _error("audio", f"Prozessfehler: {exc}")

    if proc.returncode != 0:
        stderr_text = proc.stderr.decode("utf-8", errors="replace")
        return _error("audio", f"fpcalc returncode {proc.returncode}: {stderr_text}")

    try:
        data = json.loads(proc.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        return _error("audio", f"fpcalc-JSON ungültig: {exc}")
    if not isinstance(data, dict):
        return _error("audio", "fpcalc-JSON hat unerwartete Form")

    raw = data.get("fingerprint")
    duration = data.get("duration")
    if not isinstance(raw, list) or not raw or not all(isinstance(v, int) for v in raw):
        return _error("audio", "fpcalc lieferte keinen rohen Integer-Fingerprint")
    try:
        duration_s = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration_s = None

    return FingerprintResult(kind="audio", chroma_raw=raw, chroma_duration_s=duration_s)
