"""Grobe, erweiterungsbasierte Medienart-Klassifikation (Heuristik, Phase A).

Keine Inhaltsanalyse. Dient nur der UI-Gruppierung/Filterung, nicht als Beweis.
"""

from __future__ import annotations

VIDEO_EXT = {
    "mkv", "mp4", "avi", "mov", "wmv", "m4v", "ts", "m2ts", "webm", "flv", "mpg", "mpeg",
    "3gp", "mts", "m2v", "vob", "ogv",
}
IMAGE_EXT = {
    "jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif", "webp", "heic", "heif", "raw", "cr2", "nef",
    "cr3", "arw", "dng", "orf", "rw2", "avif", "jxl",
}
AUDIO_EXT = {
    "mp3", "flac", "wav", "aac", "ogg", "opus", "m4a", "wma", "alac", "ape",
    "aiff", "aif", "dsf", "mka",
}


def classify(extension: str) -> str:
    ext = extension.lower().lstrip(".")
    if ext in VIDEO_EXT:
        return "video"
    if ext in IMAGE_EXT:
        return "image"
    if ext in AUDIO_EXT:
        return "audio"
    return "other"
