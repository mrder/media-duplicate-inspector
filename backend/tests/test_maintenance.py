from __future__ import annotations

from datetime import datetime, timedelta, timezone

from conftest import login, setup_admin


def _make_job(db, *, finished_days_ago: float | None, state: str = "completed"):
    from app.models import Job

    job = Job(profile="exact", state=state, stage="report", options_json="{}")
    if finished_days_ago is not None:
        job.finished_at = datetime.now(timezone.utc) - timedelta(days=finished_days_ago)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_prune_old_jobs_keeps_recent_and_active(app_env):
    """Nur abgeschlossene Jobs älter als die Aufbewahrungsfrist werden
    gelöscht; laufende/wartende Jobs (kein finished_at) bleiben immer stehen,
    egal wie alt `created_at` ist."""
    from app.db import get_sessionmaker
    from app.maintenance import prune_old_jobs
    from app.models import Job

    session_local = get_sessionmaker()
    with session_local() as db:
        old_done = _make_job(db, finished_days_ago=100)
        recent_done = _make_job(db, finished_days_ago=1)
        still_running = _make_job(db, finished_days_ago=None, state="running")
        old_done_id, recent_done_id, still_running_id = old_done.id, recent_done.id, still_running.id

        pruned = prune_old_jobs(db, retention_days=90)
        assert pruned == 1

        remaining_ids = {j.id for j in db.query(Job).all()}
        assert old_done_id not in remaining_ids
        assert recent_done_id in remaining_ids
        assert still_running_id in remaining_ids


def test_prune_old_jobs_disabled_when_retention_is_zero(app_env):
    from app.db import get_sessionmaker
    from app.maintenance import prune_old_jobs
    from app.models import Job

    session_local = get_sessionmaker()
    with session_local() as db:
        _make_job(db, finished_days_ago=9999)
        pruned = prune_old_jobs(db, retention_days=0)
        assert pruned == 0
        assert db.query(Job).count() == 1


def test_prune_old_jobs_cascades_to_job_roots_and_scan_errors(app_env):
    """Löschen eines alten Jobs darf keine verwaisten JobRoot-/ScanError-
    Zeilen hinterlassen (ON DELETE CASCADE, siehe app/models.py)."""
    from app.db import get_sessionmaker
    from app.maintenance import prune_old_jobs
    from app.models import JobRoot, Root, ScanError

    session_local = get_sessionmaker()
    with session_local() as db:
        old_done = _make_job(db, finished_days_ago=100)
        root = Root(label="r", container_path="/scan/r", enabled=True, validation_status="ok")
        db.add(root)
        db.flush()
        db.add(JobRoot(job_id=old_done.id, root_id=root.id))
        db.add(
            ScanError(
                job_id=old_done.id, root_id=root.id, relative_path="x.mkv",
                stage="hash", code="x", message="x",
            )
        )
        db.commit()

        pruned = prune_old_jobs(db, retention_days=90)
        assert pruned == 1
        assert db.query(JobRoot).filter(JobRoot.job_id == old_done.id).count() == 0
        assert db.query(ScanError).filter(ScanError.job_id == old_done.id).count() == 0


def test_vacuum_database_runs_once_then_waits_for_interval(app_env):
    """VACUUM läuft beim ersten Aufruf, danach nicht erneut vor Ablauf der
    Mindestfrist — kein Fehler, kein Crash gegen die echte SQLite-Testdatei."""
    from app.maintenance import vacuum_database

    assert vacuum_database() is True
    assert vacuum_database() is False


def test_effective_job_retention_days_prefers_db_setting(app_env):
    from app.config import get_settings
    from app.db import get_sessionmaker
    from app.maintenance import effective_job_retention_days
    from app.models import Setting

    session_local = get_sessionmaker()
    with session_local() as db:
        assert effective_job_retention_days(db) == get_settings().scan.job_retention_days

        db.add(Setting(key="job_retention_days", value_json="30"))
        db.commit()
        assert effective_job_retention_days(db) == 30


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def test_maintenance_api_requires_admin(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    client.post(
        "/api/v1/users",
        json={"username": "viewer1", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    login(client, "viewer1", "correct horse battery staple")
    assert client.get("/api/v1/maintenance/status").status_code == 403
    assert client.post("/api/v1/maintenance/run", headers=_csrf_headers(client)).status_code == 403


def test_maintenance_api_status_and_run(client, app_env):
    """Der echte App-Lifespan läuft hier mit (TestClient startet den
    Hintergrund-Task aus app.main), der Wartungslauf kann also schon vor dem
    ersten API-Aufruf einmal gelaufen sein — nicht von einem exakten
    last_vacuum_at-Startwert ausgehen, nur von Form/Typ der Antwort."""
    setup_admin(client)
    headers = _csrf_headers(client)

    resp = client.get("/api/v1/maintenance/status", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["job_retention_days"] == 90

    resp = client.post("/api/v1/maintenance/run", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["pruned_jobs"] == 0
    assert isinstance(body["vacuumed"], bool)

    resp = client.get("/api/v1/maintenance/status", headers=headers)
    assert resp.json()["last_vacuum_at"] is not None
