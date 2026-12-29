from __future__ import annotations

import json
from pathlib import Path

import pytest


def _seed_duplicate_group(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Group, Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"cleanup test content " * 300
    (root_dir / "a.dat").write_bytes(content)
    (root_dir / "b.dat").write_bytes(content)
    (root_dir / "c.dat").write_bytes(content)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Medien", container_path=str(root_dir), enabled=True, validation_status="ok")
        db.add(root)
        db.commit()
        db.refresh(root)
        job = Job(profile="exact", state="queued", stage="discover")
        db.add(job)
        db.flush()
        db.add(JobRoot(job_id=job.id, root_id=root.id))
        db.commit()
        job_id = job.id
        root_id = root.id

    run_job_sync(job_id)

    with session_local() as db:
        group = db.query(Group).filter(Group.type == "exact_duplicate").first()
        files = {f.relative_path: f.id for f in db.query(File).all()}
        return root_id, group.id, files["a.dat"], files["b.dat"], files["c.dat"]


def _mark_reviewed(group_id: str, keep_file_ids: list[str]) -> None:
    from app.db import get_sessionmaker
    from app.models import Review

    session_local = get_sessionmaker()
    with session_local() as db:
        db.add(
            Review(
                target_type="group",
                target_id=group_id,
                status="reviewed",
                chosen_keep_file_ids_json=json.dumps(keep_file_ids),
            )
        )
        db.commit()


def _enable_quarantine_dir(monkeypatch, tmp_path) -> Path:
    quarantine_dir = tmp_path / "quarantine"
    quarantine_dir.mkdir()
    monkeypatch.setenv("MDI_QUARANTINE_DIR", str(quarantine_dir))
    from app import config

    config.reset_settings_cache()
    return quarantine_dir


def test_plan_rejected_when_feature_disabled(app_env):
    from app.cleanup import CleanupError, plan_quarantine_move
    from app.db import get_sessionmaker

    _root_id, group_id, file_a, _b, _c = _seed_duplicate_group(app_env)
    _mark_reviewed(group_id, [file_a])
    session_local = get_sessionmaker()
    with session_local() as db, pytest.raises(CleanupError, match="MDI_QUARANTINE_DIR"):
        plan_quarantine_move(db, group_id)


def test_plan_rejected_without_review(app_env, monkeypatch, tmp_path):
    _enable_quarantine_dir(monkeypatch, tmp_path)
    from app.cleanup import CleanupError, plan_quarantine_move
    from app.db import get_sessionmaker

    _root_id, group_id, _a, _b, _c = _seed_duplicate_group(app_env)
    session_local = get_sessionmaker()
    with session_local() as db, pytest.raises(CleanupError, match="reviewed"):
        plan_quarantine_move(db, group_id)


def test_plan_rejected_without_chosen_keep_file_ids(app_env, monkeypatch, tmp_path):
    _enable_quarantine_dir(monkeypatch, tmp_path)
    from app.cleanup import CleanupError, plan_quarantine_move
    from app.db import get_sessionmaker

    _root_id, group_id, _a, _b, _c = _seed_duplicate_group(app_env)
    _mark_reviewed(group_id, [])
    session_local = get_sessionmaker()
    with session_local() as db, pytest.raises(CleanupError, match="mindestens eine"):
        plan_quarantine_move(db, group_id)


def test_plan_rejects_group_that_is_not_exact_duplicate(app_env, monkeypatch, tmp_path):
    """Harte Grenze: wirkt nie auf Namens-/Fingerprint-Hinweise, selbst wenn
    (hypothetisch, da heute von der App nie erzeugt) eine Review dafür existiert."""
    _enable_quarantine_dir(monkeypatch, tmp_path)
    from app.cleanup import CleanupError, plan_quarantine_move
    from app.db import get_sessionmaker
    from app.models import Group

    session_local = get_sessionmaker()
    with session_local() as db:
        group = Group(type="name_fuzzy_hypothetical", stable_key="hypothetical-key")
        db.add(group)
        db.commit()
        db.refresh(group)
        group_id = group.id
    _mark_reviewed(group_id, ["irrelevant"])
    with session_local() as db, pytest.raises(CleanupError, match="Exakt-Duplikate"):
        plan_quarantine_move(db, group_id)


def test_plan_unknown_group_raises_not_found(app_env, monkeypatch, tmp_path):
    _enable_quarantine_dir(monkeypatch, tmp_path)
    from app.cleanup import GroupNotFoundError, plan_quarantine_move
    from app.db import get_sessionmaker

    session_local = get_sessionmaker()
    with session_local() as db, pytest.raises(GroupNotFoundError):
        plan_quarantine_move(db, "does-not-exist")


def test_execute_rejects_when_root_not_cleanup_enabled(app_env, monkeypatch, tmp_path):
    _enable_quarantine_dir(monkeypatch, tmp_path)
    from app.cleanup import execute_quarantine_move
    from app.db import get_sessionmaker

    _root_id, group_id, file_a, _b, _c = _seed_duplicate_group(app_env)
    _mark_reviewed(group_id, [file_a])
    session_local = get_sessionmaker()
    with session_local() as db:
        results = execute_quarantine_move(db, group_id, user_id="tester")
    assert results
    assert all(r["status"] == "error" for r in results)
    assert all("freigegeben" in r["detail"] for r in results)


def test_execute_moves_files_and_records_entries(app_env, monkeypatch, tmp_path):
    _enable_quarantine_dir(monkeypatch, tmp_path)

    from app.cleanup import execute_quarantine_move
    from app.db import get_sessionmaker
    from app.models import AuditLogEntry, File, QuarantineEntry, Root

    # Erst scannen (braucht den normalen "nicht bestätigbar, aber akzeptiert"
    # RO-Status aus MDI_ALLOW_UNVERIFIED_RO), DANN check_mount_readonly auf
    # "beschreibbar" faken — sonst hielte der Scanner selbst die Root für
    # unsicher und würde gar nichts entdecken.
    root_id, group_id, file_a, file_b, file_c = _seed_duplicate_group(app_env)
    _mark_reviewed(group_id, [file_a])

    import app.path_safety as path_safety

    monkeypatch.setattr(path_safety, "check_mount_readonly", lambda path: (False, "mount ok (test)"))

    session_local = get_sessionmaker()
    with session_local() as db:
        root = db.get(Root, root_id)
        root.cleanup_enabled = True
        db.commit()

    with session_local() as db:
        results = execute_quarantine_move(db, group_id, user_id="tester")

    assert {r["file_id"]: r["status"] for r in results} == {file_b: "moved", file_c: "moved"}

    scan_base = app_env["scan_base"]
    assert not (scan_base / "medien" / "b.dat").exists()
    assert not (scan_base / "medien" / "c.dat").exists()
    assert (scan_base / "medien" / "a.dat").exists()

    with session_local() as db:
        assert db.get(File, file_a).state == "active"
        assert db.get(File, file_b).state == "quarantined"
        assert db.get(File, file_c).state == "quarantined"
        entries = db.query(QuarantineEntry).all()
        assert len(entries) == 2
        for entry in entries:
            assert Path(entry.quarantine_path).exists()
            assert entry.performed_by_user_id == "tester"
        audit = db.query(AuditLogEntry).filter(AuditLogEntry.action == "file_quarantined").all()
        assert len(audit) == 2


def test_execute_rejects_emptying_the_group(app_env, monkeypatch, tmp_path):
    """Die als 'keep' gewählte Datei ist nicht mehr aktiv (z. B. anderweitig
    bereits verschwunden) -> alle noch aktiven Mitglieder wären betroffen,
    die Gruppe würde vollständig geleert -> muss abgelehnt werden."""
    _enable_quarantine_dir(monkeypatch, tmp_path)

    from app.cleanup import CleanupError, execute_quarantine_move
    from app.db import get_sessionmaker
    from app.models import File, Root

    root_id, group_id, _file_a, file_b, _file_c = _seed_duplicate_group(app_env)
    session_local = get_sessionmaker()
    with session_local() as db:
        root = db.get(Root, root_id)
        root.cleanup_enabled = True
        db.get(File, file_b).state = "missing"
        db.commit()
    _mark_reviewed(group_id, [file_b])

    import app.path_safety as path_safety

    monkeypatch.setattr(path_safety, "check_mount_readonly", lambda path: (False, "mount ok (test)"))

    with session_local() as db, pytest.raises(CleanupError, match="vollständig leeren"):
        execute_quarantine_move(db, group_id, user_id="tester")
