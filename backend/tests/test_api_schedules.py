from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from conftest import login, setup_admin

BERLIN = ZoneInfo("Europe/Berlin")


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def _create_root(client, app_env, name: str = "geplant", enabled: bool = True) -> str:
    root_dir = app_env["scan_base"] / name
    root_dir.mkdir()
    resp = client.post(
        "/api/v1/roots",
        json={"label": name, "container_path": str(root_dir), "enabled": enabled},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_create_list_update_delete_schedule(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    root_id = _create_root(client, app_env)

    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "02:30", "weekdays": [0, 2, 4]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["time_of_day"] == "02:30"
    assert body["weekdays"] == [0, 2, 4]
    assert body["enabled"] is True
    assert body["last_triggered_at"] is None
    schedule_id = body["id"]

    resp = client.get("/api/v1/schedules")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["root_label"] == "geplant"

    resp = client.patch(
        f"/api/v1/schedules/{schedule_id}",
        json={"enabled": False, "time_of_day": "03:15"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["enabled"] is False
    assert resp.json()["time_of_day"] == "03:15"
    assert resp.json()["weekdays"] == [0, 2, 4]  # unverändert gelassen

    resp = client.delete(f"/api/v1/schedules/{schedule_id}", headers=headers)
    assert resp.status_code == 204
    assert client.get("/api/v1/schedules").json() == []


def test_create_schedule_rejects_unknown_root(client, app_env):
    setup_admin(client)
    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": "unbekannt", "profile": "exact", "time_of_day": "02:00"},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 400


def test_create_schedule_rejects_invalid_time(client, app_env):
    setup_admin(client)
    root_id = _create_root(client, app_env)
    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "25:99"},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 422


def test_create_schedule_rejects_invalid_weekday(client, app_env):
    setup_admin(client)
    root_id = _create_root(client, app_env)
    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "02:00", "weekdays": [0, 7]},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 422


def test_create_schedule_rejects_non_admin(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    root_id = _create_root(client, app_env)
    resp = client.post(
        "/api/v1/users",
        json={"username": "viewer1", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    login(client, "viewer1", "correct horse battery staple")
    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "02:00"},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 403


def test_scheduler_triggers_due_schedule_and_skips_disabled_root(client, app_env):
    from app.db import get_sessionmaker
    from app.models import Job, Schedule
    from app.scheduler import check_and_trigger_schedules

    setup_admin(client)
    headers = _csrf_headers(client)
    active_root_id = _create_root(client, app_env, "aktiv", enabled=True)
    disabled_root_id = _create_root(client, app_env, "deaktiviert", enabled=False)

    client.post(
        "/api/v1/schedules",
        json={"root_id": active_root_id, "profile": "exact", "time_of_day": "02:00"},
        headers=headers,
    )
    client.post(
        "/api/v1/schedules",
        json={"root_id": disabled_root_id, "profile": "exact", "time_of_day": "02:00"},
        headers=headers,
    )

    due_now = datetime(2026, 12, 28, 2, 0, tzinfo=BERLIN)
    started = check_and_trigger_schedules(now=due_now.astimezone(timezone.utc))
    assert started == 1

    session_local = get_sessionmaker()
    with session_local() as db:
        jobs = db.query(Job).all()
        assert len(jobs) == 1
        assert jobs[0].triggered_by_schedule_id is not None

        schedules = {s.root_id: s for s in db.query(Schedule).all()}
        assert schedules[active_root_id].last_error is None
        assert schedules[active_root_id].last_triggered_at is not None
        assert "deaktiviert" in schedules[disabled_root_id].last_error

    # Zweiter Lauf am selben Tag zur selben Minute löst nicht erneut aus.
    started_again = check_and_trigger_schedules(now=due_now.astimezone(timezone.utc))
    assert started_again == 0
    with session_local() as db:
        assert db.query(Job).count() == 1


def test_scheduler_respects_weekday_restriction(client, app_env):
    from app.db import get_sessionmaker
    from app.models import Job
    from app.scheduler import check_and_trigger_schedules

    setup_admin(client)
    headers = _csrf_headers(client)
    root_id = _create_root(client, app_env)

    # 2026-12-28 ist ein Montag (weekday=0). Plan läuft nur Sonntags (6).
    client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "02:00", "weekdays": [6]},
        headers=headers,
    )

    monday = datetime(2026, 12, 28, 2, 0, tzinfo=BERLIN)
    started = check_and_trigger_schedules(now=monday.astimezone(timezone.utc))
    assert started == 0

    session_local = get_sessionmaker()
    with session_local() as db:
        assert db.query(Job).count() == 0


def test_job_created_by_schedule_shows_label_and_survives_schedule_deletion(client, app_env):
    from app.db import get_sessionmaker
    from app.models import Schedule
    from app.scheduler import check_and_trigger_schedules

    setup_admin(client)
    headers = _csrf_headers(client)
    root_id = _create_root(client, app_env)

    resp = client.post(
        "/api/v1/schedules",
        json={"root_id": root_id, "profile": "exact", "time_of_day": "02:00"},
        headers=headers,
    )
    schedule_id = resp.json()["id"]

    due_now = datetime(2026, 12, 28, 2, 0, tzinfo=BERLIN)
    check_and_trigger_schedules(now=due_now.astimezone(timezone.utc))

    resp = client.get("/api/v1/jobs")
    assert resp.status_code == 200
    jobs = resp.json()
    assert len(jobs) == 1
    assert jobs[0]["triggered_by_schedule_label"] is not None

    # Zeitplan löschen -> Job bleibt erhalten, Label verschwindet (ON DELETE SET NULL).
    session_local = get_sessionmaker()
    with session_local() as db:
        db.query(Schedule).filter(Schedule.id == schedule_id).delete()
        db.commit()

    resp = client.get("/api/v1/jobs")
    jobs = resp.json()
    assert len(jobs) == 1
    assert jobs[0]["triggered_by_schedule_label"] is None
