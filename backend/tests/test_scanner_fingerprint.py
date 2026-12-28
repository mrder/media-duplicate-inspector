from __future__ import annotations

from PIL import Image, ImageDraw


def _make_root_row(db, label, path, enabled=True):
    from app.models import Root

    root = Root(label=label, container_path=str(path), enabled=enabled, validation_status="ok")
    db.add(root)
    db.commit()
    db.refresh(root)
    return root


def _make_job(db, root_ids, profile="fingerprint"):
    from app.models import Job, JobRoot

    job = Job(profile=profile, state="queued", stage="discover", options_json="{}")
    db.add(job)
    db.flush()
    for rid in root_ids:
        db.add(JobRoot(job_id=job.id, root_id=rid))
    db.commit()
    db.refresh(job)
    return job


def _draw_motif(size):
    img = Image.new("RGB", size, (10, 20, 30))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.ellipse([0, 0, w * 0.6, h * 0.6], fill=(230, 230, 230))
    draw.ellipse([w * 0.4, h * 0.4, w, h], fill=(20, 150, 20))
    return img


def test_fingerprint_profile_finds_similar_images_and_skips_unrelated(app_env):
    """End-to-End für Phase D (Profil "fingerprint"): zwei Bilder mit demselben
    Motiv in unterschiedlicher Auflösung (kein ähnlicher Dateiname, keine
    Byte-Identität) müssen über den Bild-pHash als Kandidat erkannt werden;
    ein völlig anderes Bild darf nicht als Treffer auftauchen."""
    from app.db import get_sessionmaker
    from app.models import Fingerprint, MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "bilder"
    root_dir.mkdir()

    _draw_motif((240, 240)).save(root_dir / "urlaub_4k.jpg", "JPEG", quality=95)
    _draw_motif((240, 240)).resize((120, 120)).save(root_dir / "VACATION_export.jpg", "JPEG", quality=95)
    Image.new("RGB", (240, 240), color=(5, 5, 5)).save(root_dir / "schwarzes_bild.jpg", "JPEG")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Bilder", root_dir)
        root_id = root.id
        job = _make_job(db, [root_id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import Job

        job = db.get(Job, job_id)
        assert job.state in ("completed", "completed_with_errors")

        fingerprints = db.query(Fingerprint).all()
        assert len(fingerprints) == 3
        assert all(fp.kind == "image" for fp in fingerprints)
        assert all(fp.status == "ok" for fp in fingerprints)

        matches = db.query(MatchRecord).filter(MatchRecord.method == "image_phash").all()
        assert len(matches) == 1, "Nur das ähnliche Paar darf einen Treffer erzeugen"
        match = matches[0]
        assert match.category in ("image_similar", "image_similar_strong")
        evidence = match.evidence_json
        assert "phash_similarity" in evidence


def test_fingerprint_profile_requires_metadata_stage_for_video_duration(app_env):
    """Video-Fingerprints ohne ffmpeg/Laufzeit: Extraktion schlägt kontrolliert
    fehl (kein Crash, Fehler wird geloggt), der Job läuft trotzdem durch."""
    from app.db import get_sessionmaker
    from app.models import Fingerprint
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "videos"
    root_dir.mkdir()
    (root_dir / "clip.mkv").write_bytes(b"not a real video" * 100)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Videos", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import Job

        job = db.get(Job, job_id)
        # ffprobe/ffmpeg sind in dieser Testumgebung nicht installiert ->
        # Metadaten- und Fingerprint-Extraktion melden kontrollierte Fehler,
        # der Job schließt trotzdem (mit Fehlern) ab statt abzustürzen.
        assert job.state == "completed_with_errors"
        fp = db.query(Fingerprint).first()
        assert fp is not None
        assert fp.status == "error"
