from __future__ import annotations

import hashlib
import os
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


class HashError(Exception):
    pass


def stat_signature(size_bytes: int, mtime_ns: int) -> str:
    return f"{size_bytes}:{mtime_ns}"


def compute_partial_hash(path: Path, size_bytes: int, sample_bytes: int) -> str:
    """SHA-256 über die ersten und letzten `sample_bytes` Bytes (keine Doppelung bei kleinen Dateien)."""
    hasher = hashlib.sha256()
    if os.path.islink(path):
        raise HashError("Symlink wird nicht geöffnet")
    with open(path, "rb") as fh:
        if size_bytes <= sample_bytes * 2:
            hasher.update(fh.read())
        else:
            hasher.update(fh.read(sample_bytes))
            fh.seek(max(0, size_bytes - sample_bytes))
            hasher.update(fh.read(sample_bytes))
    return hasher.hexdigest()


def compute_full_hash(path: Path, expected_size: int | None = None) -> str:
    """Streamender SHA-256 über die gesamte Datei. Prüft, dass sich die Größe nicht ändert."""
    hasher = hashlib.sha256()
    if os.path.islink(path):
        raise HashError("Symlink wird nicht geöffnet")
    total_read = 0
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
            total_read += len(chunk)
    if expected_size is not None and total_read != expected_size:
        raise HashError("Datei hat sich während des Hashvorgangs geändert (Größe abweichend)")
    return hasher.hexdigest()


def bytes_equal(path_a: Path, path_b: Path) -> bool:
    """Vollständiger paarweiser Bytevergleich (nur für byteidentisch-Nachweis)."""
    if os.path.islink(path_a) or os.path.islink(path_b):
        raise HashError("Symlink wird nicht geöffnet")
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        while True:
            chunk_a = fa.read(CHUNK_SIZE)
            chunk_b = fb.read(CHUNK_SIZE)
            if chunk_a != chunk_b:
                return False
            if not chunk_a:
                return True
