"""Pfad- und Mount-Sicherheit für Scan-Wurzeln.

Unverhandelbare Regeln (siehe AGENTS.md Abschnitt 2):
- Nur explizit konfigurierte Wurzeln unterhalb von `scan_base` (/scan) sind erreichbar.
- Verzeichnissymlinks werden nicht verfolgt, Dateisymlinks nicht geöffnet.
- Kein Schreibzugriff, kein Schreibtest auf Quellmedien.
- Nicht bestätigter Read-only-Mount führt zu "fail closed" (Root gilt als nicht nutzbar),
  außer die Umgebungsvariable MDI_ALLOW_UNVERIFIED_RO ist für lokale Entwicklung/Tests gesetzt.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings


class PathSafetyError(ValueError):
    pass


@dataclass
class DirEntryInfo:
    name: str
    is_dir: bool
    is_symlink: bool


def _allow_unverified_ro() -> bool:
    return os.environ.get("MDI_ALLOW_UNVERIFIED_RO", "").strip().lower() in {"1", "true", "yes"}


def resolve_root_path(container_path: str) -> Path:
    """Löst einen konfigurierten Root-Pfad auf und stellt sicher, dass er unter scan_base liegt."""
    settings = get_settings()
    raw = Path(container_path)
    # Path.is_absolute() is False for POSIX-style "/..." paths on Windows
    # (no drive letter). Scan paths are always POSIX-style container paths
    # (production target is Linux/Docker), so also accept a leading slash
    # explicitly rather than relying on is_absolute() alone.
    if not raw.is_absolute() and not container_path.startswith(("/", "\\")):
        raise PathSafetyError("container_path muss absolut sein")
    if os.path.islink(raw):
        raise PathSafetyError("container_path darf selbst kein Symlink sein")
    try:
        resolved = raw.resolve(strict=True)
    except OSError as exc:
        raise PathSafetyError(f"container_path nicht erreichbar: {exc}") from exc
    scan_base = settings.scan_base
    try:
        resolved.relative_to(scan_base)
    except ValueError as exc:
        raise PathSafetyError(f"container_path muss unterhalb von {scan_base} liegen") from exc
    if not resolved.is_dir():
        raise PathSafetyError("container_path ist kein Verzeichnis")
    return resolved


def check_mount_readonly(path: Path) -> tuple[bool | None, str]:
    """Prüft anhand /proc/self/mountinfo, ob der Mount für `path` read-only ist.

    Gibt (True/False/None, Detailtext) zurück. None bedeutet "nicht bestätigbar".
    """
    mountinfo_path = Path("/proc/self/mountinfo")
    if not mountinfo_path.exists():
        return None, "nicht bestätigbar (keine /proc/self/mountinfo verfügbar)"

    best_match_len = -1
    best_ro: bool | None = None
    best_mountpoint = ""
    target = str(path)
    try:
        with mountinfo_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.strip().split(" ")
                if "-" not in parts:
                    continue
                sep_index = parts.index("-")
                pre = parts[:sep_index]
                if len(pre) < 6:
                    continue
                mount_point = pre[4]
                options = pre[5]
                if target == mount_point or target.startswith(mount_point.rstrip("/") + "/"):
                    if len(mount_point) > best_match_len:
                        best_match_len = len(mount_point)
                        best_ro = "ro" in options.split(",")
                        best_mountpoint = mount_point
    except OSError:
        return None, "nicht bestätigbar (mountinfo nicht lesbar)"

    if best_match_len < 0:
        return None, "nicht bestätigbar (kein passender Mount gefunden)"
    return best_ro, f"Mount {best_mountpoint}: {'read-only' if best_ro else 'read-write'}"


def validate_root_is_usable(container_path: str) -> tuple[Path, str, str]:
    """Vollständige Root-Validierung für POST/PATCH/validate.

    Rückgabe: (resolved_path, status, message). status in
    {"ok", "unconfirmed_ro", "error"}.
    """
    try:
        resolved = resolve_root_path(container_path)
    except PathSafetyError as exc:
        return Path(container_path), "error", str(exc)

    is_ro, detail = check_mount_readonly(resolved)
    if is_ro is False:
        return resolved, "error", f"Mount ist beschreibbar, Root wird nicht freigegeben: {detail}"
    if is_ro is None:
        if _allow_unverified_ro():
            return resolved, "unconfirmed_ro", (
                f"{detail} — MDI_ALLOW_UNVERIFIED_RO aktiv (nur Entwicklung/Test)"
            )
        return resolved, "error", f"Read-only-Status nicht bestätigbar, fail-closed: {detail}"
    return resolved, "ok", detail


def validate_root_cleanup_mount(container_path: str) -> tuple[Path, str, str]:
    """Prüft, ob der Mount einer Root für die Aufräumfunktion freigegeben werden darf.

    Spiegelbild von `validate_root_is_usable`: dort wird ein beschreibbarer Mount
    abgelehnt (fail-closed für Scan-Zwecke), hier wird er verlangt. Ein
    unbestätigbarer ("None") Status gilt hier als Ablehnung, nicht als Freigabe —
    sonst könnte ein versehentlich beschreibbarer Mount unbemerkt durchrutschen.
    """
    try:
        resolved = resolve_root_path(container_path)
    except PathSafetyError as exc:
        return Path(container_path), "error", str(exc)

    is_ro, detail = check_mount_readonly(resolved)
    if is_ro is True:
        return resolved, "error", f"Mount ist read-only, Aufräumen nicht möglich: {detail}"
    if is_ro is None:
        return resolved, "error", f"Beschreibbarkeit nicht bestätigbar, fail-closed: {detail}"
    return resolved, "ok", detail


def resolve_quarantine_dir(raw_path: Path) -> tuple[Path | None, str]:
    """Validiert das konfigurierte Quarantäneverzeichnis (MDI_QUARANTINE_DIR).

    Anders als bei Scan-Roots MUSS dieser Pfad beschreibbar sein. Bei jedem
    Problem (nicht erreichbar, Symlink, read-only) wird None zurückgegeben statt
    eine Exception zu werfen — die Aufräumfunktion bleibt dann einfach
    deaktiviert (fail-closed), statt den App-Start zu verhindern.
    """
    if os.path.islink(raw_path):
        return None, "Quarantäneverzeichnis darf kein Symlink sein"
    try:
        resolved = raw_path.resolve(strict=True)
    except OSError as exc:
        return None, f"Quarantäneverzeichnis nicht erreichbar: {exc}"
    if not resolved.is_dir():
        return None, "Quarantäneverzeichnis ist kein Verzeichnis"
    is_ro, detail = check_mount_readonly(resolved)
    if is_ro is True:
        return None, f"Quarantäneverzeichnis ist read-only: {detail}"
    probe = resolved / ".mdi-write-check"
    try:
        probe.write_text("", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return None, f"Quarantäneverzeichnis nicht beschreibbar: {exc}"
    return resolved, f"ok ({detail})"


def iter_dir_safe(dir_path: Path) -> list[DirEntryInfo]:
    """Listet ein Verzeichnis ohne Symlinks zu verfolgen oder zu öffnen."""
    entries: list[DirEntryInfo] = []
    with os.scandir(dir_path) as it:
        for entry in it:
            try:
                is_symlink = entry.is_symlink()
                is_dir = entry.is_dir(follow_symlinks=False) and not is_symlink
            except OSError:
                continue
            entries.append(DirEntryInfo(name=entry.name, is_dir=is_dir, is_symlink=is_symlink))
    return entries


def validate_relative_browse_path(root_resolved: Path, relative_path: str) -> Path:
    """Validiert einen clientseitig übergebenen relativen Pfad für den Verzeichnisbrowser."""
    if relative_path in ("", "."):
        return root_resolved
    candidate = Path(relative_path)
    if (
        candidate.is_absolute()
        or candidate.drive
        or relative_path.startswith(("/", "\\"))
        or ".." in candidate.parts
        or "\x00" in relative_path
    ):
        raise PathSafetyError("Ungültiger relativer Pfad")
    target = (root_resolved / candidate)
    if os.path.islink(target):
        raise PathSafetyError("Symlinks werden nicht verfolgt")
    resolved_target = target.resolve(strict=True)
    try:
        resolved_target.relative_to(root_resolved)
    except ValueError as exc:
        raise PathSafetyError("Pfad verlässt die Root") from exc
    if not resolved_target.is_dir():
        raise PathSafetyError("Pfad ist kein Verzeichnis")
    return resolved_target


def safe_walk(root_resolved: Path):
    """Generator über (dir_path, [(name, stat_result)]) ohne Symlinks zu verfolgen/öffnen.

    Jeder besuchte Verzeichnispfad wird erneut gegen `root_resolved` geprüft, um
    TOCTOU-Umbenennungen/Race-Conditions während eines laufenden Scans zu begrenzen.
    """
    stack = [root_resolved]
    while stack:
        current = stack.pop()
        try:
            resolved_current = current.resolve(strict=True)
            resolved_current.relative_to(root_resolved)
        except (OSError, ValueError):
            continue
        try:
            entries = iter_dir_safe(current)
        except OSError:
            continue
        files: list[tuple[str, os.stat_result]] = []
        for entry in entries:
            entry_path = current / entry.name
            if entry.is_symlink:
                continue  # Datei- und Verzeichnissymlinks: nie öffnen/verfolgen
            if entry.is_dir:
                stack.append(entry_path)
                continue
            try:
                st = entry_path.stat(follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue  # nur reguläre Dateien
            files.append((entry.name, st))
        if files:
            yield current, files
