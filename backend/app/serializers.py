from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import File, Group, GroupMember, Media, Review, Root
from app.schemas import FileOut, JobOut, JobRootOut, MatchOut, MediaOut, RootOut

_UNSET = object()


def root_to_out(root: Root) -> RootOut:
    return RootOut(
        id=root.id,
        label=root.label,
        container_path=root.container_path,
        host_display_hint=root.host_display_hint,
        view_mode=root.view_mode,
        enabled=root.enabled,
        exclude_globs=json.loads(root.exclude_globs_json or "[]"),
        validation_status=root.validation_status,
        validation_message=root.validation_message,
        last_validated_at=root.last_validated_at,
        created_at=root.created_at,
        updated_at=root.updated_at,
        cleanup_enabled=root.cleanup_enabled,
    )


def estimate_hardlink_aware_saving(files: list[File], kept_file_ids: set[str]) -> int:
    """Summe der Bytes aller nicht behaltenen Dateien in `files`.

    Ein Hardlink belegt keinen zusätzlichen Speicherplatz (docs/02 §5): eine
    verworfene Datei spart nur dann wirklich Bytes, wenn ihr Inode nicht über
    eine behaltene Datei weiterlebt und sein Speicherplatz nicht schon über
    eine andere verworfene Datei mit demselben Inode gezählt wurde. Gemeinsame
    Logik für `/comparisons` (nutzerseitige Behaltensauswahl) und die
    Dashboard-Kachel "Geschätztes Einsparpotenzial" (Gruppen-Repräsentant als
    Behaltensauswahl).
    """
    kept_inodes = {
        (f.dev, f.inode) for f in files if f.id in kept_file_ids and f.inode is not None and f.dev is not None
    }
    seen_inodes: set[tuple[int, int]] = set()
    total = 0
    for f in files:
        if f.id in kept_file_ids:
            continue
        inode_key = (f.dev, f.inode) if f.inode is not None and f.dev is not None else None
        if inode_key is not None:
            if inode_key in kept_inodes or inode_key in seen_inodes:
                continue
            seen_inodes.add(inode_key)
        total += f.size_bytes
    return total


def estimated_open_duplicate_saving_bytes(db: Session) -> int:
    """Summe des hypothetischen Einsparpotenzials über alle offenen exakten
    Duplikatgruppen (Dashboard-Kachel "Geschätztes Einsparpotenzial").

    "Offen" heißt: keine Review dafür oder Review-Status "open" — sobald eine
    Gruppe als reviewed/intentional_variant/not_duplicate markiert wurde, zählt
    sie nicht mehr mit (der Nutzer hat sich bereits damit befasst). Je Gruppe
    gilt der `representative_file_id` als hypothetisch "behalten"; Hardlinks
    werden über `estimate_hardlink_aware_saving` nicht doppelt gezählt. Rein
    informativ/hypothetisch, keine echte Speicherplatzmessung (docs/02 §5) —
    es wird keine Datei verändert oder gelöscht.
    """
    non_open_group_ids = {
        r.target_id
        for r in db.query(Review.target_id).filter(Review.target_type == "group", Review.status != "open")
    }
    q = db.query(Group).filter(Group.type == "exact_duplicate")
    if non_open_group_ids:
        q = q.filter(Group.id.notin_(non_open_group_ids))
    groups = q.all()
    if not groups:
        return 0
    group_ids = [g.id for g in groups]
    members = (
        db.query(GroupMember.group_id, File)
        .join(File, File.id == GroupMember.file_id)
        .filter(GroupMember.group_id.in_(group_ids))
        .all()
    )
    files_by_group: dict[str, list[File]] = {}
    for group_id, f in members:
        files_by_group.setdefault(group_id, []).append(f)

    total = 0
    for group in groups:
        files = files_by_group.get(group.id, [])
        if not files:
            continue
        kept_ids = {group.representative_file_id} if group.representative_file_id else {files[0].id}
        total += estimate_hardlink_aware_saving(files, kept_ids)
    return total


def _has_hardlink_sibling(db: Session, f: File) -> bool:
    if not f.dev or not f.inode or (f.nlink or 1) <= 1:
        return False
    count = (
        db.query(func.count(File.id))
        .filter(
            File.root_id == f.root_id,
            File.dev == f.dev,
            File.inode == f.inode,
            File.id != f.id,
            File.state == "active",
        )
        .scalar()
    )
    return bool(count)


