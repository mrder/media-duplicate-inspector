"""Sichere Extraktion technischer Metadaten (Phase B, Slice 1).

ffprobe für Video/Audio, Pillow für Bilder. Unverhandelbare Regeln
(siehe AGENTS.md Abschnitt 2): keine Shell-Interpolation, begrenzte
Timeouts/Ausgabegröße/Bildpixelzahl, ffprobe-JSON als untrusted Input
behandeln, keine erfundenen Werte (fehlend bleibt None), Symlinks nicht
öffnen, HDR/Bitrate nur wenn tatsächlich von ffprobe gemeldet.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

ALGORITHM_VERSION = "v1"

_LOSSLESS_AUDIO_CODECS = {"flac", "alac", "pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "wavpack", "tta", "ape"}
_LOSSY_AUDIO_CODECS = {"mp3", "aac", "opus", "vorbis", "ac3", "eac3", "wmav1", "wmav2", "mp2"}
_HDR_TRANSFERS = {"smpte2084": "hdr10", "arib-std-b67": "hlg"}


class MetadataExtractionError(Exception):
    pass


@dataclass
class MediaResult:
    kind: str  # video|image|audio|unsupported
    source: str  # ffprobe|pillow
    status: str = "ok"  # ok|error|unsupported
    error_message: str | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    fps_num: int | None = None
    fps_den: int | None = None
    video_codec: str | None = None
    container: str | None = None
    bitrate_bps: int | None = None
    bit_depth: int | None = None
    audio_codec: str | None = None
    audio_channels: int | None = None
    audio_languages: list[str] = field(default_factory=list)
    subtitle_languages: list[str] = field(default_factory=list)
    hdr_hint: str | None = None
    image_format: str | None = None
    has_alpha: bool | None = None
    is_animated: bool | None = None
    exif_taken_at: str | None = None  # ISO 8601 String, nur wenn plausibel geparst
    sample_rate_hz: int | None = None
    lossless: bool | None = None


def _error(kind: str, source: str, message: str) -> MediaResult:
    return MediaResult(kind=kind, source=source, status="error", error_message=message[:1000])


def _rational(value: str | None) -> tuple[int | None, int | None]:
    if not value or "/" not in value:
        return None, None
    num_s, _, den_s = value.partition("/")
    try:
        num, den = int(num_s), int(den_s)
    except ValueError:
        return None, None
    if den == 0:
        return None, None
    return num, den


def _int_or_none(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def extract_video_audio(path: Path, timeout_s: int, max_output_bytes: int) -> MediaResult:
    """Ruft ffprobe als Argumentliste auf (keine Shell), parst die JSON-Ausgabe defensiv."""
    if os.path.islink(path):
        return _error("unsupported", "ffprobe", "Symlink wird nicht geöffnet")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(  # noqa: S603 - Argumentliste, kein Shell, keine Nutzereingabe interpoliert
            cmd, capture_output=True, timeout=timeout_s, check=False,
        )
    except FileNotFoundError:
        return _error("unsupported", "ffprobe", "ffprobe nicht installiert")
    except subprocess.TimeoutExpired:
        return _error("unsupported", "ffprobe", f"Timeout nach {timeout_s}s")
    except OSError as exc:
        return _error("unsupported", "ffprobe", f"Prozessfehler: {exc}")

    if len(proc.stdout) > max_output_bytes:
        return _error("unsupported", "ffprobe", "ffprobe-Ausgabe überschreitet Limit")
    if proc.returncode != 0:
        stderr_text = proc.stderr.decode("utf-8", errors="replace")
        return _error("unsupported", "ffprobe", f"ffprobe returncode {proc.returncode}: {stderr_text}")

    try:
        data = json.loads(proc.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        return _error("unsupported", "ffprobe", f"ffprobe-JSON ungültig: {exc}")

    if not isinstance(data, dict):
        return _error("unsupported", "ffprobe", "ffprobe-JSON hat unerwartete Form")

    raw_fmt = data.get("format")
    fmt = raw_fmt if isinstance(raw_fmt, dict) else {}
    raw_streams = data.get("streams")
    streams = raw_streams if isinstance(raw_streams, list) else []

    video_stream = None
    audio_streams: list[dict] = []
    subtitle_streams: list[dict] = []
    for s in streams:
        if not isinstance(s, dict):
            continue
        codec_type = s.get("codec_type")
        raw_disposition = s.get("disposition")
        disposition = raw_disposition if isinstance(raw_disposition, dict) else {}
        if codec_type == "video" and not disposition.get("attached_pic"):
            if video_stream is None:
                video_stream = s
        elif codec_type == "audio":
            audio_streams.append(s)
        elif codec_type == "subtitle":
            subtitle_streams.append(s)

    duration_s = fmt.get("duration")
    try:
        duration_ms = int(float(duration_s) * 1000) if duration_s is not None else None
    except (TypeError, ValueError):
        duration_ms = None

    container = fmt.get("format_name")
    format_bitrate = _int_or_none(fmt.get("bit_rate"))

    audio_languages = []
    for a in audio_streams:
        raw_tags = a.get("tags")
        tags = raw_tags if isinstance(raw_tags, dict) else {}
        lang = tags.get("language")
        if lang and lang not in audio_languages:
            audio_languages.append(lang)
    subtitle_languages = []
    for sub in subtitle_streams:
        raw_sub_tags = sub.get("tags")
        sub_tags = raw_sub_tags if isinstance(raw_sub_tags, dict) else {}
        lang = sub_tags.get("language")
        if lang and lang not in subtitle_languages:
            subtitle_languages.append(lang)

    primary_audio = audio_streams[0] if audio_streams else None

    if video_stream is not None:
        fps_num, fps_den = _rational(video_stream.get("r_frame_rate"))
        transfer = video_stream.get("color_transfer")
        hdr_hint = _HDR_TRANSFERS.get(transfer) if isinstance(transfer, str) else None
        return MediaResult(
            kind="video",
            source="ffprobe",
            duration_ms=duration_ms,
            width=_int_or_none(video_stream.get("width")),
            height=_int_or_none(video_stream.get("height")),
            fps_num=fps_num,
            fps_den=fps_den,
            video_codec=video_stream.get("codec_name"),
            container=container,
            bitrate_bps=_int_or_none(video_stream.get("bit_rate")) or format_bitrate,
            bit_depth=_int_or_none(video_stream.get("bits_per_raw_sample")),
            audio_codec=primary_audio.get("codec_name") if primary_audio else None,
            audio_channels=_int_or_none(primary_audio.get("channels")) if primary_audio else None,
            audio_languages=audio_languages,
            subtitle_languages=subtitle_languages,
            hdr_hint=hdr_hint,
        )

    if primary_audio is not None:
        codec_name = primary_audio.get("codec_name")
        lossless: bool | None = None
        if isinstance(codec_name, str):
            if codec_name in _LOSSLESS_AUDIO_CODECS:
                lossless = True
            elif codec_name in _LOSSY_AUDIO_CODECS:
                lossless = False
        return MediaResult(
            kind="audio",
            source="ffprobe",
            duration_ms=duration_ms,
            audio_codec=codec_name,
            audio_channels=_int_or_none(primary_audio.get("channels")),
            sample_rate_hz=_int_or_none(primary_audio.get("sample_rate")),
            bit_depth=_int_or_none(primary_audio.get("bits_per_raw_sample")),
            bitrate_bps=_int_or_none(primary_audio.get("bit_rate")) or format_bitrate,
            lossless=lossless,
            container=container,
            audio_languages=audio_languages,
        )

    return _error("unsupported", "ffprobe", "Keine verwertbaren Video-/Audiostreams gefunden")


def _parse_exif_date(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        # EXIF-Format: "YYYY:MM:DD HH:MM:SS"
        date_part, _, time_part = value.strip().partition(" ")
        year, month, day = date_part.split(":")
        hour, minute, second = time_part.split(":")
        from datetime import datetime

        dt = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second))
        return dt.isoformat()
    except (ValueError, IndexError):
        return None


def extract_image(path: Path, max_pixels: int) -> MediaResult:
    if os.path.islink(path):
        return _error("unsupported", "pillow", "Symlink wird nicht geöffnet")

    original_max_pixels = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = max_pixels
        try:
            with Image.open(path) as img:
                img.load()  # löst DecompressionBombError/UnidentifiedImageError hier aus
                original_format = img.format
                is_animated = bool(getattr(img, "is_animated", False))
                has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
                exif_taken_at = None
                try:
                    exif = img.getexif()
                    date_tag_id = next(
                        (k for k, v in ExifTags.TAGS.items() if v == "DateTimeOriginal"), 36867
                    )
                    if exif and date_tag_id in exif:
                        exif_taken_at = _parse_exif_date(exif[date_tag_id])
                except Exception:  # noqa: BLE001 - EXIF-Parsing ist untrusted, nie fatal
                    exif_taken_at = None

                transposed = ImageOps.exif_transpose(img)
                oriented = transposed if transposed is not None else img
                width, height = oriented.size
        except Image.DecompressionBombError as exc:
            return _error("unsupported", "pillow", f"Bild zu groß (Limit {max_pixels} Pixel): {exc}")
        except UnidentifiedImageError as exc:
            return _error("unsupported", "pillow", f"Kein erkennbares Bildformat: {exc}")
        except OSError as exc:
            return _error("unsupported", "pillow", f"Bild nicht lesbar: {exc}")
    finally:
        Image.MAX_IMAGE_PIXELS = original_max_pixels

    return MediaResult(
        kind="image",
        source="pillow",
        width=width,
        height=height,
        image_format=original_format,
        has_alpha=has_alpha,
        is_animated=is_animated,
        exif_taken_at=exif_taken_at,
    )
