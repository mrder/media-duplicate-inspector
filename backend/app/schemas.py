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
