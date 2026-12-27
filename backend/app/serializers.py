from __future__ import annotations

import json

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import File, Root
from app.schemas import FileOut, JobOut, JobRootOut, MatchOut, RootOut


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
    )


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


def file_to_out(db: Session, f: File, root_label: str | None = None) -> FileOut:
    label = root_label
    if label is None:
        root = db.get(Root, f.root_id)
        label = root.label if root else "?"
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
        first_seen_at=f.first_seen_at,
        last_seen_at=f.last_seen_at,
        last_indexed_at=f.last_indexed_at,
    )


def match_to_out(m) -> MatchOut:  # noqa: ANN001
    return MatchOut(
        id=m.id,
        left_file_id=m.left_file_id,
        right_file_id=m.right_file_id,
        method=m.method,
        algorithm_version=m.algorithm_version,
        category=m.category,
        evidence=json.loads(m.evidence_json or "[]"),
        conflicts=json.loads(m.conflicts_json or "[]"),
        evaluated_at=m.evaluated_at,
        stale=m.stale,
    )


def job_to_out(db: Session, job) -> JobOut:  # noqa: ANN001
    from app.models import JobRoot, Root as RootModel

    roots = db.query(JobRoot).filter(JobRoot.job_id == job.id).all()
    root_labels = {r.id: r.label for r in db.query(RootModel).all()}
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
    )
