from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class SetupRequest(BaseModel):
    token: str
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=256)


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: str
    username: str
    role: str

    model_config = {"from_attributes": True}


class RootCreate(BaseModel):
    label: str = Field(min_length=1, max_length=128)
    container_path: str
    host_display_hint: str | None = None
    view_mode: Literal["logical", "physical"] = "logical"
    enabled: bool = False
    exclude_globs: list[str] = Field(default_factory=list)


class RootUpdate(BaseModel):
    label: str | None = None
    host_display_hint: str | None = None
    enabled: bool | None = None
    exclude_globs: list[str] | None = None


class RootOut(BaseModel):
    id: str
    label: str
    container_path: str
    host_display_hint: str | None
    view_mode: str
    enabled: bool
    exclude_globs: list[str]
    validation_status: str
    validation_message: str | None
    last_validated_at: datetime | None
    created_at: datetime
    updated_at: datetime
    cleanup_enabled: bool


class DirectoryEntryOut(BaseModel):
    name: str
    is_dir: bool
    is_symlink: bool


class DiscoveredRootOut(BaseModel):
    name: str
    container_path: str
    validation_status: str
    validation_message: str


class BrowseEntryOut(BaseModel):
    """Ein Unterordner beim Durchklicken des Verzeichnis-Browsers (nie eine
    Datei oder ein Symlink — für die Root-Auswahl irrelevant/nicht gefolgt)."""

    name: str
    container_path: str
    already_root: bool
    already_root_label: str | None = None


class BrowseResultOut(BaseModel):
    """Der aktuell angezeigte Ordner des Verzeichnis-Browsers (ab scan_base),
    zum Auswählen eines Root-Pfads ohne ihn blind eintippen zu müssen."""

    relative_path: str
    container_path: str
    is_scan_base: bool
    already_root: bool
    already_root_label: str | None = None
    entries: list[BrowseEntryOut]


