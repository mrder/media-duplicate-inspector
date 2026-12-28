from __future__ import annotations

from conftest import setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def test_dashboard_saving_excludes_hardlinked_group_member(client, app_env):
    """docs/02 §5: ein Hardlink belegt keinen zusätzlichen Speicherplatz — eine
    Gruppe mit drei byteidentischen Dateien, von denen eine ein Hardlink des
    Gruppen-Repräsentanten ist, darf nur die wirklich unabhängige dritte Datei
    als Einsparpotenzial zählen."""
    setup_admin(client)

    from app.db import get_sessionmaker
    from app.models import File, Group, Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"hardlink-aware dashboard saving content " * 100
    (root_dir / "original.dat").write_bytes(content)
    (root_dir / "hardlink_kopie.dat").write_bytes(content)
    (root_dir / "echte_kopie.dat").write_bytes(content)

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
        files = {f.relative_path: f for f in db.query(File).all()}
        original = files["original.dat"]
        hardlink_kopie = files["hardlink_kopie.dat"]
        echte_kopie = files["echte_kopie.dat"]
        size = original.size_bytes

        group = db.query(Group).filter(Group.type == "exact_duplicate").first()
        assert group is not None
        # Sicherstellen, dass original.dat der Repräsentant ist (hypothetisch
        # "behalten"); hardlink_kopie teilt sich danach dessen Inode.
        group.representative_file_id = original.id
        hardlink_kopie.dev, hardlink_kopie.inode = 1, 100
        original.dev, original.inode = 1, 100
        echte_kopie.dev, echte_kopie.inode = 1, 200
        db.commit()

    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 200
    dash = resp.json()
    # hardlink_kopie teilt sich den Inode mit dem Repräsentanten -> spart
    # nichts; echte_kopie ist unabhängig -> spart ihre volle Größe.
    assert dash["estimated_saving_bytes"] == size


def test_dashboard_saving_excludes_reviewed_groups(client, app_env):
    """Sobald eine Gruppe per Review als nicht mehr offen markiert wurde, zählt
    ihr Einsparpotenzial nicht mehr in der Dashboard-Summe — der Nutzer hat
    sich bereits damit befasst."""
    setup_admin(client)
    headers = _csrf_headers(client)

    from app.db import get_sessionmaker
    from app.models import File, Job, JobRoot, Root
    from app.scanner import run_job_sync

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"reviewed group exclusion content " * 100
    (root_dir / "original.dat").write_bytes(content)
    (root_dir / "kopie.dat").write_bytes(content)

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
        size = db.query(File).filter(File.relative_path == "original.dat").first().size_bytes

    resp = client.get("/api/v1/groups", params={"group_type": "exact_duplicate"})
    assert resp.status_code == 200
    group_id = resp.json()["items"][0]["id"]

    resp = client.get("/api/v1/dashboard")
    assert resp.json()["estimated_saving_bytes"] == size

    resp = client.put(
        f"/api/v1/reviews/group/{group_id}",
        json={"status": "reviewed", "note": None, "chosen_keep_file_ids": []},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    resp = client.get("/api/v1/dashboard")
    assert resp.json()["estimated_saving_bytes"] == 0
