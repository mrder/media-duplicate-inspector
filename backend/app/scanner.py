"""Job-Worker: Inventar (Discover), exakte Duplikate (Hash), Gruppierung.

Phase A: genau ein Worker-Prozess/-Thread gleichzeitig (siehe docs/03), Roots
werden pro Job sequentiell abgearbeitet (erfüllt automatisch das Limit von
max. 1 schwerem Lesejob pro Root). Alle Stufen sind idempotent: ein erneuter
Lauf über unveränderte Dateien verändert nichts außer Zeitstempeln. Pause und
Abbruch sind kooperativ und werden alle paar Dateien bzw. mindestens jede
Sekunde geprüft.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

from sqlalchemy import func, tuple_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_sessionmaker
from app.fingerprint_extractor import ALGORITHM_VERSION as FP_EXTRACT_VERSION
from app.fingerprint_extractor import (
    FingerprintResult,
    extract_audio_fingerprint,
    extract_image_fingerprint,
    extract_video_fingerprint,
)
from app.fingerprint_matcher import ALGORITHM_VERSION as FP_MATCH_VERSION
from app.fingerprint_matcher import band_keys, evaluate_audio_pair, evaluate_image_pair, evaluate_video_pair
from app.gpu_accel import FFMPEG_HWACCEL_NAME, detect_gpu_capability
from app.hashing import HashError, compute_full_hash, compute_partial_hash, stat_signature
from app.media_type import classify
from app.metadata_extractor import ALGORITHM_VERSION, MediaResult, extract_image, extract_video_audio
from app.models import (
    File,
    Fingerprint,
    Group,
    GroupMember,
    Job,
    JobRoot,
    MatchRecord,
    Media,
    Review,
    Root,
    ScanError,
    Setting,
)
from app.name_matcher import ALGORITHM_VERSION as NAME_MATCH_VERSION
from app.name_matcher import NameCandidateInput, NameMatchResult, bucket_key, evaluate_pair
from app.title_parser import ALGORITHM_VERSION as TITLE_PARSE_VERSION
from app.title_parser import parse_filename

logger = logging.getLogger("mdi.scanner")

CHECK_INTERVAL_FILES = 25
CHECK_INTERVAL_SECONDS = 1.0


_SQLITE_INT_MIN = -(2**63)
_SQLITE_INT_MAX = 2**63 - 1


def _safe_bigint(value: int | None) -> int | None:
    """SQLite-INTEGER ist 64-bit signed; manche Plattformen (z. B. Windows-Dateiindizes)
    liefern größere vorzeichenlose Werte für inode/dev. Außerhalb des Bereichs wird der
    Wert als nicht verlässlich verworfen (None), statt den Insert fehlschlagen zu lassen."""
    if value is None:
        return None
    if value < _SQLITE_INT_MIN or value > _SQLITE_INT_MAX:
        return None
    return value


class JobStopped(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class ProgressState:
    discovered: int = 0
    processed: int = 0
    errors: int = 0
    current_root: str | None = None
    bytes_processed: int = 0
    # Fortschrittsbalken/ETA (docs: Nutzerwunsch 28.12.2026, "Fortschrittbalken mit %
    # und Zeitangabe"): im Unterschied zu `processed` oben (laeuft ueber die gesamte
    # Joblaufzeit durch, wird nie zurueckgesetzt) zaehlt `stage_processed` nur
    # innerhalb der *aktuellen* Verarbeitungsstufe, gegen ein vorab bekanntes
    # `stage_total` - daraus lassen sich % und eine Restzeit-Schaetzung ableiten.
    # None/0, wenn die Gesamtzahl fuer diese Stufe nicht vorab bekannt ist
    # (discover: Dateizahl erst waehrend des Durchlaufs bekannt; match: einzelne
    # DB-Transaktion ohne Zwischenstände) - dann zeigt das Frontend bewusst keinen
    # Balken/keine ETA, statt eine erfundene Zahl vorzutaeuschen.
    stage_total: int | None = None
    stage_processed: int = 0
    stage_started_at: str | None = None
    stage_detail: str | None = None
    extra: dict = field(default_factory=dict)

    def start_stage(self, total: int | None, detail: str | None = None) -> None:
        self.stage_total = total
        self.stage_processed = 0
        self.stage_started_at = datetime.now(timezone.utc).isoformat()
        self.stage_detail = detail

    def as_dict(self) -> dict:
        return {
            "discovered": self.discovered,
            "processed": self.processed,
            "errors": self.errors,
            "current_root": self.current_root,
            "bytes_processed": self.bytes_processed,
            "stage_total": self.stage_total,
            "stage_processed": self.stage_processed,
            "stage_started_at": self.stage_started_at,
            "stage_detail": self.stage_detail,
            **self.extra,
        }


class CooperativeChecker:
    """Prüft Pause/Abbruch höchstens alle CHECK_INTERVAL_FILES Dateien oder 1s."""

    def __init__(self, session_local, job_id: str):
        self._session_local = session_local
        self._job_id = job_id
        self._counter = 0
        self._last_check = 0.0

    def tick(self) -> None:
        self._counter += 1
        now = time.monotonic()
        if self._counter < CHECK_INTERVAL_FILES and (now - self._last_check) < CHECK_INTERVAL_SECONDS:
            return
        self._counter = 0
        self._last_check = now
        with self._session_local() as db:
            job = db.get(Job, self._job_id)
            if job is None:
                raise JobStopped("job_missing")
            if job.cancel_requested:
                raise JobStopped("canceled")
            if job.pause_requested:
                raise JobStopped("paused")
            job.heartbeat_at = datetime.now(timezone.utc)
            db.commit()

    def heartbeat_only(self) -> None:
        with self._session_local() as db:
            job = db.get(Job, self._job_id)
            if job:
                job.heartbeat_at = datetime.now(timezone.utc)
                db.commit()


def _save_progress(session_local, job_id: str, progress: ProgressState, stage: str | None = None) -> None:
    with session_local() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.progress_json = json.dumps(progress.as_dict())
        if stage:
            job.stage = stage
        job.heartbeat_at = datetime.now(timezone.utc)
        db.commit()


@dataclass
class JobFilters:
    """Pro-Job-Filter (docs/04): schränken nur ein, was *dieser* Job neu
    inventarisiert/bewertet. Bereits indexierte Dateien aus früheren Scans
    bleiben unabhängig davon Teil des Gesamtindex (Hashing/Namensabgleich
    sehen weiterhin den vollständigen Bestand, nicht nur diesen Job)."""

    media_types: set[str] | None = None
    extensions: set[str] | None = None
    min_size_bytes: int | None = None
    name_threshold: int | None = None
    candidate_limit_per_file: int | None = None


def _load_job_filters(options_json: str | None) -> JobFilters:
    try:
        opts = json.loads(options_json or "{}")
    except (TypeError, ValueError):
        opts = {}
    if not isinstance(opts, dict):
        opts = {}
    media_types = opts.get("media_types")
    extensions = opts.get("extensions")
    return JobFilters(
        media_types=set(media_types) if media_types else None,
        extensions={e.lower().lstrip(".") for e in extensions} if extensions else None,
        min_size_bytes=opts.get("min_size_bytes"),
        name_threshold=opts.get("name_threshold"),
        candidate_limit_per_file=opts.get("candidate_limit_per_file"),
    )


def _log_error(db: Session, job_id: str, root_id: str | None, relative_path: str | None,
                stage: str, code: str, message: str) -> None:
    db.add(
        ScanError(
            job_id=job_id,
            root_id=root_id,
            relative_path=relative_path,
            stage=stage,
            code=code,
            message=message[:2000],
        )
    )


def _discover_root(session_local, job_id: str, root: Root, checker: CooperativeChecker,
                    progress: ProgressState, filters: JobFilters | None = None) -> str:
    """Läuft über eine Root und aktualisiert files. Rückgabe: completeness-Status."""
    filters = filters or JobFilters()
    from app.path_safety import PathSafetyError, safe_walk, validate_root_is_usable

    try:
        resolved, status, _msg = validate_root_is_usable(root.container_path)
        if status == "error":
            with session_local() as db:
                _log_error(db, job_id, root.id, None, "discover", "root_unavailable", _msg)
                db.commit()
            return "partial"
    except PathSafetyError as exc:
        with session_local() as db:
            _log_error(db, job_id, root.id, None, "discover", "root_invalid", str(exc))
            db.commit()
        return "partial"

    seen_relative_paths: set[str] = set()
    # Ein Commit pro Datei kostet bei sehr großen Bibliotheken (>100.000 Dateien) den
    # Löwenanteil der Laufzeit (SQLite-WAL-Flush je Commit), nicht das stat() selbst
    # (das ist beim Eintreffen hier über `files` bereits erledigt, siehe safe_walk).
    # Deshalb werden mehrere Dateien gesammelt und zusammen committet. Wichtig: die
    # DB-Session dafür wird NUR für den kurzen Flush selbst geöffnet, nie während
    # checker.tick() läuft — tick() schreibt den Heartbeat über eine eigene, zweite
    # Verbindung, und SQLite erlaubt nur einen Schreiber gleichzeitig. Bliebe die
    # Discover-Transaktion währenddessen offen, würde tick() bis zu busy_timeout
    # (30s) blockieren, ohne dass der eigene Thread die Sperre je wieder freigeben
    # könnte (derselbe Thread kommt ja nicht zu seinem eigenen commit()). Ein
    # Absturz mitten im Sammeln verliert nur ungesicherte Zeilen dieser einen
    # Charge, kein Datenverlust, da hier nur gelesen, nie geschrieben wird.
    DISCOVER_COMMIT_BATCH = 500

    def _flush_discover_batch(batch: list[tuple[str, os.stat_result, str, str]]) -> None:
        if not batch:
            return
        with session_local() as db:
            for rel_path, st, extension, media_type in batch:
                sig = stat_signature(st.st_size, st.st_mtime_ns)
                existing = (
                    db.query(File)
                    .filter(File.root_id == root.id, File.relative_path == rel_path)
                    .first()
                )
                now = datetime.now(timezone.utc)
                if existing is None:
                    db.add(
                        File(
                            root_id=root.id,
                            relative_path=rel_path,
                            size_bytes=st.st_size,
                            mtime_ns=_safe_bigint(st.st_mtime_ns),
                            ctime_ns=_safe_bigint(getattr(st, "st_ctime_ns", None)),
                            inode=_safe_bigint(getattr(st, "st_ino", None)),
                            dev=_safe_bigint(getattr(st, "st_dev", None)),
                            nlink=_safe_bigint(getattr(st, "st_nlink", None)),
                            extension=extension,
                            media_type=media_type,
                            state="active",
                            stat_signature=sig,
                            is_empty=(st.st_size == 0),
                            last_seen_job_id=job_id,
                            first_seen_at=now,
                            last_seen_at=now,
                        )
                    )
                    progress.discovered += 1
                else:
                    existing.last_seen_at = now
                    existing.last_seen_job_id = job_id
                    existing.state = "active"
                    if existing.stat_signature != sig:
                        existing.size_bytes = st.st_size
                        existing.mtime_ns = _safe_bigint(st.st_mtime_ns)
                        existing.ctime_ns = _safe_bigint(getattr(st, "st_ctime_ns", None))
                        existing.inode = _safe_bigint(getattr(st, "st_ino", None))
                        existing.dev = _safe_bigint(getattr(st, "st_dev", None))
                        existing.nlink = _safe_bigint(getattr(st, "st_nlink", None))
                        existing.stat_signature = sig
                        existing.is_empty = st.st_size == 0
                        existing.partial_hash = None
                        existing.full_hash = None
                        existing.hash_input_signature = None
                    progress.discovered += 1
            db.commit()

    try:
        for dir_path, files in safe_walk(resolved):
            batch: list[tuple[str, os.stat_result, str, str]] = []
            for name, st in files:
                checker.tick()
                try:
                    rel_path = str((dir_path / name).relative_to(resolved))
                except ValueError:
                    continue
                seen_relative_paths.add(rel_path)
                extension = Path(name).suffix.lstrip(".").lower()
                media_type = classify(extension)
                if filters.media_types is not None and media_type not in filters.media_types:
                    continue
                if filters.extensions is not None and extension not in filters.extensions:
                    continue
                if filters.min_size_bytes is not None and st.st_size < filters.min_size_bytes:
                    continue
                batch.append((rel_path, st, extension, media_type))
                if len(batch) >= DISCOVER_COMMIT_BATCH:
                    _flush_discover_batch(batch)
                    batch = []
            _flush_discover_batch(batch)
            progress.current_root = root.label
            _save_progress(session_local, job_id, progress)
    except JobStopped:
        raise
    except OSError as exc:
        with session_local() as db:
            _log_error(db, job_id, root.id, None, "discover", "io_error", str(exc))
            db.commit()
        return "partial"

    # Vollständige Discovery: nicht mehr gesehene aktive Dateien als "missing" markieren.
    with session_local() as db:
        candidates = (
            db.query(File)
            .filter(File.root_id == root.id, File.state == "active")
            .all()
        )
        for f in candidates:
            if f.relative_path not in seen_relative_paths:
                f.state = "missing"
        db.commit()
    return "complete"


def _hash_candidates(session_local, job_id: str, checker: CooperativeChecker,
                      progress: ProgressState) -> None:
    settings = get_settings()
    sample_bytes = settings.scan.partial_hash_bytes

    # Stufe 1: Teilhash für Größen-Kandidaten (size_bytes > 0, mehrfach vorkommend).
    with session_local() as db:

        rows = (
            db.query(File.size_bytes, func.count(File.id))
            .filter(File.state == "active", File.size_bytes > 0)
            .group_by(File.size_bytes)
            .having(func.count(File.id) > 1)
            .all()
        )
        dup_sizes = [r[0] for r in rows]

    with session_local() as db:
        partial_total = (
            db.query(func.count(File.id))
            .filter(File.state == "active", File.size_bytes.in_(dup_sizes), File.partial_hash.is_(None))
            .scalar()
            if dup_sizes
            else 0
        )
    progress.start_stage(partial_total, detail="Teilhash (Größenkandidaten)")
    _save_progress(session_local, job_id, progress, stage="hash")

    for size in dup_sizes:
        with session_local() as db:
            files_needing_partial = (
                db.query(File)
                .filter(
                    File.state == "active",
                    File.size_bytes == size,
                    File.partial_hash.is_(None),
                )
                .all()
            )
            file_ids = [f.id for f in files_needing_partial]
            root_paths = {r.id: r.container_path for r in db.query(Root).all()}
        for file_id in file_ids:
            checker.tick()
            with session_local() as db:
                f = db.get(File, file_id)
                if f is None or f.state != "active":
                    continue
                root_path = root_paths.get(f.root_id)
                if root_path is None:
                    continue
                abs_path = Path(root_path) / f.relative_path
                try:
                    digest = compute_partial_hash(abs_path, f.size_bytes, sample_bytes)
                    f.partial_hash = digest
                    f.partial_hash_algo = "sha256-partial"
                except (OSError, HashError) as exc:
                    _log_error(db, job_id, f.root_id, f.relative_path, "hash_partial", "hash_error", str(exc))
                    progress.errors += 1
                db.commit()
            progress.processed += 1
            progress.stage_processed += 1
        _save_progress(session_local, job_id, progress, stage="hash")

    # Stufe 2: Vollhash für (size, partial_hash) Kandidaten mit >1 Treffer.
    with session_local() as db:

        rows = (
            db.query(File.size_bytes, File.partial_hash, func.count(File.id))
            .filter(File.state == "active", File.size_bytes > 0, File.partial_hash.isnot(None))
            .group_by(File.size_bytes, File.partial_hash)
            .having(func.count(File.id) > 1)
            .all()
        )
        candidate_keys = [(r[0], r[1]) for r in rows]
        full_total = (
            db.query(func.count(File.id))
            .filter(
                File.state == "active",
                File.full_hash.is_(None),
                tuple_(File.size_bytes, File.partial_hash).in_(candidate_keys),
            )
            .scalar()
            if candidate_keys
            else 0
        )
    progress.start_stage(full_total, detail="Vollhash (Byte-Vergleich)")
    _save_progress(session_local, job_id, progress, stage="hash")

    for size, partial_hash in candidate_keys:
        with session_local() as db:
            files_needing_full = (
                db.query(File)
                .filter(
                    File.state == "active",
                    File.size_bytes == size,
                    File.partial_hash == partial_hash,
                    File.full_hash.is_(None),
                )
                .all()
            )
            file_ids = [f.id for f in files_needing_full]
            root_paths = {r.id: r.container_path for r in db.query(Root).all()}
        for file_id in file_ids:
            checker.tick()
            with session_local() as db:
                f = db.get(File, file_id)
                if f is None or f.state != "active":
                    continue
                root_path = root_paths.get(f.root_id)
                if root_path is None:
                    continue
                abs_path = Path(root_path) / f.relative_path
                try:
                    digest = compute_full_hash(abs_path, expected_size=f.size_bytes)
                    f.full_hash = digest
                    f.full_hash_algo = "sha256"
                    f.hash_input_signature = f.stat_signature
                    f.last_indexed_at = datetime.now(timezone.utc)
                    progress.bytes_processed += f.size_bytes
                except (OSError, HashError) as exc:
                    _log_error(db, job_id, f.root_id, f.relative_path, "hash_full", "hash_error", str(exc))
                    progress.errors += 1
                db.commit()
            progress.processed += 1
            progress.stage_processed += 1
        _save_progress(session_local, job_id, progress, stage="hash")


def _apply_media_result(media: Media, result: MediaResult, input_signature: str) -> None:
    media.kind = result.kind
    media.source = result.source
    media.status = result.status
    media.error_message = result.error_message
    media.duration_ms = result.duration_ms
    media.width = result.width
    media.height = result.height
    media.fps_num = result.fps_num
    media.fps_den = result.fps_den
    media.video_codec = result.video_codec
    media.container = result.container
    media.bitrate_bps = result.bitrate_bps
    media.bit_depth = result.bit_depth
    media.audio_codec = result.audio_codec
    media.audio_channels = result.audio_channels
    media.audio_languages_json = json.dumps(result.audio_languages, ensure_ascii=False)
    media.subtitle_languages_json = json.dumps(result.subtitle_languages, ensure_ascii=False)
    media.hdr_hint = result.hdr_hint
    media.image_format = result.image_format
    media.has_alpha = result.has_alpha
    media.is_animated = result.is_animated
    media.exif_taken_at = _parse_iso(result.exif_taken_at)
    media.sample_rate_hz = result.sample_rate_hz
    media.lossless = result.lossless
    media.algorithm_version = ALGORITHM_VERSION
    media.input_signature = input_signature
    media.extracted_at = datetime.now(timezone.utc)


def _parse_iso(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _extract_metadata(session_local, job_id: str, checker: CooperativeChecker, progress: ProgressState) -> None:
    """Technische Metadaten per ffprobe/Pillow extrahieren (Phase B, Slice 1).

    Idempotent wie die Hash-Stufen: nur Dateien ohne passende Media-Zeile
    (gleiche stat_signature + Analyseversion) werden erneut analysiert.
    Fehler pro Datei werden protokolliert, der Job läuft weiter.
    """
    settings = get_settings()
    scan = settings.scan

    with session_local() as db:
        candidates = (
            db.query(File)
            .outerjoin(Media, Media.file_id == File.id)
            .filter(
                File.state == "active",
                File.media_type.in_(("video", "image", "audio")),
                (Media.id.is_(None))
                | (Media.input_signature != File.stat_signature)
                | (Media.algorithm_version != ALGORITHM_VERSION),
            )
            .all()
        )
        file_ids = [f.id for f in candidates]
        root_paths = {r.id: r.container_path for r in db.query(Root).all()}

    progress.start_stage(len(file_ids), detail="Technische Metadaten (ffprobe/Pillow)")
    _save_progress(session_local, job_id, progress, stage="metadata")

    for file_id in file_ids:
        checker.tick()
        with session_local() as db:
            f = db.get(File, file_id)
            if f is None or f.state != "active":
                continue
            root_path = root_paths.get(f.root_id)
            if root_path is None:
                continue
            abs_path = Path(root_path) / f.relative_path
            try:
                if f.media_type == "image":
                    result = extract_image(abs_path, scan.max_image_pixels)
                else:
                    result = extract_video_audio(
                        abs_path, scan.ffprobe_timeout_seconds, scan.ffprobe_max_output_bytes
                    )
            except Exception as exc:  # noqa: BLE001 - Extraktor darf Job nie abbrechen
                _log_error(db, job_id, f.root_id, f.relative_path, "metadata", "metadata_error", str(exc))
                progress.errors += 1
                db.commit()
                progress.processed += 1
                progress.stage_processed += 1
                continue

            media = db.query(Media).filter(Media.file_id == f.id).first()
            if media is None:
                media = Media(file_id=f.id)
                db.add(media)
            _apply_media_result(media, result, f.stat_signature)
            if result.status == "error":
                _log_error(
                    db, job_id, f.root_id, f.relative_path, "metadata",
                    "metadata_extraction_failed", result.error_message or "unbekannter Fehler",
                )
                progress.errors += 1
            db.commit()
        progress.processed += 1
        progress.stage_processed += 1
        if progress.processed % CHECK_INTERVAL_FILES == 0:
            _save_progress(session_local, job_id, progress, stage="metadata")
    _save_progress(session_local, job_id, progress, stage="metadata")


def _apply_fingerprint_result(fp: Fingerprint, result: FingerprintResult, input_signature: str) -> None:
    fp.kind = result.kind
    fp.status = result.status
    fp.error_message = result.error_message
    fp.phash_hex = result.phash_hex
    fp.frame_hashes_json = (
        json.dumps(
            [{"t_ms": fh.t_ms, "phash_hex": fh.phash_hex} for fh in result.frame_hashes],
            ensure_ascii=False,
        )
        if result.frame_hashes
        else None
    )
    fp.sampled_frame_count = len(result.frame_hashes) or None
    fp.sampled_duration_ms = result.sampled_duration_ms
    fp.chroma_raw_json = json.dumps(result.chroma_raw, ensure_ascii=False) if result.chroma_raw else None
    fp.chroma_duration_s = result.chroma_duration_s
    fp.algorithm_version = FP_EXTRACT_VERSION
    fp.input_signature = input_signature
    fp.extracted_at = datetime.now(timezone.utc)


def _extract_fingerprints(session_local, job_id: str, checker: CooperativeChecker, progress: ProgressState) -> None:
    """Perzeptuelle Fingerprints extrahieren (Phase D).

    Setzt eine bereits gelaufene Metadatenextraktion voraus: Video braucht
    `Media.duration_ms`, um die Sample-Zeitpunkte zu bestimmen (das Profil
    "fingerprint" ruft deshalb vorher `_extract_metadata` auf, siehe
    `run_job_sync`). Idempotent wie die Metadaten-Stufe: nur Dateien ohne
    passende Fingerprint-Zeile (gleiche stat_signature + Analyseversion)
    werden erneut analysiert.
    """
    settings = get_settings()
    scan = settings.scan
    # GPU-Erkennung (Nutzerwunsch 30.12.2026, app/gpu_accel.py): einmal pro
    # Stufenlauf, nicht pro Datei (der Testdecode kostet ~1s). Rein optional —
    # schlägt die Hwaccel-Nutzung für eine konkrete Datei fehl, greift
    # automatisch der Software-Fallback in fingerprint_extractor.py.
    gpu_capability = detect_gpu_capability()
    hwaccel = FFMPEG_HWACCEL_NAME[gpu_capability.method] if gpu_capability.available and gpu_capability.method else None
    logger.info("Fingerprint-Stufe: GPU-Beschleunigung %s", gpu_capability.detail)

    with session_local() as db:
        candidates = (
            db.query(File)
            .outerjoin(Fingerprint, Fingerprint.file_id == File.id)
            .filter(
                File.state == "active",
                File.media_type.in_(("video", "image", "audio")),
                (Fingerprint.id.is_(None))
                | (Fingerprint.input_signature != File.stat_signature)
                | (Fingerprint.algorithm_version != FP_EXTRACT_VERSION),
            )
            .all()
        )
        file_ids = [f.id for f in candidates]
        root_paths = {r.id: r.container_path for r in db.query(Root).all()}

    progress.start_stage(len(file_ids), detail="Perzeptuelle Fingerprints (Bild/Video/Audio)")
    _save_progress(session_local, job_id, progress, stage="fingerprint")

    for file_id in file_ids:
        checker.tick()
        with session_local() as db:
            f = db.get(File, file_id)
            if f is None or f.state != "active":
                continue
            root_path = root_paths.get(f.root_id)
            if root_path is None:
                continue
            abs_path = Path(root_path) / f.relative_path
            try:
                if f.media_type == "image":
                    result = extract_image_fingerprint(abs_path, scan.max_image_pixels)
                elif f.media_type == "audio":
                    result = extract_audio_fingerprint(
                        abs_path, scan.fpcalc_timeout_seconds, scan.fpcalc_max_length_seconds
                    )
                else:
                    media = db.query(Media).filter(Media.file_id == f.id).first()
                    duration_ms = media.duration_ms if media else None
                    result = extract_video_fingerprint(
                        abs_path,
                        duration_ms,
                        scan.fingerprint_video_frame_count,
                        scan.fingerprint_frame_timeout_seconds,
                        scan.fingerprint_min_frame_stddev,
                        hwaccel,
                    )
            except Exception as exc:  # noqa: BLE001 - Extraktor darf Job nie abbrechen
                _log_error(db, job_id, f.root_id, f.relative_path, "fingerprint", "fingerprint_error", str(exc))
                progress.errors += 1
                db.commit()
                progress.processed += 1
                progress.stage_processed += 1
                continue

            fp = db.query(Fingerprint).filter(Fingerprint.file_id == f.id).first()
            if fp is None:
                fp = Fingerprint(file_id=f.id)
                db.add(fp)
            _apply_fingerprint_result(fp, result, f.stat_signature)
            if result.status == "error":
                _log_error(
                    db, job_id, f.root_id, f.relative_path, "fingerprint",
                    "fingerprint_extraction_failed", result.error_message or "unbekannter Fehler",
                )
                progress.errors += 1
            db.commit()
        progress.processed += 1
        progress.stage_processed += 1
        if progress.processed % CHECK_INTERVAL_FILES == 0:
            _save_progress(session_local, job_id, progress, stage="fingerprint")
    _save_progress(session_local, job_id, progress, stage="fingerprint")


def _fingerprint_evidence(kind: str, result) -> list[dict]:  # noqa: ANN001 - Union mehrerer Result-Typen
    if kind == "image":
        return [{"type": "phash_similarity", "relation": "similar", "value": result.score}]
    if kind == "video":
        return [
            {"type": "phash_similarity", "relation": "similar", "value": result.score},
            {"type": "matched_frames", "relation": "info", "value": result.matched_frames},
            {"type": "sampled_frames", "relation": "info", "value": result.sampled_frames},
        ]
    return [
        {"type": "chromaprint_similarity", "relation": "similar", "value": result.score},
        {"type": "analyzed_seconds_left", "relation": "info", "value": result.duration_left_s},
        {"type": "analyzed_seconds_right", "relation": "info", "value": result.duration_right_s},
    ]


def _fingerprint_pair_signature(fpa: Fingerprint, fpb: Fingerprint) -> str:
    """Eingaben, aus denen ein Fingerprint-Treffer berechnet wurde — ändert
    sich hier etwas (z.B. Datei erneut analysiert nach Änderung), muss das
    Paar neu bewertet werden. Reihenfolge-unabhängig (sortiert), da Bild-,
    Video- und Audio-Kandidaten je nach Bucket-Iteration in wechselnder
    a/b-Reihenfolge ankommen können."""
    return "::".join(sorted([fpa.input_signature, fpb.input_signature])) + f"|{FP_MATCH_VERSION}"


def _match_fingerprints(session_local, job_id: str) -> None:
    """Fingerprint-Kandidaten bilden und bewerten (Phase D).

    Mehrband-Index (docs/02 §4) für Bild/Video statt globalem O(n²)-Vergleich;
    Audio nutzt ein nach Dauer sortiertes Sliding-Window (gleiches Prinzip wie
    die Größen-Bucketierung beim Bytehashing in `_hash_candidates`). Jedes
    Ergebnis ist ein Hinweis mit Score, nie ein automatischer Treffer. Bereits
    von einem Menschen geprüfte Paare (Review-Status != "open") werden bei
    abweichender Neubewertung als `stale` markiert statt stillschweigend
    überschrieben (gleiches Prinzip wie `_match_names`).

    Bekannte Grenze (siehe PROJEKTSTATUS.md, Phase D): es wird nicht aktiv
    erkannt, wenn ein zuvor passendes Paar durch eine Fingerprint-Änderung aus
    allen gemeinsamen Bändern/Bucket-Fenstern herausfällt — der alte
    MatchRecord bleibt dann unverändert stehen, bis ein neuer Lauf das Paar
    erneut als Kandidat findet. Kein persistenter Index, kein Rebuild-Trigger.

    Wie bei `_match_names`: ein bereits vorhandener, unveränderter Treffer
    wird bei einem erneuten Lauf nicht angefasst (kein `evaluated_at`-Bump,
    kein erneutes `stale`-Setzen) — sonst würde jeder weitere `fingerprint`-
    Lauf ein bereits von Hand geprüftes Paar wieder als stale markieren, auch
    wenn sich an den zugrunde liegenden Fingerprints gar nichts geändert hat.
    """
    settings = get_settings()
    scan = settings.scan
    max_pairs = scan.fingerprint_match_max_pairs
    top_k = scan.fingerprint_match_top_k

    with session_local() as db:
        rows = (
            db.query(File, Fingerprint)
            .join(Fingerprint, Fingerprint.file_id == File.id)
            .filter(File.state == "active", Fingerprint.status == "ok")
            .all()
        )
        exact_pairs = {
            frozenset((m.left_file_id, m.right_file_id))
            for m in db.query(MatchRecord).filter(MatchRecord.method == "full_hash").all()
        }

        by_kind: dict[str, list[tuple[File, Fingerprint]]] = {"image": [], "video": [], "audio": []}
        for f, fp in rows:
            if fp.kind in by_kind:
                by_kind[fp.kind].append((f, fp))

        pair_count = 0
        candidates_per_file: dict[str, int] = {}

        def _allow(a_id: str, b_id: str) -> bool:
            if pair_count >= max_pairs:
                return False
            if frozenset((a_id, b_id)) in exact_pairs:
                return False
            if candidates_per_file.get(a_id, 0) >= top_k or candidates_per_file.get(b_id, 0) >= top_k:
                return False
            return True

        def _record(
            method: str, a_id: str, b_id: str, category: str, evidence: list[dict],
            conflicts: list[dict], input_signature: str,
        ) -> None:
            nonlocal pair_count
            left_id, right_id = sorted([a_id, b_id])
            existing = (
                db.query(MatchRecord)
                .filter(
                    MatchRecord.left_file_id == left_id,
                    MatchRecord.right_file_id == right_id,
                    MatchRecord.method == method,
                )
                .first()
            )
            if existing is not None and existing.match_input_signature == input_signature:
                # Unveränderte Eingaben seit der letzten Bewertung — nichts zu
                # tun, insbesondere kein erneutes `stale`-Setzen bei bereits
                # geprüften Paaren (siehe Docstring oben).
                pair_count += 1
                candidates_per_file[a_id] = candidates_per_file.get(a_id, 0) + 1
                candidates_per_file[b_id] = candidates_per_file.get(b_id, 0) + 1
                return
            reviewed = existing is not None and (
                db.query(Review)
                .filter(
                    Review.target_type == "pair",
                    Review.target_id == existing.id,
                    Review.status != "open",
                )
                .first()
                is not None
            )
            if existing is None:
                existing = MatchRecord(left_file_id=left_id, right_file_id=right_id, method=method)
                db.add(existing)
            existing.algorithm_version = FP_MATCH_VERSION
            existing.category = category
            existing.evidence_json = json.dumps(evidence, ensure_ascii=False)
            existing.conflicts_json = json.dumps(conflicts, ensure_ascii=False)
            existing.evaluated_at = datetime.now(timezone.utc)
            existing.match_input_signature = input_signature
            existing.stale = reviewed
            pair_count += 1
            candidates_per_file[a_id] = candidates_per_file.get(a_id, 0) + 1
            candidates_per_file[b_id] = candidates_per_file.get(b_id, 0) + 1

        # Bild: Mehrband-Index
        image_buckets: dict[tuple[int, int], list[tuple[File, Fingerprint]]] = {}
        for f, fp in by_kind["image"]:
            if not fp.phash_hex:
                continue
            for key in band_keys(fp.phash_hex):
                image_buckets.setdefault(key, []).append((f, fp))
        seen_image_pairs: set[frozenset] = set()
        for items in image_buckets.values():
            if pair_count >= max_pairs:
                break
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if pair_count >= max_pairs:
                        break
                    (fa, fpa), (fb, fpb) = items[i], items[j]
                    pair_key = frozenset((fa.id, fb.id))
                    if pair_key in seen_image_pairs:
                        continue
                    seen_image_pairs.add(pair_key)
                    if not _allow(fa.id, fb.id):
                        continue
                    # phash_hex ist hier nie None: image_buckets enthält nur Einträge,
                    # die oben mit "if not fp.phash_hex: continue" gefiltert wurden.
                    assert fpa.phash_hex is not None and fpb.phash_hex is not None
                    image_result = evaluate_image_pair(
                        fpa.phash_hex, fpb.phash_hex, min_score=scan.fingerprint_image_min_score
                    )
                    if image_result is None:
                        continue
                    _record(
                        "image_phash", fa.id, fb.id, image_result.category,
                        _fingerprint_evidence("image", image_result), [],
                        _fingerprint_pair_signature(fpa, fpb),
                    )
        db.commit()

        # Video: Mehrband-Index über Einzel-Frames, Kandidatenbildung auf Videoebene
        video_buckets: dict[tuple[int, int], set[str]] = {}
        video_frames: dict[str, list[tuple[int, str]]] = {}
        video_fp_by_id: dict[str, Fingerprint] = {}
        for f, fp in by_kind["video"]:
            if not fp.frame_hashes_json:
                continue
            frames = sorted(
                (item["t_ms"], item["phash_hex"]) for item in json.loads(fp.frame_hashes_json)
            )
            video_frames[f.id] = frames
            video_fp_by_id[f.id] = fp
            for _, phash_hex in frames:
                for key in band_keys(phash_hex):
                    video_buckets.setdefault(key, set()).add(f.id)
        video_candidate_pairs: set[frozenset] = set()
        for file_ids in video_buckets.values():
            ids = list(file_ids)
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    video_candidate_pairs.add(frozenset((ids[i], ids[j])))
        for pair_key in video_candidate_pairs:
            if pair_count >= max_pairs:
                break
            a_id, b_id = tuple(pair_key)
            if not _allow(a_id, b_id):
                continue
            video_result = evaluate_video_pair(
                video_frames[a_id], video_frames[b_id],
                min_score=scan.fingerprint_video_min_score,
                min_matched_frames=scan.fingerprint_video_min_matched_frames,
            )
            if video_result is None:
                continue
            _record(
                "video_phash", a_id, b_id, video_result.category,
                _fingerprint_evidence("video", video_result), [],
                _fingerprint_pair_signature(video_fp_by_id[a_id], video_fp_by_id[b_id]),
            )
        db.commit()

        # Audio: nach Dauer sortiertes Sliding-Window statt diskreter Buckets
        # (vermeidet Doppelzählung an Bucket-Grenzen, gleiches Toleranzfenster).
        # chroma_raw_json/chroma_duration_s sind hier nie None: der Filter unten
        # garantiert das zur Laufzeit, auch wenn die Spalten allgemein nullable sind.
        audio_items = sorted(
            (
                (f, fp)
                for f, fp in by_kind["audio"]
                if fp.chroma_raw_json and fp.chroma_duration_s is not None
            ),
            key=lambda pair: cast(float, pair[1].chroma_duration_s),
        )
        duration_window_s = 4.0
        for i in range(len(audio_items)):
            if pair_count >= max_pairs:
                break
            fa, fpa = audio_items[i]
            assert fpa.chroma_raw_json is not None and fpa.chroma_duration_s is not None
            for j in range(i + 1, len(audio_items)):
                if pair_count >= max_pairs:
                    break
                fb, fpb = audio_items[j]
                assert fpb.chroma_raw_json is not None and fpb.chroma_duration_s is not None
                if fpb.chroma_duration_s - fpa.chroma_duration_s > duration_window_s:
                    break
                if not _allow(fa.id, fb.id):
                    continue
                audio_result = evaluate_audio_pair(
                    json.loads(fpa.chroma_raw_json), fpa.chroma_duration_s,
                    json.loads(fpb.chroma_raw_json), fpb.chroma_duration_s,
                    min_score=scan.fingerprint_audio_min_score,
                )
                if audio_result is None:
                    continue
                _record(
                    "audio_chromaprint", fa.id, fb.id, audio_result.category,
                    _fingerprint_evidence("audio", audio_result), audio_result.conflicts,
                    _fingerprint_pair_signature(fpa, fpb),
                )
        db.commit()


def _build_exact_groups(session_local, job_id: str) -> None:
    with session_local() as db:

        rows = (
            db.query(File.full_hash, func.count(File.id))
            .filter(File.state == "active", File.full_hash.isnot(None))
            .group_by(File.full_hash)
            .having(func.count(File.id) > 1)
            .all()
        )
        dup_hashes = [r[0] for r in rows]

        active_hashes_with_group = set()
        for full_hash in dup_hashes:
            files = (
                db.query(File)
                .filter(File.state == "active", File.full_hash == full_hash)
                .order_by(File.first_seen_at.asc())
                .all()
            )
            if len(files) < 2:
                continue
            active_hashes_with_group.add(full_hash)
            stable_key = f"exact:{full_hash}"
            group = db.query(Group).filter(Group.stable_key == stable_key).first()
            if group is None:
                group = Group(
                    type="exact_duplicate",
                    stable_key=stable_key,
                    representative_file_id=files[0].id,
                    rule_version="exact-v1",
                )
                db.add(group)
                db.flush()
            else:
                group.updated_at = datetime.now(timezone.utc)

            existing_member_ids = {
                m.file_id for m in db.query(GroupMember).filter(GroupMember.group_id == group.id).all()
            }
            current_ids = {f.id for f in files}
            for f in files:
                if f.id not in existing_member_ids:
                    db.add(GroupMember(group_id=group.id, file_id=f.id, role="member"))
            for member_id in existing_member_ids - current_ids:
                db.query(GroupMember).filter(
                    GroupMember.group_id == group.id, GroupMember.file_id == member_id
                ).delete()

            existing_pairs = {
                (m.left_file_id, m.right_file_id)
                for m in db.query(MatchRecord)
                .filter(MatchRecord.method == "full_hash")
                .filter(MatchRecord.left_file_id.in_(current_ids) | MatchRecord.right_file_id.in_(current_ids))
                .all()
            }
            for i in range(len(files)):
                for j in range(i + 1, len(files)):
                    left, right = sorted([files[i], files[j]], key=lambda x: x.id)
                    if (left.id, right.id) in existing_pairs:
                        continue
                    hardlinked = (
                        left.dev is not None
                        and left.dev == right.dev
                        and left.inode is not None
                        and left.inode == right.inode
                    )
                    evidence = [
                        {"type": "sha256", "relation": "equal", "algorithm_version": "sha256-v1"},
                        {"type": "size", "relation": "equal"},
                    ]
                    if hardlinked:
                        evidence.append({"type": "hardlink", "relation": "same_inode"})
                    db.add(
                        MatchRecord(
                            left_file_id=left.id,
                            right_file_id=right.id,
                            method="full_hash",
                            algorithm_version="sha256-v1",
                            category="exact_duplicate",
                            evidence_json=json.dumps(evidence, ensure_ascii=False),
                            conflicts_json="[]",
                        )
                    )
            db.commit()

        # Gruppen ohne mehr gültige Duplikate (Datei geändert/verschwunden) entfernen.
        stale_groups = (
            db.query(Group)
            .filter(Group.type == "exact_duplicate")
            .filter(~Group.stable_key.in_([f"exact:{h}" for h in active_hashes_with_group]))
            .all()
        )
        for group in stale_groups:
            db.query(GroupMember).filter(GroupMember.group_id == group.id).delete()
            db.delete(group)
        db.commit()


def _parent_folder_name(relative_path: str) -> str | None:
    parts = relative_path.replace("\\", "/").rsplit("/", 1)
    return parts[0].rsplit("/", 1)[-1] if len(parts) > 1 else None


def _update_title_hints(session_local) -> None:
    """Titel/Jahr/Edition/Episode für alle Videodateien aktualisieren.

    Reine Zeichenkettenanalyse (kein I/O) -> bewusst ohne Idempotenz-Skip
    bei jedem Lauf neu berechnet, damit umbenannte Dateien nie veraltete
    Titelhinweise behalten (anders als die teuren ffprobe/Hash-Stufen).
    """
    with session_local() as db:
        rows = (
            db.query(File, Media)
            .join(Media, Media.file_id == File.id)
            .filter(File.state == "active", File.media_type == "video")
            .all()
        )
        for f, media in rows:
            filename = f.relative_path.replace("\\", "/").rsplit("/", 1)[-1]
            parsed = parse_filename(filename, parent_folder=_parent_folder_name(f.relative_path))
            media.title_guess = parsed.title_guess
            media.title_guess_source = parsed.title_guess_source
            media.year_guess = parsed.year_guess
            media.year_confident = parsed.year_confident
            media.edition_raw = parsed.edition_raw
            media.season = parsed.season
            media.episode = parsed.episode
            media.episode_is_absolute = parsed.episode_is_absolute
            media.is_special = parsed.is_special
            media.name_parse_version = TITLE_PARSE_VERSION
        db.commit()


def _effective_name_thresholds(db: Session, scan) -> tuple[int, int, int, int]:  # noqa: ANN001 (ScanLimits)
    """Fuzzy-Schwellen: DB-Einstellung (Admin, per /settings) hat Vorrang vor
    der statischen Config-Datei — wirkt erst auf den nächsten Scan, bestehende
    Treffer werden dadurch nicht rückwirkend neu bewertet."""
    values = {
        "name_candidate_min_score": scan.name_candidate_min_score,
        "name_strong_min_score": scan.name_strong_min_score,
        "name_match_top_k": scan.name_match_top_k,
        "name_match_max_pairs": scan.name_match_max_pairs,
    }
    rows = db.query(Setting).filter(Setting.key.in_(values.keys())).all()
    for row in rows:
        try:
            values[row.key] = int(json.loads(row.value_json))
        except (TypeError, ValueError):
            continue
    return (
        values["name_candidate_min_score"],
        values["name_strong_min_score"],
        values["name_match_top_k"],
        values["name_match_max_pairs"],
    )


def _name_match_fingerprint(left: NameCandidateInput, right: NameCandidateInput) -> str:
    """Eingaben, aus denen ein Namens-Treffer berechnet wurde — ändert sich
    hier etwas (z.B. Titel neu erkannt), muss das Paar neu bewertet werden."""

    def side(x: NameCandidateInput) -> str:
        return f"{x.title_guess}|{x.year_guess}|{x.duration_ms}|{x.season}|{x.episode}"

    # Algorithmusversion mit einbeziehen: ändert sich nur die Bewertungslogik
    # (evaluate_pair), ohne dass sich Titel/Jahr/Dauer einer Datei ändern,
    # muss das Paar trotzdem neu bewertet werden statt für immer auf dem
    # alten Stand stehen zu bleiben.
    return f"{NAME_MATCH_VERSION}::{side(left)}::{side(right)}"


def _name_match_evidence(result: NameMatchResult) -> list[dict]:
    evidence = [
        {"type": "name_score", "relation": "similar", "value": result.name_score},
        {"type": "evidence_coverage", "relation": "coverage", "value": result.evidence_coverage},
    ]
    if result.year_match is not None:
        evidence.append({"type": "year_match", "relation": "similar", "value": result.year_match})
    if result.duration_match is not None:
        evidence.append({"type": "duration_match", "relation": "similar", "value": result.duration_match})
    return evidence


def _match_names(session_local, job_id: str, filters: JobFilters | None = None) -> None:
    """Namensbasierte Kandidaten-Paare bilden (Phase B, Slice 2).

    Bewusst keine transitive Gruppierung (docs/02 §3): jedes Paar wird
    einzeln als MatchRecord gespeichert, der Nutzer begutachtet selbst.
    Bucketierung über das erste Titelwort vermeidet einen globalen
    O(n²)-Vergleich; Top-K pro Datei und eine Gesamtpaargrenze begrenzen
    den Aufwand zusätzlich.

    Bestehende Paare bleiben nicht für immer unverändert stehen: ändert sich
    der Titel/Jahr/Dauer einer beteiligten Datei (neuer `_name_match_fingerprint`),
    wird das Paar hier erneut bewertet statt übersprungen. War es bereits von
    einem Menschen geprüft (Review-Status != "open"), wird die neue Bewertung
    nicht stillschweigend über die alte geschrieben — stattdessen wird das
    bestehende Review als `stale` markiert, damit die Änderung sichtbar auffällt.

    `filters.name_threshold`/`filters.candidate_limit_per_file` überschreiben,
    nur für diesen Job, die sonst admin-/config-weiten Schwellen (docs/04:
    Pro-Job-Filter `name_threshold`/`candidate_limit_per_file`).
    """
    filters = filters or JobFilters()
    settings = get_settings()
    scan = settings.scan

    _update_title_hints(session_local)

    with session_local() as db:
        candidate_min_score, strong_min_score, top_k, max_pairs = _effective_name_thresholds(db, scan)
        if filters.name_threshold is not None:
            candidate_min_score = filters.name_threshold
        if filters.candidate_limit_per_file is not None:
            top_k = filters.candidate_limit_per_file

        rows = (
            db.query(File, Media)
            .join(Media, Media.file_id == File.id)
            .filter(File.state == "active", File.media_type == "video", Media.title_guess.isnot(None))
            .all()
        )
        inputs = [
            NameCandidateInput(
                file_id=f.id,
                title_guess=media.title_guess,
                year_guess=media.year_guess,
                year_confident=bool(media.year_confident),
                duration_ms=media.duration_ms,
                season=media.season,
                episode=media.episode,
            )
            for f, media in rows
        ]
        candidates_by_file_id = {item.file_id: item for item in inputs}

        exact_pairs = {
            frozenset((m.left_file_id, m.right_file_id))
            for m in db.query(MatchRecord).filter(MatchRecord.method == "full_hash").all()
        }

        buckets: dict[str, list[NameCandidateInput]] = {}
        for item in inputs:
            key = bucket_key(item.title_guess)
            if key is None:
                continue
            buckets.setdefault(key, []).append(item)

        existing_records = db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").all()
        existing_pairs: dict[tuple[str, str], MatchRecord] = {
            (m.left_file_id, m.right_file_id): m for m in existing_records
        }
        reviewed_pair_ids = {
            r.target_id
            for r in db.query(Review)
            .filter(Review.target_type == "pair", Review.status != "open")
            .all()
        }

        # 1) Bestehende Paare: neu bewerten, falls sich die Eingaben geändert haben.
        for (left_id, right_id), record in existing_pairs.items():
            left = candidates_by_file_id.get(left_id)
            right = candidates_by_file_id.get(right_id)
            if left is None or right is None:
                # Datei nicht mehr aktiv/kein erkannter Titel mehr — Eingaben
                # für dieses Paar nicht mehr verfügbar, nicht stillschweigend
                # als weiterhin gültig stehen lassen.
                record.stale = True
                continue
            fingerprint = _name_match_fingerprint(left, right)
            if fingerprint == record.match_input_signature:
                continue
            result = evaluate_pair(
                left,
                right,
                candidate_min_score=candidate_min_score,
                strong_min_score=strong_min_score,
            )
            was_reviewed = record.id in reviewed_pair_ids
            record.match_input_signature = fingerprint
            if result is None:
                # Nicht mehr kandidatentauglich — alten Beleg nicht löschen
                # (ggf. schon von Hand geprüft), nur als veraltet kennzeichnen.
                record.stale = True
                continue
            record.evidence_json = json.dumps(_name_match_evidence(result), ensure_ascii=False)
            record.conflicts_json = json.dumps(result.conflicts, ensure_ascii=False)
            record.category = result.category
            record.name_score = result.name_score
            record.evaluated_at = datetime.now(timezone.utc)
            # Nur flaggen, wenn schon jemand eine Entscheidung dazu getroffen
            # hatte — sonst still aktualisieren, niemand hat es noch begutachtet.
            record.stale = was_reviewed
        db.commit()

        # 2) Neue Kandidatenpaare suchen (wie bisher).
        pair_count = 0
        candidates_per_file: dict[str, int] = {}
        for bucket_items in buckets.values():
            for i in range(len(bucket_items)):
                for j in range(i + 1, len(bucket_items)):
                    if pair_count >= max_pairs:
                        break
                    a, b = bucket_items[i], bucket_items[j]
                    if frozenset((a.file_id, b.file_id)) in exact_pairs:
                        continue
                    if candidates_per_file.get(a.file_id, 0) >= top_k:
                        continue
                    if candidates_per_file.get(b.file_id, 0) >= top_k:
                        continue
                    left_id, right_id = sorted([a.file_id, b.file_id])
                    if (left_id, right_id) in existing_pairs:
                        continue
                    left, right = (a, b) if a.file_id == left_id else (b, a)
                    result = evaluate_pair(
                        left,
                        right,
                        candidate_min_score=candidate_min_score,
                        strong_min_score=strong_min_score,
                    )
                    if result is None:
                        continue
                    pair_count += 1
                    candidates_per_file[a.file_id] = candidates_per_file.get(a.file_id, 0) + 1
                    candidates_per_file[b.file_id] = candidates_per_file.get(b.file_id, 0) + 1
                    new_record = MatchRecord(
                        left_file_id=left_id,
                        right_file_id=right_id,
                        method="name_fuzzy",
                        algorithm_version=NAME_MATCH_VERSION,
                        category=result.category,
                        evidence_json=json.dumps(_name_match_evidence(result), ensure_ascii=False),
                        conflicts_json=json.dumps(result.conflicts, ensure_ascii=False),
                        name_score=result.name_score,
                        match_input_signature=_name_match_fingerprint(left, right),
                    )
                    db.add(new_record)
                    existing_pairs[(left_id, right_id)] = new_record
                if pair_count >= max_pairs:
                    break
            if pair_count >= max_pairs:
                break
        db.commit()


def run_job_sync(job_id: str) -> None:
    session_local = get_sessionmaker()
    checker = CooperativeChecker(session_local, job_id)
    progress = ProgressState()

    with session_local() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.state = "running"
        job.started_at = datetime.now(timezone.utc)
        job.heartbeat_at = datetime.now(timezone.utc)
        job.lease_token = str(uuid.uuid4())
        job.stage = "discover"
        job_roots = db.query(JobRoot).filter(JobRoot.job_id == job_id).all()
        root_ids = [jr.root_id for jr in job_roots]
        profile = job.profile
        filters = _load_job_filters(job.options_json)
        db.commit()

    final_state = "completed"
    message = None
    try:
        with session_local() as db:
            roots = db.query(Root).filter(Root.id.in_(root_ids), Root.enabled.is_(True)).all()
        any_partial = False
        for root in roots:
            completeness = _discover_root(session_local, job_id, root, checker, progress, filters)
            if completeness != "complete":
                any_partial = True
            with session_local() as db:
                jr = (
                    db.query(JobRoot)
                    .filter(JobRoot.job_id == job_id, JobRoot.root_id == root.id)
                    .first()
                )
                if jr:
                    jr.stage = "discover_done"
                    jr.completeness = completeness
                    jr.discovered_count = progress.discovered
                    db.commit()

        # progress.start_stage(None) vor jedem Stufenwechsel: ohne das würde ein
        # Poll genau in diesem Moment noch stage_total/stage_processed/stage_detail
        # der VORHERIGEN Stufe unter dem neuen job.stage-Namen anzeigen (z. B.
        # "Technische Metadaten" mit dem Vollhash-Zählerstand) - _hash_candidates/
        # _extract_metadata überschreiben das sofort selbst wieder mit der
        # eigenen, korrekten Gesamtzahl; match/name_match/report kennen keine
        # Gesamtzahl und bleiben deshalb bewusst auf None (kein Balken).
        if profile == "exact":
            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="hash")
            _hash_candidates(session_local, job_id, checker, progress)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="match")
            _build_exact_groups(session_local, job_id)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="metadata")
            _extract_metadata(session_local, job_id, checker, progress)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="name_match")
            _match_names(session_local, job_id, filters)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="report")
        elif profile == "name_only":
            # Schonender Schnelldurchlauf (docs/03: HDD-Last reduzieren): bewusst
            # OHNE Voll-/Teilhash-Stufe (das teure Lesen ganzer Dateien). ffprobe/
            # Pillow liest nur Datei-Header/-Metadaten, kein Komplettdurchlauf.
            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="metadata")
            _extract_metadata(session_local, job_id, checker, progress)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="name_match")
            _match_names(session_local, job_id, filters)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="report")
        elif profile == "fingerprint":
            # Perzeptuelle Ähnlichkeitssuche (Phase D) — bewusst eigenes,
            # separat zu wählendes Profil (docs/02 §4: "hohe Belastung
            # bewusst starten"), nicht Teil von "exact"/"name_only". Metadaten
            # laufen zuerst, da die Video-Fingerprint-Extraktion die bereits
            # per ffprobe bekannte Laufzeit braucht (siehe _extract_fingerprints).
            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="metadata")
            _extract_metadata(session_local, job_id, checker, progress)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="fingerprint")
            _extract_fingerprints(session_local, job_id, checker, progress)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="fingerprint_match")
            _match_fingerprints(session_local, job_id)

            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="report")
        else:
            progress.start_stage(None)
            _save_progress(session_local, job_id, progress, stage="report")

        final_state = "completed_with_errors" if (any_partial or progress.errors) else "completed"
    except JobStopped as stop:
        final_state = "canceled" if stop.reason == "canceled" else "paused"
        message = f"Gestoppt: {stop.reason}"
    except Exception as exc:  # noqa: BLE001 - Job darf Worker-Loop nicht crashen
        logger.exception("Job %s fehlgeschlagen", job_id)
        final_state = "failed"
        message = str(exc)

    with session_local() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.state = final_state
        job.cancel_requested = False
        job.pause_requested = False
        job.progress_json = json.dumps(progress.as_dict())
        job.message = message
        if final_state in ("completed", "completed_with_errors", "canceled", "failed"):
            job.finished_at = datetime.now(timezone.utc)
        db.commit()


def recover_interrupted_jobs() -> int:
    """Beim Containerstart: verwaiste laufende Jobs als unterbrochen markieren."""
    session_local = get_sessionmaker()
    count = 0
    with session_local() as db:
        stale_jobs = (
            db.query(Job)
            .filter(Job.state.in_(["running", "pausing", "canceling"]))
            .all()
        )
        for job in stale_jobs:
            job.state = "interrupted"
            job.finished_at = datetime.now(timezone.utc)
            job.message = "Prozess wurde neu gestartet; Job wurde als unterbrochen markiert."
            count += 1
        db.commit()
    return count


def claim_next_job() -> str | None:
    session_local = get_sessionmaker()
    with session_local() as db:
        job = (
            db.query(Job)
            .filter(Job.state == "queued")
            .order_by(Job.created_at.asc())
            .first()
        )
        if job is None:
            return None
        job.state = "running"
        job.heartbeat_at = datetime.now(timezone.utc)
        db.commit()
        return job.id
