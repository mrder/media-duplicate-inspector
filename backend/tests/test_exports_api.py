from __future__ import annotations

from conftest import setup_admin


def test_csv_export_escapes_formula_injection(client, app_env):
    from app.db import get_sessionmaker
    from app.models import Job, JobRoot, Root
    from app.scanner import run_job_sync

    setup_admin(client)

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    dangerous_name = "=1+2;cmd.dat"
    content = b"csv injection probe " * 50
    (root_dir / dangerous_name).write_bytes(content)
    (root_dir / "safe_copy.dat").write_bytes(content)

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

    resp = client.get("/api/v1/exports/matches")
    assert resp.status_code == 200
    body = resp.text
    # Der gefährliche Dateiname darf nicht als aktive Formel im CSV landen: die Zelle
    # muss mit einem Apostroph entschärft sein, nicht als rohes "=..." beginnen.
    assert ";=1+2;cmd.dat" not in body
    assert "'=1+2;cmd.dat" in body
    assert ";" in body  # konfigurierter Delimiter (Standard Semikolon)
    assert body.startswith("﻿# {")


def test_csv_export_filters_by_review_status(client, app_env):
    from app.db import get_sessionmaker
    from app.models import Job, JobRoot, Root
    from app.scanner import run_job_sync

    setup_admin(client)
    headers = {"X-CSRF-Token": client.cookies.get("mdi_csrf")}

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"filter test content " * 40
    (root_dir / "x.dat").write_bytes(content)
    (root_dir / "y.dat").write_bytes(content)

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

    resp = client.get("/api/v1/exports/matches", params={"review_status": "reviewed"}, headers=headers)
    assert resp.status_code == 200
    # Keine Gruppe wurde als "reviewed" markiert -> keine Datenzeilen, nur Header/Meta.
    lines = [
        line for line in resp.text.lstrip("﻿").splitlines() if line and not line.startswith("#")
    ]
    assert len(lines) == 1  # nur die CSV-Kopfzeile