def _media_to_out(media: Media) -> MediaOut:
    return MediaOut(
        kind=media.kind,
        source=media.source,
        status=media.status,
        error_message=media.error_message,
        duration_ms=media.duration_ms,
        width=media.width,
        height=media.height,
        fps_num=media.fps_num,
        fps_den=media.fps_den,
        video_codec=media.video_codec,
        container=media.container,
        bitrate_bps=media.bitrate_bps,
        bit_depth=media.bit_depth,
        audio_codec=media.audio_codec,
        audio_channels=media.audio_channels,
        audio_languages=json.loads(media.audio_languages_json or "[]"),
        subtitle_languages=json.loads(media.subtitle_languages_json or "[]"),
        hdr_hint=media.hdr_hint,
        image_format=media.image_format,
        has_alpha=media.has_alpha,
        is_animated=media.is_animated,
        exif_taken_at=media.exif_taken_at,
        sample_rate_hz=media.sample_rate_hz,
        lossless=media.lossless,
        extracted_at=media.extracted_at,
        title_guess=media.title_guess,
        title_guess_source=media.title_guess_source,
        year_guess=media.year_guess,
        year_confident=media.year_confident,
        edition_raw=media.edition_raw,
        season=media.season,
        episode=media.episode,
        episode_is_absolute=media.episode_is_absolute,
        is_special=media.is_special,
        tmdb_id=media.tmdb_id,
        tmdb_title=media.tmdb_title,
        tmdb_year=media.tmdb_year,
        tmdb_confirmed_at=media.tmdb_confirmed_at,
    )


def file_to_out(
    db: Session, f: File, root_label: str | None = None, media: Media | None | object = _UNSET
) -> FileOut:
    label = root_label
    if label is None:
        root = db.get(Root, f.root_id)
        label = root.label if root else "?"
    if media is _UNSET:
        media = db.query(Media).filter(Media.file_id == f.id).first()
    resolved_media = media if isinstance(media, Media) else None
    return FileOut(
        id=f.id,
        root_id=f.root_id,
        root_label=label,
        relative_path=f.relative_path,
        size_bytes=f.size_bytes,
        extension=f.extension,
        media_type=f.media_type,
        state=f.state,
        is_empty=f.is_empty,
        full_hash=f.full_hash,
        partial_hash=f.partial_hash,
        has_hardlink_sibling=_has_hardlink_sibling(db, f),
        modified_at=datetime.fromtimestamp(f.mtime_ns / 1_000_000_000, tz=UTC),
        first_seen_at=f.first_seen_at,
        last_seen_at=f.last_seen_at,
        last_indexed_at=f.last_indexed_at,
        media=_media_to_out(resolved_media) if resolved_media is not None else None,
    )


def match_to_out(db: Session, m, file_summaries: dict[str, tuple[str, str]] | None = None) -> MatchOut:  # noqa: ANN001
    def _summary(file_id: str) -> tuple[str, str]:
        if file_summaries is not None and file_id in file_summaries:
            return file_summaries[file_id]
        f = db.get(File, file_id)
        if f is None:
            return ("?", "?")
        root = db.get(Root, f.root_id)
        return (f.relative_path, root.label if root else "?")

    left_path, left_label = _summary(m.left_file_id)
    right_path, right_label = _summary(m.right_file_id)
    return MatchOut(
        id=m.id,
        left_file_id=m.left_file_id,
        right_file_id=m.right_file_id,
        left_relative_path=left_path,
        left_root_label=left_label,
        right_relative_path=right_path,
        right_root_label=right_label,
        method=m.method,
        algorithm_version=m.algorithm_version,
        category=m.category,
        evidence=json.loads(m.evidence_json or "[]"),
        conflicts=json.loads(m.conflicts_json or "[]"),
        evaluated_at=m.evaluated_at,
        stale=m.stale,
        name_score=m.name_score,
    )


def build_file_summaries(db: Session, file_ids: list[str]) -> dict[str, tuple[str, str]]:
    """Pfad/Root-Label gebündelt für mehrere Dateien laden (kein N+1)."""
    files = db.query(File).filter(File.id.in_(file_ids)).all()
    root_labels = {r.id: r.label for r in db.query(Root).all()}
    return {f.id: (f.relative_path, root_labels.get(f.root_id, "?")) for f in files}


def job_to_out(db: Session, job) -> JobOut:  # noqa: ANN001
    from app.models import JobRoot, Root as RootModel, Schedule

    roots = db.query(JobRoot).filter(JobRoot.job_id == job.id).all()
    root_labels = {r.id: r.label for r in db.query(RootModel).all()}
    schedule_label = None
    if job.triggered_by_schedule_id:
        schedule = db.get(Schedule, job.triggered_by_schedule_id)
        if schedule is not None:
            schedule_label = f"{root_labels.get(schedule.root_id, '?')} · {schedule.time_of_day}"
    return JobOut(
        id=job.id,
        profile=job.profile,
        state=job.state,
        stage=job.stage,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        heartbeat_at=job.heartbeat_at,
        progress=json.loads(job.progress_json or "{}"),
        message=job.message,
        filters=json.loads(job.options_json or "{}"),
        roots=[
            JobRootOut(
                root_id=jr.root_id,
                label=root_labels.get(jr.root_id, "?"),
                stage=jr.stage,
                discovered_count=jr.discovered_count,
                processed_count=jr.processed_count,
                error_count=jr.error_count,
                completeness=jr.completeness,
            )
            for jr in roots
        ],
        triggered_by_schedule_label=schedule_label,
    )
