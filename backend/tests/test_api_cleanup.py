from __future__ import annotations

from conftest import setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def _seed_duplicate_group(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Group, Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"cleanup api test content " * 300
    (root_dir / "a.dat").write_bytes(content)
    (root_dir / "b.dat").write_bytes(content)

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
        return root_id, group.id, files["a.dat"], files["b.dat"]


def test_cleanup_status_disabled_by_default(client, app_env):
    setup_admin(client)
    resp = client.get("/api/v1/cleanup/status")
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "quarantine_dir": None}


def test_cleanup_enable_rejected_when_feature_disabled(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    root_id, _group_id, _a, _b = _seed_duplicate_group(app_env)
    resp = client.post(f"/api/v1/roots/{root_id}/cleanup-enable", headers=headers)
    assert resp.status_code == 403


def test_cleanup_enable_rejected_when_mount_not_confirmed_writable(client, app_env, monkeypatch, tmp_path):
    quarantine_dir = tmp_path / "quarantine"
    quarantine_dir.mkdir()
    monkeypatch.setenv("MDI_QUARANTINE_DIR", str(quarantine_dir))
    from app import config

    config.reset_settings_cache()
    setup_admin(client)
    headers = _csrf_headers(client)
    root_id, _group_id, _a, _b = _seed_duplicate_group(app_env)

    resp = client.post(f"/api/v1/roots/{root_id}/cleanup-enable", headers=headers)
    assert resp.status_code == 400


def test_quarantine_group_full_success_path(client, app_env, monkeypatch, tmp_path):
    quarantine_dir = tmp_path / "quarantine"
    quarantine_dir.mkdir()
    monkeypatch.setenv("MDI_QUARANTINE_DIR", str(quarantine_dir))
    from app import config

    config.reset_settings_cache()

    setup_admin(client)
    headers = _csrf_headers(client)
    # Erst scannen (normaler "nicht bestätigbar, aber akzeptiert" RO-Status),
    # DANN check_mount_readonly auf "beschreibbar" faken — sonst hielte der
    # Scanner selbst die Root für unsicher und würde nichts entdecken.
    root_id, group_id, file_a, file_b = _seed_duplicate_group(app_env)

    import app.path_safety as path_safety

    monkeypatch.setattr(path_safety, "check_mount_readonly", lambda path: (False, "mount ok (test)"))

    resp = client.get("/api/v1/cleanup/status")
    assert resp.json() == {"enabled": True, "quarantine_dir": str(quarantine_dir.resolve())}

    resp = client.post(f"/api/v1/roots/{root_id}/cleanup-enable", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["cleanup_enabled"] is True

    resp = client.put(
        f"/api/v1/reviews/group/{group_id}",
        json={"status": "reviewed", "chosen_keep_file_ids": [file_a]},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    resp = client.get(f"/api/v1/groups/{group_id}/quarantine-plan")
    assert resp.status_code == 200, resp.text
    assert [i["file_id"] for i in resp.json()["items"]] == [file_b]

    resp = client.post(f"/api/v1/groups/{group_id}/quarantine", headers=headers)
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["file_id"] == file_b
    assert items[0]["status"] == "moved"

    assert not (app_env["scan_base"] / "medien" / "b.dat").exists()
    assert (app_env["scan_base"] / "medien" / "a.dat").exists()

    resp = client.get(f"/api/v1/groups/{group_id}")
    assert resp.status_code == 200
    member_states = {m["file"]["id"]: m["file"]["state"] for m in resp.json()["members"]}
    assert member_states[file_b] == "quarantined"
    assert member_states[file_a] == "active"

    resp = client.post(f"/api/v1/roots/{root_id}/cleanup-disable", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["cleanup_enabled"] is False


def test_quarantine_unknown_group_404(client, app_env, monkeypatch, tmp_path):
    quarantine_dir = tmp_path / "quarantine"
    quarantine_dir.mkdir()
    monkeypatch.setenv("MDI_QUARANTINE_DIR", str(quarantine_dir))
    from app import config

    config.reset_settings_cache()
    setup_admin(client)
    headers = _csrf_headers(client)

    resp = client.post("/api/v1/groups/does-not-exist/quarantine", headers=headers)
    assert resp.status_code == 404


def test_quarantine_rejected_without_review(client, app_env, monkeypatch, tmp_path):
    quarantine_dir = tmp_path / "quarantine"
    quarantine_dir.mkdir()
    monkeypatch.setenv("MDI_QUARANTINE_DIR", str(quarantine_dir))
    from app import config

    config.reset_settings_cache()
    setup_admin(client)
    headers = _csrf_headers(client)
    _root_id, group_id, _a, _b = _seed_duplicate_group(app_env)

    resp = client.post(f"/api/v1/groups/{group_id}/quarantine", headers=headers)
    assert resp.status_code == 403
