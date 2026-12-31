from __future__ import annotations

import os
from datetime import UTC, datetime

from conftest import setup_admin
from PIL import Image


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def _seed_files(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    Image.new("RGB", (40, 20), color=(200, 50, 50)).save(root_dir / "bild.jpg", "JPEG")
    (root_dir / "sonstiges.dat").write_bytes(b"kein medium " * 50)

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
        files = {f.relative_path: f.id for f in db.query(File).all()}
        return files["bild.jpg"], files["sonstiges.dat"]


def test_thumbnail_returns_jpeg_for_image_file(client, app_env):
    setup_admin(client)
    image_id, _other_id = _seed_files(app_env)

    resp = client.get(f"/api/v1/files/{image_id}/thumbnail")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.content[:2] == b"\xff\xd8"


def test_thumbnail_size_large_returns_bigger_image_than_thumb(client, app_env):
    from PIL import Image as PILImage

    setup_admin(client)
    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    PILImage.new("RGB", (2000, 1000), color=(10, 20, 30)).save(root_dir / "gross.jpg", "JPEG")

    from app.db import get_sessionmaker
    from app.models import File as FileModel, Job, JobRoot, Root
    from app.scanner import run_job_sync

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Medien2", container_path=str(root_dir), enabled=True, validation_status="ok")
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
        file_id = db.query(FileModel).filter(FileModel.relative_path == "gross.jpg").one().id

    thumb_resp = client.get(f"/api/v1/files/{file_id}/thumbnail", params={"size": "thumb"})
    large_resp = client.get(f"/api/v1/files/{file_id}/thumbnail", params={"size": "large"})
    assert thumb_resp.status_code == 200
    assert large_resp.status_code == 200

    import io

    thumb_img = PILImage.open(io.BytesIO(thumb_resp.content))
    large_img = PILImage.open(io.BytesIO(large_resp.content))
    assert max(large_img.size) > max(thumb_img.size)


def test_thumbnail_invalid_size_param_rejected(client, app_env):
    setup_admin(client)
    image_id, _other_id = _seed_files(app_env)

    resp = client.get(f"/api/v1/files/{image_id}/thumbnail", params={"size": "huge"})
    assert resp.status_code == 422


def test_thumbnail_404_for_unsupported_media_type(client, app_env):
    setup_admin(client)
    _image_id, other_id = _seed_files(app_env)

    resp = client.get(f"/api/v1/files/{other_id}/thumbnail")
    assert resp.status_code == 404


def test_thumbnail_404_for_unknown_file_id(client, app_env):
    setup_admin(client)

    resp = client.get("/api/v1/files/does-not-exist/thumbnail")
    assert resp.status_code == 404


def test_list_files_reports_real_filesystem_mtime(client, app_env):
    setup_admin(client)
    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    path = root_dir / "alt.dat"
    path.write_bytes(b"x" * 10)
    # Bewusst ein altes, eindeutig von "jetzt" unterscheidbares Datum setzen,
    # damit modified_at nachweislich von der echten Dateisystem-mtime kommt und
    # nicht z. B. mit last_seen_at (Scan-Zeitpunkt) verwechselt wird.
    old = datetime(2020, 1, 2, 3, 4, 5, tzinfo=UTC)
    os.utime(path, (old.timestamp(), old.timestamp()))

    from app.db import get_sessionmaker
    from app.models import Job, JobRoot, Root
    from app.scanner import run_job_sync

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Alt", container_path=str(root_dir), enabled=True, validation_status="ok")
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

    resp = client.get("/api/v1/files", params={"search": "alt.dat"})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    modified_at = datetime.fromisoformat(items[0]["modified_at"])
    assert modified_at == old
    assert items[0]["modified_at"] != items[0]["last_seen_at"]


def test_list_files_sort_by_modified(client, app_env):
    setup_admin(client)
    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    newer = root_dir / "neu.dat"
    older = root_dir / "alt.dat"
    newer.write_bytes(b"x")
    older.write_bytes(b"x")
    os.utime(older, (datetime(2019, 1, 1, tzinfo=UTC).timestamp(),) * 2)
    os.utime(newer, (datetime(2024, 1, 1, tzinfo=UTC).timestamp(),) * 2)

    from app.db import get_sessionmaker
    from app.models import Job, JobRoot, Root
    from app.scanner import run_job_sync

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Sortiert", container_path=str(root_dir), enabled=True, validation_status="ok")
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

    resp = client.get("/api/v1/files", params={"sort": "modified", "sort_direction": "asc"})
    assert resp.status_code == 200
    paths = [f["relative_path"] for f in resp.json()["items"]]
    assert paths == ["alt.dat", "neu.dat"]
