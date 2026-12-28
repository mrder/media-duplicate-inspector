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


def test_comparisons_hypothetical_saving_excludes_hardlinks(client, app_env):
    """docs/02 §5: ein Hardlink belegt keinen zusätzlichen Speicherplatz —
    weder wenn der verbleibende Link behalten wird, noch (doppelt) wenn zwei
    verworfene Kopien denselben Inode teilen.

    Die Hardlink-Beziehung wird hier direkt über dev/inode in der DB gesetzt
    statt über einen echten `os.link()` auf der Testplattform: manche
    Windows-Dateisysteme liefern inode/dev außerhalb des von SQLite als
    INTEGER darstellbaren Bereichs (siehe app.scanner._safe_bigint und
    test_scanner.py::test_hardlink_detected_as_evidence) — das würde diesen
    Test dort überspringen, obwohl die hier geprüfte Rechenlogik plattform-
    unabhängig ist und in der echten Docker/Linux-Umgebung genauso läuft.
    """
    setup_admin(client)
    headers = _csrf_headers(client)

    root_dir = app_env["scan_base"] / "hardlinks"
    root_dir.mkdir()
    (root_dir / "a.dat").write_bytes(b"a" * 1234)
    (root_dir / "b.dat").write_bytes(b"b" * 1234)
    (root_dir / "c.dat").write_bytes(b"c" * 1234)

    from app.db import get_sessionmaker
    from app.models import File, Job, JobRoot, Root
    from app.scanner import run_job_sync

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Hardlinks", container_path=str(root_dir), enabled=True, validation_status="ok")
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
        file_a, file_b, file_c = files["a.dat"], files["b.dat"], files["c.dat"]
        size = file_a.size_bytes
        # a.dat und b.dat als Hardlinks desselben Inodes simulieren, c.dat bleibt
        # unabhängig (eigener Inode).
        file_a.dev, file_a.inode = 1, 100
        file_b.dev, file_b.inode = 1, 100
        file_c.dev, file_c.inode = 1, 200
        db.commit()
        file_a, file_b, file_c = file_a.id, file_b.id, file_c.id

    # Fall 1: a.dat behalten, b.dat + c.dat verwerfen. b.dat ist Hardlink von
    # a.dat -> spart nichts; c.dat ist unabhängig -> spart ihre volle Größe.
    resp = client.post(
        "/api/v1/comparisons",
        json={
            "file_ids": [file_a, file_b, file_c],
            "reference_file_id": file_a,
            "chosen_keep_file_ids": [file_a],
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["hypothetical_saving_bytes"] == size

    # Fall 2: nur c.dat behalten, a.dat + b.dat verwerfen. Beide teilen sich
    # denselben Inode -> ihr Speicherplatz darf nur EINMAL gezählt werden.
    resp = client.post(
        "/api/v1/comparisons",
        json={
            "file_ids": [file_a, file_b, file_c],
            "reference_file_id": file_c,
            "chosen_keep_file_ids": [file_c],
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["hypothetical_saving_bytes"] == size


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


def test_comparisons_includes_match_category_from_exact_duplicate(client, app_env):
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
    other = next(f for f in body["files"] if not f["is_reference"])
    assert other["match_category"] == "exact_duplicate"
    assert other["match_evaluated_at"] is not None
    assert body["quality_profile"] == "default"


def test_comparisons_rejects_unknown_quality_profile(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    _group_id, file_a, file_b = _seed_duplicate_group(app_env)

    resp = client.post(
        "/api/v1/comparisons",
        json={"file_ids": [file_a, file_b], "quality_profile": "does-not-exist"},
        headers=headers,
    )
    assert resp.status_code == 400


def test_quality_profiles_endpoint_lists_all_profiles(client):
    setup_admin(client)
    resp = client.get("/api/v1/comparisons/quality-profiles")
    assert resp.status_code == 200, resp.text
    ids = {p["id"] for p in resp.json()}
    assert ids == {"default", "technisch_maximal", "speicher_sparen", "kompatible_wiedergabe", "original_verlustfrei"}


def test_comparisons_with_quality_profile_shows_resolution_advantage(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    _group_id, file_a, file_b = _seed_duplicate_group(app_env)

    from app.db import get_sessionmaker
    from app.models import Media

    session_local = get_sessionmaker()
    with session_local() as db:
        db.add(
            Media(
                file_id=file_a,
                kind="video",
                width=1920,
                height=1080,
                source="ffprobe",
                algorithm_version="v1",
                input_signature="sig-a",
                status="ok",
            )
        )
        db.add(
            Media(
                file_id=file_b,
                kind="video",
                width=640,
                height=360,
                source="ffprobe",
                algorithm_version="v1",
                input_signature="sig-b",
                status="ok",
            )
        )
        db.commit()

    resp = client.post(
        "/api/v1/comparisons",
        json={"file_ids": [file_a, file_b], "reference_file_id": file_a, "quality_profile": "technisch_maximal"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    ref_file = next(f for f in body["files"] if f["is_reference"])
    other_file = next(f for f in body["files"] if not f["is_reference"])
    ref_res = next(r for r in ref_file["quality_results"] if r["criterion_key"] == "resolution")
    other_res = next(r for r in other_file["quality_results"] if r["criterion_key"] == "resolution")
    assert ref_res["verdict"] == "vorteil"
    assert other_res["verdict"] == "nachteil"
