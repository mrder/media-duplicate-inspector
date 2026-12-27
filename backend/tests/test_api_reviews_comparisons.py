from __future__ import annotations

from conftest import setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def _seed_duplicate_group(app_env):
    from app.db import get_sessionmaker
    from app.models import Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"review test content " * 300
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

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import File, Group

        group = db.query(Group).filter(Group.type == "exact_duplicate").first()
        files = {f.relative_path: f.id for f in db.query(File).all()}
        return group.id, files["a.dat"], files["b.dat"]


def test_review_round_trip(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    group_id, file_a, file_b = _seed_duplicate_group(app_env)

    resp = client.put(
        f"/api/v1/reviews/group/{group_id}",
        json={"status": "reviewed", "note": "Behalte a.dat", "chosen_keep_file_ids": [file_a]},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "reviewed"
    assert body["chosen_keep_file_ids"] == [file_a]

    resp = client.get(f"/api/v1/groups/{group_id}")
    assert resp.status_code == 200
    assert resp.json()["review_status"] == "reviewed"


def test_review_rejects_foreign_file_ids(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    group_id, _file_a, _file_b = _seed_duplicate_group(app_env)

    resp = client.put(
        f"/api/v1/reviews/group/{group_id}",
        json={"status": "reviewed", "chosen_keep_file_ids": ["not-a-real-file-id"]},
        headers=headers,
    )
    assert resp.status_code == 400


def test_review_unknown_group_404(client):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.put(
        "/api/v1/reviews/group/does-not-exist",
        json={"status": "open"},
        headers=headers,
    )
    assert resp.status_code == 404


def test_comparisons_endpoint_returns_evidence_and_hypothetical_saving(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    _group_id, file_a, file_b = _seed_duplicate_group(app_env)

    resp = client.post(
        "/api/v1/comparisons",
        json={"file_ids": [file_a, file_b], "reference_file_id": file_a},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["files"]) == 2
    assert body["hypothetical_saving_bytes"] is None  # keine Behaltensauswahl übergeben

    other = next(f for f in body["files"] if not f["is_reference"])
    assert other["evidence_vs_reference"][0]["type"] == "sha256"

    resp = client.post(
        "/api/v1/comparisons",
        json={"file_ids": [file_a, file_b], "reference_file_id": file_a, "chosen_keep_file_ids": [file_a]},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    kept_file = next(f for f in body["files"] if f["file"]["id"] == file_a)
    other_file = next(f for f in body["files"] if f["file"]["id"] == file_b)
    assert body["hypothetical_saving_bytes"] == other_file["file"]["size_bytes"]
    assert kept_file  # referenziert, nur zur Klarheit verwendet


def test_comparisons_rejects_unknown_file_id(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    _group_id, file_a, _file_b = _seed_duplicate_group(app_env)

    resp = client.post(
        "/api/v1/comparisons",
        json={"file_ids": [file_a, "unknown-id"]},
        headers=headers,
    )
    assert resp.status_code == 404
