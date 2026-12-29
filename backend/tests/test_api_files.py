from __future__ import annotations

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


def test_thumbnail_404_for_unsupported_media_type(client, app_env):
    setup_admin(client)
    _image_id, other_id = _seed_files(app_env)

    resp = client.get(f"/api/v1/files/{other_id}/thumbnail")
    assert resp.status_code == 404


def test_thumbnail_404_for_unknown_file_id(client, app_env):
    setup_admin(client)

    resp = client.get("/api/v1/files/does-not-exist/thumbnail")
    assert resp.status_code == 404
