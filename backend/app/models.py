from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # admin | viewer
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)


class SessionToken(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    csrf_secret: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[User] = relationship()


class Root(Base):
    __tablename__ = "roots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    container_path: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    host_display_hint: Mapped[str | None] = mapped_column(String(1024))
    view_mode: Mapped[str] = mapped_column(String(16), default="logical")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_globs_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validation_status: Mapped[str] = mapped_column(String(32), default="unvalidated")
    validation_message: Mapped[str | None] = mapped_column(Text)
    # Aufräumfunktion (Quarantäne), siehe AGENTS.md Abschnitt 2 "Eng gefasste
    # Ausnahme": nur scharf, wenn zusätzlich MDI_QUARANTINE_DIR gesetzt ist UND
    # der Mount dieser Root zum Zeitpunkt des Aktivierens bestätigt beschreibbar
    # war (app/path_safety.py::validate_root_cleanup_mount). Default False.
    cleanup_enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class File(Base):
    __tablename__ = "files"
    __table_args__ = (
        UniqueConstraint("root_id", "relative_path", name="uq_files_root_relpath"),
        Index("ix_files_root_size", "root_id", "size_bytes"),
        Index("ix_files_full_hash", "full_hash"),
        Index("ix_files_state", "state"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    root_id: Mapped[str] = mapped_column(String(36), ForeignKey("roots.id", ondelete="CASCADE"))
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mtime_ns: Mapped[int] = mapped_column(Integer, nullable=False)
    ctime_ns: Mapped[int | None] = mapped_column(Integer)
    inode: Mapped[int | None] = mapped_column(Integer)
    dev: Mapped[int | None] = mapped_column(Integer)
    nlink: Mapped[int | None] = mapped_column(Integer)
    extension: Mapped[str] = mapped_column(String(32), default="")
    media_type: Mapped[str] = mapped_column(String(16), default="other")
    # active|missing|error|quarantined. "quarantined": bewusst per Aufräumfunktion
    # aus der Quelle verschoben (app/cleanup.py) — eigener Wert statt "missing",
    # damit ein beabsichtigtes Verschieben nie wie ein unerwarteter Datenverlust
    # aussieht (siehe AGENTS.md: "niemals Dateien als verschwunden markieren").
    state: Mapped[str] = mapped_column(String(16), default="active")
    stat_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    partial_hash: Mapped[str | None] = mapped_column(String(64))
    partial_hash_algo: Mapped[str | None] = mapped_column(String(16))
    full_hash: Mapped[str | None] = mapped_column(String(64))
    full_hash_algo: Mapped[str | None] = mapped_column(String(16))
    hash_input_signature: Mapped[str | None] = mapped_column(String(128))
    is_empty: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen_job_id: Mapped[str | None] = mapped_column(String(36))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    root: Mapped[Root] = relationship()


class Media(Base):
    """Technische Metadaten einer Datei (Phase B, Slice 1). 1:1 zu File."""

    __tablename__ = "media"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    file_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("files.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # video|image|audio

    # Video
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    fps_num: Mapped[int | None] = mapped_column(Integer)
    fps_den: Mapped[int | None] = mapped_column(Integer)
    video_codec: Mapped[str | None] = mapped_column(String(32))
    container: Mapped[str | None] = mapped_column(String(32))
    bitrate_bps: Mapped[int | None] = mapped_column(Integer)
    bit_depth: Mapped[int | None] = mapped_column(Integer)
    audio_codec: Mapped[str | None] = mapped_column(String(32))
    audio_channels: Mapped[int | None] = mapped_column(Integer)
    audio_languages_json: Mapped[str] = mapped_column(Text, default="[]")
    subtitle_languages_json: Mapped[str] = mapped_column(Text, default="[]")
    hdr_hint: Mapped[str | None] = mapped_column(String(32))

    # Bild (width/height oben mitgenutzt)
    image_format: Mapped[str | None] = mapped_column(String(16))
    has_alpha: Mapped[bool | None] = mapped_column(Boolean)
    is_animated: Mapped[bool | None] = mapped_column(Boolean)
    exif_taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Audio (duration_ms/audio_codec/audio_channels/bitrate_bps oben mitgenutzt)
    sample_rate_hz: Mapped[int | None] = mapped_column(Integer)
    lossless: Mapped[bool | None] = mapped_column(Boolean)

    # Gemeinsam
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # ffprobe|pillow
    algorithm_version: Mapped[str] = mapped_column(String(16), nullable=False)
    input_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    status: Mapped[str] = mapped_column(String(16), default="ok")  # ok|error|unsupported
    error_message: Mapped[str | None] = mapped_column(Text)

    # Titel-/Jahr-/Edition-/Episodenerkennung (Phase B, Slice 2, nur Video
    # vorerst) — unabhängig von der technischen Extraktion versioniert, da
    # sich die Parsing-Heuristik separat weiterentwickeln kann.
    title_guess: Mapped[str | None] = mapped_column(String(256))
    title_guess_source: Mapped[str | None] = mapped_column(String(16))  # filename|parent_folder
    year_guess: Mapped[int | None] = mapped_column(Integer)
    year_confident: Mapped[bool | None] = mapped_column(Boolean)
    edition_raw: Mapped[str | None] = mapped_column(String(64))
    season: Mapped[int | None] = mapped_column(Integer)
    episode: Mapped[int | None] = mapped_column(Integer)
    episode_is_absolute: Mapped[bool | None] = mapped_column(Boolean)
    is_special: Mapped[bool | None] = mapped_column(Boolean)
    name_parse_version: Mapped[str | None] = mapped_column(String(16))

    # TMDb-Zuordnung (optionale Anreicherung) — immer manuell vom Nutzer
    # bestätigt, nie automatisch zugewiesen (AGENTS.md: keine aggressive
    # automatische Zuweisung, Kandidaten bei Mehrdeutigkeit manuell bestätigen).
    tmdb_id: Mapped[int | None] = mapped_column(Integer)
    tmdb_title: Mapped[str | None] = mapped_column(String(256))
    tmdb_year: Mapped[int | None] = mapped_column(Integer)
    tmdb_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tmdb_confirmed_by_user_id: Mapped[str | None] = mapped_column(String(36))


class Fingerprint(Base):
    """Perzeptuelle Fingerprints einer Datei (Phase D). 1:1 zu File, analog Media."""

    __tablename__ = "fingerprints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    file_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("files.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # video|image|audio

    # Bild (und je ein Frame bei Video, siehe frame_hashes_json)
    phash_hex: Mapped[str | None] = mapped_column(String(16))

    # Video: Liste aus {"t_ms": int, "phash_hex": str} für die ausgewerteten
    # Sample-Frames; sampled_frame_count/sampled_duration_ms rein zur
    # Transparenz im UI (Sampling-Parameter sichtbar machen, docs/02 §4).
    frame_hashes_json: Mapped[str | None] = mapped_column(Text)
    sampled_frame_count: Mapped[int | None] = mapped_column(Integer)
    sampled_duration_ms: Mapped[int | None] = mapped_column(Integer)

    # Audio: rohe Chromaprint-Werte (Liste 32-Bit-Ints als JSON) + die von
    # fpcalc tatsächlich analysierte Länge (kann kürzer als duration_ms sein).
    chroma_raw_json: Mapped[str | None] = mapped_column(Text)
    chroma_duration_s: Mapped[float | None] = mapped_column(Float)

    algorithm_version: Mapped[str] = mapped_column(String(16), nullable=False)
    input_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    status: Mapped[str] = mapped_column(String(16), default="ok")  # ok|error|unsupported
    error_message: Mapped[str | None] = mapped_column(Text)


class Schedule(Base):
    """Geplanter Scan: ein Profil auf einer Root zu einer Tageszeit (Europe/Berlin
    Wanduhrzeit, konsistent mit der sonstigen UI-Zeitdarstellung), optional nur an
    bestimmten Wochentagen. Vom Scheduler-Hintergrundtask ausgewertet (app/scheduler.py)."""

    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    root_id: Mapped[str] = mapped_column(String(36), ForeignKey("roots.id", ondelete="CASCADE"), nullable=False)
    profile: Mapped[str] = mapped_column(String(32), nullable=False)
    time_of_day: Mapped[str] = mapped_column(String(5), nullable=False)  # "HH:MM"
    weekdays_json: Mapped[str] = mapped_column(Text, default="[]")  # [] = täglich, sonst 0=Mo..6=So
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile: Mapped[str] = mapped_column(String(32), nullable=False)
    options_json: Mapped[str] = mapped_column(Text, default="{}")
    state: Mapped[str] = mapped_column(String(24), default="queued")
    stage: Mapped[str] = mapped_column(String(24), default="discover")
    triggered_by_user_id: Mapped[str | None] = mapped_column(String(36))
    triggered_by_schedule_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("schedules.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cursor_json: Mapped[str] = mapped_column(Text, default="{}")
    progress_json: Mapped[str] = mapped_column(Text, default="{}")
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    pause_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    lease_token: Mapped[str | None] = mapped_column(String(36))
    message: Mapped[str | None] = mapped_column(Text)


class JobRoot(Base):
    __tablename__ = "job_roots"
    __table_args__ = (UniqueConstraint("job_id", "root_id", name="uq_job_roots"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"))
    root_id: Mapped[str] = mapped_column(String(36), ForeignKey("roots.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(24), default="pending")
    discovered_count: Mapped[int] = mapped_column(Integer, default=0)
    processed_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    completeness: Mapped[str] = mapped_column(String(16), default="unknown")


class ScanError(Base):
    __tablename__ = "scan_errors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"))
    root_id: Mapped[str | None] = mapped_column(String(36))
    relative_path: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[str] = mapped_column(String(24))
    code: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # exact_duplicate (Phase A)
    stable_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    representative_file_id: Mapped[str | None] = mapped_column(String(36))
    rule_version: Mapped[str] = mapped_column(String(16), default="exact-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "file_id", name="uq_group_member"),
        # `file_id` steht hier nur als zweite Spalte im Unique-Index oben, der
        # damit für ein Lookup/Kaskaden-Löschen nach file_id allein (z. B. beim
        # Entfernen einer Root mit sehr vielen Dateien) nicht nutzbar ist —
        # ohne diesen eigenen Index führt SQLite dafür einen vollen
        # Tabellenscan aus, pro gelöschter Datei. Fehlte bisher und machte das
        # Löschen großer Roots praktisch unbrauchbar langsam.
        Index("ix_group_members_file_id", "file_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    group_id: Mapped[str] = mapped_column(String(36), ForeignKey("groups.id", ondelete="CASCADE"))
    file_id: Mapped[str] = mapped_column(String(36), ForeignKey("files.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16), default="member")


class MatchRecord(Base):
    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint(
            "left_file_id", "right_file_id", "method", "algorithm_version", name="uq_match"
        ),
        # `right_file_id` ist nur die zweite Spalte im Unique-Index oben und
        # damit für ein Lookup/Kaskaden-Löschen nach right_file_id allein
        # nicht nutzbar (left_file_id dagegen schon, als führende Spalte) —
        # ohne diesen eigenen Index führt SQLite beim Entfernen einer Root
        # pro gelöschter Datei einen vollen Tabellenscan über alle Treffer
        # aus, um Paare zu finden, in denen die Datei die *rechte* Seite ist.
        Index("ix_matches_right_file_id", "right_file_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    left_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("files.id", ondelete="CASCADE"))
    right_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("files.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(32), nullable=False)  # full_hash (Phase A)
    algorithm_version: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    conflicts_json: Mapped[str] = mapped_column(Text, default="[]")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)
    # Denormalisiert aus evidence_json (dort weiterhin die Quelle der Wahrheit), nur für
    # method="name_fuzzy" gesetzt — erlaubt serverseitiges Sortieren/Filtern nach der
    # Namensähnlichkeit (0-100), ohne das JSON-Feld bei jeder Abfrage parsen zu müssen.
    name_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Signatur der Eingaben (bei "name_fuzzy": Titel/Jahr/Dauer/Staffel/Episode
    # beider Seiten; bei "image_phash"/"video_phash"/"audio_chromaprint":
    # Fingerprint.input_signature beider Seiten), mit der dieser Treffer
    # zuletzt bewertet wurde. Ändert sich einer der Werte, wird das Paar beim
    # nächsten Scan neu bewertet statt für immer unverändert stehen zu bleiben
    # (vorher bei Namensabgleich: stale blieb technisch immer False, siehe
    # PROJEKTSTATUS.md). Methodenübergreifend genutzt, daher methodenneutral
    # benannt (bis 28.12.2026 "name_match_fingerprint").
    match_input_signature: Mapped[str | None] = mapped_column(String(512), nullable=True)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("target_type", "target_id", name="uq_review_target"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)  # group|pair
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open")
    note: Mapped[str | None] = mapped_column(Text)
    chosen_keep_file_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)


class AuditLogEntry(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class QuarantineEntry(Base):
    """Protokoll jeder tatsächlichen Quarantäne-Verschiebung (app/cleanup.py).

    Getrennt vom allgemeinen AuditLogEntry, weil hier zusätzlich die beiden
    konkreten Pfade (vorher/nachher) strukturiert erhalten bleiben müssen —
    das ist die Grundlage für eine mögliche spätere "Wiederherstellen"-Funktion
    und für die manuelle Prüfung/Löschung durch den Nutzer außerhalb der App.
    """

    __tablename__ = "quarantine_entries"
    __table_args__ = (
        # Alle drei FK-Spalten tragen ondelete="CASCADE" (files/roots/groups),
        # waren aber ohne eigenen Index — beim kaskadierenden Löschen eines
        # Roots, einer Datei oder einer Gruppe hätte SQLite pro gelöschter
        # Zeile einen vollen Tabellenscan auf quarantine_entries ausgeführt,
        # genau wie zuvor bei group_members/matches (siehe ix_group_members_
        # file_id, ix_matches_right_file_id).
        Index("ix_quarantine_entries_file_id", "file_id"),
        Index("ix_quarantine_entries_root_id", "root_id"),
        Index("ix_quarantine_entries_group_id", "group_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    file_id: Mapped[str] = mapped_column(String(36), ForeignKey("files.id", ondelete="CASCADE"))
    root_id: Mapped[str] = mapped_column(String(36), ForeignKey("roots.id", ondelete="CASCADE"))
    group_id: Mapped[str] = mapped_column(String(36), ForeignKey("groups.id", ondelete="CASCADE"))
    original_relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    quarantine_path: Mapped[str] = mapped_column(Text, nullable=False)
    performed_by_user_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
