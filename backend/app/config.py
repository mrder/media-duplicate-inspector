"""Laufzeitkonfiguration.

Phase A liest Grenzwerte optional aus einer YAML-Datei (siehe
examples/config.example.yml) und alle sicherheitsrelevanten Pfade/Secrets aus
Umgebungsvariablen. Scan-Wurzeln werden bewusst nicht aus der YAML-Datei
automatisch übernommen, sondern ausschließlich über die Admin-API/DB
verwaltet (siehe PROJEKTSTATUS.md, Abschnitt Abweichungen).
"""

from __future__ import annotations

import os
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML ist eine Pflichtabhängigkeit
    yaml = None  # type: ignore[assignment]


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


@dataclass
class ScanLimits:
    partial_hash_bytes: int = 65536
    full_hash_algo: str = "sha256"
    heavy_workers: int = 2
    per_root_heavy_workers: int = 1
    max_discover_batch: int = 500
    ffprobe_timeout_seconds: int = 20
    ffprobe_max_output_bytes: int = 2 * 1024 * 1024
    max_image_pixels: int = 64_000_000
    name_candidate_min_score: int = 70
    name_strong_min_score: int = 90
    name_match_top_k: int = 5
    name_match_max_pairs: int = 20_000
    fingerprint_video_frame_count: int = 10
    fingerprint_min_frame_stddev: float = 4.0
    fingerprint_frame_timeout_seconds: int = 20
    fpcalc_timeout_seconds: int = 30
    fpcalc_max_length_seconds: int = 120
    fingerprint_image_min_score: int = 85
    fingerprint_video_min_score: int = 80
    fingerprint_video_min_matched_frames: int = 4
    fingerprint_audio_min_score: int = 85
    fingerprint_match_top_k: int = 5
    fingerprint_match_max_pairs: int = 20_000
    # Phase E: Joblog-Grenzen/Wartung (app/maintenance.py). 0 = deaktiviert,
    # Jobs bleiben für immer stehen.
    job_retention_days: int = 90
    maintenance_interval_hours: int = 24
    default_exclude_globs: list[str] = field(
        default_factory=lambda: [
            "**/appdata/**",
            "**/domains/**",
            "**/system/**",
            "**/.git/**",
            "**/incomplete/**",
            "**/.Trash*/**",
            "**/lost+found/**",
        ]
    )


@dataclass
class ReportSettings:
    csv_delimiter: str = ";"
    decimal_units: bool = False
    hide_gps_exif: bool = True


@dataclass
class Settings:
    data_dir: Path
    scan_base: Path
    sqlite_path: Path
    secrets_dir: Path
    session_secret: str
    cookie_secure: bool
    bootstrap_token_path: Path
    scan: ScanLimits
    reports: ReportSettings
    locale: str = "de-DE"
    timezone: str = "Europe/Berlin"
    # Aufräumfunktion (Quarantäne), siehe AGENTS.md Abschnitt 2 "Eng gefasste
    # Ausnahme": None = Feature global deaktiviert (Standard). Nur über ENV
    # gesetzt, bewusst nicht über YAML/DB, damit das Aktivieren eine bewusste
    # Infrastrukturentscheidung bleibt, keine Laufzeiteinstellung.
    quarantine_dir: Path | None = None


def _load_yaml_defaults(config_path: Path) -> dict[str, Any]:
    if not config_path.exists() or yaml is None:
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        return {}
    return data