class JobCreateRequest(BaseModel):
    root_ids: list[str] = Field(min_length=1)
    profile: Literal["inventory", "exact", "name_only", "fingerprint"] = "exact"
    # Pro-Job-Filter (docs/04, Beispiel-Scan-Request): schränken nur ein, was
    # *dieser* Job neu inventarisiert/bewertet — bereits indexierte Dateien
    # bleiben unabhängig davon Teil des Gesamtindex (siehe app.scanner).
    media_types: list[Literal["video", "image", "audio", "other"]] | None = None
    extensions: list[str] | None = None
    min_size_bytes: int | None = Field(default=None, ge=0)
    name_threshold: int | None = Field(default=None, ge=0, le=100)
    candidate_limit_per_file: int | None = Field(default=None, ge=1, le=50)

    @field_validator("root_ids")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @field_validator("media_types", "extensions")
    @classmethod
    def _dedupe_nonempty(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        deduped = list(dict.fromkeys(v))
        return deduped or None

    @field_validator("extensions")
    @classmethod
    def _normalize_extensions(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return list(dict.fromkeys(e.lower().lstrip(".") for e in v))


def _parse_time_of_day(v: str) -> str:
    parts = v.split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError("time_of_day muss im Format HH:MM sein")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time_of_day muss zwischen 00:00 und 23:59 liegen")
    return f"{hour:02d}:{minute:02d}"


def _parse_weekdays(v: list[int]) -> list[int]:
    deduped = sorted(set(v))
    if any(not (0 <= d <= 6) for d in deduped):
        raise ValueError("weekdays muss Werte 0 (Montag) bis 6 (Sonntag) enthalten")
    return deduped


class ScheduleCreateRequest(BaseModel):
    root_id: str
    profile: Literal["inventory", "exact", "name_only", "fingerprint"] = "exact"
    time_of_day: str
    weekdays: list[int] = Field(default_factory=list)
    enabled: bool = True

    @field_validator("time_of_day")
    @classmethod
    def _validate_time(cls, v: str) -> str:
        return _parse_time_of_day(v)

    @field_validator("weekdays")
    @classmethod
    def _validate_weekdays(cls, v: list[int]) -> list[int]:
        return _parse_weekdays(v)


class ScheduleUpdate(BaseModel):
    profile: Literal["inventory", "exact", "name_only", "fingerprint"] | None = None
    time_of_day: str | None = None
    weekdays: list[int] | None = None
    enabled: bool | None = None

    @field_validator("time_of_day")
    @classmethod
    def _validate_time(cls, v: str | None) -> str | None:
        return None if v is None else _parse_time_of_day(v)

    @field_validator("weekdays")
    @classmethod
    def _validate_weekdays(cls, v: list[int] | None) -> list[int] | None:
        return None if v is None else _parse_weekdays(v)


class ScheduleOut(BaseModel):
    id: str
    root_id: str
    root_label: str
    profile: str
    time_of_day: str
    weekdays: list[int]
    enabled: bool
    last_triggered_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class JobRootOut(BaseModel):
    root_id: str
    label: str
    stage: str
    discovered_count: int
    processed_count: int
    error_count: int
    completeness: str


class JobOut(BaseModel):
    id: str
    profile: str
    state: str
    stage: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    heartbeat_at: datetime | None
    progress: dict[str, Any]
    message: str | None
    roots: list[JobRootOut] = Field(default_factory=list)
    filters: dict[str, Any] = Field(default_factory=dict)
    triggered_by_schedule_label: str | None = None


class ScanErrorOut(BaseModel):
    id: str
    root_id: str | None
    relative_path: str | None
    stage: str
    code: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MediaOut(BaseModel):
    kind: str
    source: str
    status: str
    error_message: str | None
    duration_ms: int | None
    width: int | None
    height: int | None
    fps_num: int | None
    fps_den: int | None
    video_codec: str | None
    container: str | None
    bitrate_bps: int | None
    bit_depth: int | None
    audio_codec: str | None
    audio_channels: int | None
    audio_languages: list[str]
    subtitle_languages: list[str]
    hdr_hint: str | None
    image_format: str | None
    has_alpha: bool | None
    is_animated: bool | None
    exif_taken_at: datetime | None
    sample_rate_hz: int | None
    lossless: bool | None
    extracted_at: datetime
    title_guess: str | None = None
    title_guess_source: str | None = None
    year_guess: int | None = None
    year_confident: bool | None = None
    edition_raw: str | None = None
    season: int | None = None
    episode: int | None = None
    episode_is_absolute: bool | None = None
    is_special: bool | None = None
    tmdb_id: int | None = None
    tmdb_title: str | None = None
    tmdb_year: int | None = None
    tmdb_confirmed_at: datetime | None = None


class FileOut(BaseModel):
    id: str
    root_id: str
    root_label: str
    relative_path: str
    size_bytes: int
    extension: str
    media_type: str
    state: str
    is_empty: bool
    full_hash: str | None
    partial_hash: str | None
    has_hardlink_sibling: bool = False
    # Dateisystem-mtime der Quelldatei selbst (nicht wann der Scan sie zuerst/zuletzt sah).
    modified_at: datetime
    first_seen_at: datetime
    last_seen_at: datetime
    last_indexed_at: datetime | None
    media: MediaOut | None = None


class PageMeta(BaseModel):
    total: int
    limit: int
    offset: int


class FilesPage(BaseModel):
    items: list[FileOut]
    page: PageMeta


class MatchOut(BaseModel):
    id: str
    left_file_id: str
    right_file_id: str
    left_relative_path: str
    left_root_label: str
    right_relative_path: str
    right_root_label: str
    method: str
    algorithm_version: str
    category: str
    evidence: list[dict]
    conflicts: list[dict]
    evaluated_at: datetime
    stale: bool
    name_score: int | None = None


class GroupMemberOut(BaseModel):
    file: FileOut
    role: str


class GroupOut(BaseModel):
    id: str
    type: str
    stable_key: str
    representative_file_id: str | None
    member_count: int
    logical_total_bytes: int
    review_status: str
    created_at: datetime
    updated_at: datetime


class GroupsPage(BaseModel):
    items: list[GroupOut]
    page: PageMeta


class ReviewUpdate(BaseModel):
    status: Literal["open", "reviewed", "intentional_variant", "not_duplicate"]
    note: str | None = None
    chosen_keep_file_ids: list[str] = Field(default_factory=list)


class ReviewOut(BaseModel):
    target_type: str
    target_id: str
    status: str
    note: str | None
    chosen_keep_file_ids: list[str]
    updated_at: datetime


class GroupDetailOut(GroupOut):
    members: list[GroupMemberOut]
    matches: list[MatchOut]
    review: ReviewOut | None


class ComparisonRequest(BaseModel):
    file_ids: list[str] = Field(min_length=2, max_length=6)
    reference_file_id: str | None = None
    chosen_keep_file_ids: list[str] = Field(default_factory=list)
    quality_profile: str = "default"


class CriterionResultOut(BaseModel):
    criterion_key: str
    label: str
    value_display: str
    verdict: str


class ComparisonFileOut(BaseModel):
    file: FileOut
    is_reference: bool
    evidence_vs_reference: list[dict]
    match_category: str | None = None
    match_conflicts: list[dict] = Field(default_factory=list)
    match_evaluated_at: datetime | None = None
    match_stale: bool = False
    quality_results: list[CriterionResultOut] = Field(default_factory=list)


class ComparisonOut(BaseModel):
    files: list[ComparisonFileOut]
    logical_total_bytes: int
    hypothetical_saving_bytes: int | None
    stale: bool
    quality_profile: str


class QualityProfileOut(BaseModel):
    id: str
    label: str
    description: str


class DashboardOut(BaseModel):
    setup_complete: bool
    indexed_files: int
    logical_bytes: int
    empty_files: int
    exact_duplicate_groups: int
    open_reviews: int
    estimated_saving_bytes: int
    last_completed_job_at: datetime | None
    active_job: JobOut | None
    root_status: list[RootOut]


class HealthOut(BaseModel):
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)


class TmdbSettingsOut(BaseModel):
    enabled: bool
    has_api_key: bool


class TmdbSettingsUpdate(BaseModel):
    enabled: bool
    # None = Schlüssel unverändert lassen; "" = Schlüssel löschen. Nie zurückgegeben
    # (write-only, siehe docs/05: "Secrets-Felder Write-only, nach Speichern maskiert").
    api_key: str | None = None


class TmdbCandidateOut(BaseModel):
    tmdb_id: int
    title: str
    year: int | None
    overview: str | None


class TmdbConfirmRequest(BaseModel):
    tmdb_id: int
    title: str = Field(min_length=1, max_length=256)
    year: int | None = Field(default=None, ge=1870, le=2200)


class MaintenanceStatusOut(BaseModel):
    job_retention_days: int
    last_vacuum_at: datetime | None


class MaintenanceRunOut(BaseModel):
    pruned_jobs: int
    vacuumed: bool


class CleanupStatusOut(BaseModel):
    """Globaler Status der Aufräumfunktion (siehe AGENTS.md Abschnitt 2,
    "Eng gefasste Ausnahme"). Kein Secret — nur ob/wohin konfiguriert, damit
    das Frontend den Hinweis ("erst MDI_QUARANTINE_DIR setzen") anzeigen kann."""

    enabled: bool
    quarantine_dir: str | None


class GpuStatusOut(BaseModel):
    """Ehrlicher Klartext-Status der optionalen GPU-Erkennung fürs Video-
    Fingerprinting (siehe app/gpu_accel.py). `method` ist `null`, solange
    keine Hardware-Beschleunigung läuft — dann verarbeitet die App rein per
    Software weiter, niemals ein harter Fehler."""
    accel_mode: str
    available: bool
    method: str | None
    detail: str


class RootContentTypeHintOut(BaseModel):
    """Rein informativer Hinweis, kein Automatismus: welcher Medientyp unter
    diesem Root laut bereits gescannten Dateien überwiegt. `dominant` ist
    `null`, solange noch keine Datei indexiert ist, und `"mixed"`, wenn kein
    Typ klar überwiegt (siehe media_type.py::classify)."""

    dominant: str | None
    counts: dict[str, int]
    sample_size: int


class QuarantinePlanItemOut(BaseModel):
    file_id: str
    relative_path: str
    quarantine_path: str


class QuarantinePlanOut(BaseModel):
    group_id: str
    items: list[QuarantinePlanItemOut]


class QuarantineResultItemOut(BaseModel):
    file_id: str
    relative_path: str
    status: Literal["moved", "error"]
    detail: str | None = None


class QuarantineResultOut(BaseModel):
    group_id: str
    items: list[QuarantineResultItemOut]
