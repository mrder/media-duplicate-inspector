"""Vorschaubild für die Vergleichsmatrix (Bild-Thumbnail / Video-Einzelframe).

Rein lesend (AGENTS.md Abschnitt 2): erzeugt bei jeder Anfrage neu aus der
Quelldatei, speichert nichts dauerhaft. Gleiche Sicherheitsregeln wie
metadata_extractor.py: keine Shell-Interpolation, Argumentliste, Timeout,
Symlinks werden nicht geöffnet.
"""

from __future__ import annotations

import io
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

THUMBNAIL_MAX_DIM = 480
# Für das Vergleichsbild-Popup (Großbild/Side-by-side): weiterhin serverseitig
# gedeckelt, nie das Originalbild unbegrenzt ausliefern (AGENTS.md Abschnitt 2),
# aber groß genug für eine sinnvolle Detailprüfung am Bildschirm.
THUMBNAIL_LARGE_DIM = 1600


class ThumbnailError(Exception):
    pass


def render_image_thumbnail(path: Path, max_pixels: int, max_dim: int = THUMBNAIL_MAX_DIM) -> bytes:
    if os.path.islink(path):
        raise ThumbnailError("Symlink wird nicht geöffnet")

    original_max_pixels = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = max_pixels
        try:
            with Image.open(path) as img:
                img.load()
                transposed = ImageOps.exif_transpose(img)
                oriented = (transposed if transposed is not None else img).convert("RGB")
        except Image.DecompressionBombError as exc:
            raise ThumbnailError(f"Bild zu groß (Limit {max_pixels} Pixel): {exc}") from exc
        except UnidentifiedImageError as exc:
            raise ThumbnailError(f"Kein erkennbares Bildformat: {exc}") from exc
        except OSError as exc:
            raise ThumbnailError(f"Bild nicht lesbar: {exc}") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = original_max_pixels

    oriented.thumbnail((max_dim, max_dim))
    buf = io.BytesIO()
    oriented.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def _run_ffmpeg_frame(path: Path, seek_seconds: float, max_dim: int, timeout_s: int) -> bytes | None:
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-ss", str(seek_seconds),
        "-i", str(path),
        "-frames:v", "1",
        "-vf", f"scale={max_dim}:-2",
        "-f", "image2", "-c:v", "mjpeg",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(  # noqa: S603 - Argumentliste, kein Shell, keine Nutzereingabe interpoliert
            cmd, capture_output=True, timeout=timeout_s, check=False,
        )
    except FileNotFoundError as exc:
        raise ThumbnailError("ffmpeg nicht installiert") from exc
    except subprocess.TimeoutExpired as exc:
        raise ThumbnailError(f"Timeout nach {timeout_s}s") from exc
    except OSError as exc:
        raise ThumbnailError(f"Prozessfehler: {exc}") from exc

    if proc.returncode != 0 or not proc.stdout:
        return None
    return proc.stdout


def render_video_frame(
    path: Path, timeout_s: int, max_dim: int = THUMBNAIL_MAX_DIM, seek_seconds: float = 2.0,
) -> bytes:
    if os.path.islink(path):
        raise ThumbnailError("Symlink wird nicht geöffnet")

    frame = _run_ffmpeg_frame(path, seek_seconds, max_dim, timeout_s)
    if frame is None:
        # Kurzer Clip (< seek_seconds) -> am Anfang erneut versuchen, statt
        # den Nutzer ohne jede Vorschau dastehen zu lassen.
        frame = _run_ffmpeg_frame(path, 0.0, max_dim, timeout_s)
    if frame is None:
        raise ThumbnailError("Kein Frame extrahierbar")
    return frame