def ensure_secret_file(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    value = secrets.token_urlsafe(48)
    path.write_text(value, encoding="utf-8")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass  # Windows/Entwicklungsumgebung: Rechteänderung optional
    return value


_SETTINGS: Settings | None = None


def get_settings() -> Settings:
    global _SETTINGS
    if _SETTINGS is not None:
        return _SETTINGS

    data_dir = Path(os.environ.get("MDI_DATA_DIR", "/config")).resolve()
    scan_base = Path(os.environ.get("MDI_SCAN_BASE", "/scan")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    secrets_dir = data_dir / "secrets"

    config_path = Path(os.environ.get("MDI_CONFIG_PATH", str(data_dir / "config.yml")))
    yaml_defaults = _load_yaml_defaults(config_path)

    scan_cfg = yaml_defaults.get("scan", {}) if isinstance(yaml_defaults.get("scan"), dict) else {}
    reports_cfg = (
        yaml_defaults.get("reports", {}) if isinstance(yaml_defaults.get("reports"), dict) else {}
    )

    session_secret = os.environ.get("MDI_SESSION_SECRET") or ensure_secret_file(
        secrets_dir / "session_secret"
    )

    quarantine_dir_raw = os.environ.get("MDI_QUARANTINE_DIR", "").strip()
    quarantine_dir = Path(quarantine_dir_raw).resolve() if quarantine_dir_raw else None

    settings = Settings(
        data_dir=data_dir,
        scan_base=scan_base,
        sqlite_path=Path(os.environ.get("MDI_SQLITE_PATH", str(data_dir / "mdi.sqlite3"))),
        secrets_dir=secrets_dir,
        session_secret=session_secret,
        cookie_secure=_env_bool("MDI_COOKIE_SECURE", True),
        bootstrap_token_path=secrets_dir / "bootstrap_token",
        scan=ScanLimits(
            partial_hash_bytes=int(scan_cfg.get("partial_hash_bytes", 65536)),
            full_hash_algo=str(scan_cfg.get("full_hash", "sha256")),
            heavy_workers=_env_int("MDI_HEAVY_WORKERS", int(scan_cfg.get("heavy_workers", 2))),
            per_root_heavy_workers=int(scan_cfg.get("per_root_heavy_workers", 1)),
            ffprobe_timeout_seconds=_env_int(
                "MDI_FFPROBE_TIMEOUT_SECONDS", int(scan_cfg.get("ffprobe_timeout_seconds", 20))
            ),
            ffprobe_max_output_bytes=int(scan_cfg.get("ffprobe_max_output_bytes", 2 * 1024 * 1024)),
            max_image_pixels=int(scan_cfg.get("max_image_pixels", 64_000_000)),
            name_candidate_min_score=int(scan_cfg.get("name_candidate_min_score", 70)),
            name_strong_min_score=int(scan_cfg.get("name_strong_min_score", 90)),
            name_match_top_k=int(scan_cfg.get("name_match_top_k", 5)),
            name_match_max_pairs=int(scan_cfg.get("name_match_max_pairs", 20_000)),
            fingerprint_video_frame_count=int(scan_cfg.get("fingerprint_video_frame_count", 10)),
            fingerprint_min_frame_stddev=float(scan_cfg.get("fingerprint_min_frame_stddev", 4.0)),
            fingerprint_frame_timeout_seconds=_env_int(
                "MDI_FINGERPRINT_FRAME_TIMEOUT_SECONDS",
                int(scan_cfg.get("fingerprint_frame_timeout_seconds", 20)),
            ),
            fpcalc_timeout_seconds=_env_int(
                "MDI_FPCALC_TIMEOUT_SECONDS", int(scan_cfg.get("fpcalc_timeout_seconds", 30))
            ),
            fpcalc_max_length_seconds=int(scan_cfg.get("fpcalc_max_length_seconds", 120)),
            fingerprint_image_min_score=int(scan_cfg.get("fingerprint_image_min_score", 85)),
            fingerprint_video_min_score=int(scan_cfg.get("fingerprint_video_min_score", 80)),
            fingerprint_video_min_matched_frames=int(
                scan_cfg.get("fingerprint_video_min_matched_frames", 4)
            ),
            fingerprint_audio_min_score=int(scan_cfg.get("fingerprint_audio_min_score", 85)),
            fingerprint_match_top_k=int(scan_cfg.get("fingerprint_match_top_k", 5)),
            fingerprint_match_max_pairs=int(scan_cfg.get("fingerprint_match_max_pairs", 20_000)),
            job_retention_days=_env_int(
                "MDI_JOB_RETENTION_DAYS", int(scan_cfg.get("job_retention_days", 90))
            ),
            maintenance_interval_hours=int(scan_cfg.get("maintenance_interval_hours", 24)),
            default_exclude_globs=list(
                scan_cfg.get(
                    "exclude_globs",
                    ScanLimits().default_exclude_globs,
                )
            ),
        ),
        reports=ReportSettings(
            csv_delimiter=str(reports_cfg.get("csv_delimiter", ";")),
            decimal_units=bool(reports_cfg.get("decimal_units", False)),
            hide_gps_exif=bool(reports_cfg.get("hide_gps_exif", True)),
        ),
        locale=str(yaml_defaults.get("locale", "de-DE")),
        timezone=str(yaml_defaults.get("timezone", "Europe/Berlin")),
        quarantine_dir=quarantine_dir,
    )
    _SETTINGS = settings
    return settings


def reset_settings_cache() -> None:
    """Nur für Tests: erzwingt ein Neuladen der Einstellungen."""
    global _SETTINGS
    _SETTINGS = None
