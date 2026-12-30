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


def _draw_motif(size, variant=False):
    img = Image.new("RGB", size, (10, 20, 30))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.ellipse([0, 0, w * 0.6, h * 0.6], fill=(230, 230, 230))
    draw.ellipse([w * 0.4, h * 0.4, w, h], fill=(20, 150, 20))
    if variant:
        # Kleine, zusätzliche Form: ändert den pHash spürbar (Hamming-Distanz
        # ~4 von 64 Bit), bleibt aber klar über dem Mindest-Score (85) und in
        # mindestens einem der 4 Mehrband-Buckets weiterhin ein Kandidat.
        draw.rectangle([w * 0.05, h * 0.85, w * 0.2, h * 0.95], fill=(200, 50, 50))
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


def test_fingerprint_match_does_not_reflag_reviewed_pair_when_unchanged(app_env):
    """Vorher: `_match_fingerprints` überschrieb bei JEDEM Lauf `evaluated_at`
    und setzte `stale` neu auf `reviewed`, selbst wenn sich an den zugrunde
    liegenden Fingerprints seit der letzten Bewertung gar nichts geändert
    hatte — ein bereits von Hand geprüftes Paar wäre bei jedem erneuten
    Fingerprint-Scan wieder als stale aufgetaucht. Jetzt (wie bei
    `_match_names`/`match_input_signature`): unverändert -> gar nicht
    anfassen; nur eine echte Änderung der Eingaben darf ein bereits geprüftes
    Paar als stale markieren."""
    from app.db import get_sessionmaker
    from app.models import MatchRecord, Review
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "bilder2"
    root_dir.mkdir()

    _draw_motif((240, 240)).save(root_dir / "urlaub_4k.jpg", "JPEG", quality=95)
    _draw_motif((240, 240)).resize((120, 120)).save(root_dir / "VACATION_export.jpg", "JPEG", quality=95)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Bilder2", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        match = db.query(MatchRecord).filter(MatchRecord.method == "image_phash").one()
        match_id = match.id
        first_evaluated_at = match.evaluated_at
        first_signature = match.match_input_signature
        assert match.stale is False
        assert first_signature is not None

    # Unveränderter Rerun: darf weder evaluated_at noch stale anfassen.
    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        unchanged = db.query(MatchRecord).filter(MatchRecord.id == match_id).one()
        assert unchanged.evaluated_at == first_evaluated_at
        assert unchanged.match_input_signature == first_signature
        assert unchanged.stale is False

        # Von Hand reviewen, dann erneut unverändert laufen lassen — das war
        # exakt der Bug: stale wäre hier vorher auf True gekippt.
        db.add(Review(target_type="pair", target_id=match_id, status="reviewed"))
        db.commit()

    with session_local() as db:
        job3 = _make_job(db, [root_id])
        job3_id = job3.id
    run_job_sync(job3_id)

    with session_local() as db:
        reviewed_unchanged = db.query(MatchRecord).filter(MatchRecord.id == match_id).one()
        assert reviewed_unchanged.evaluated_at == first_evaluated_at, (
            "Unveränderte Eingaben dürfen auch bei bereits geprüftem Paar nicht neu bewertet werden"
        )
        assert reviewed_unchanged.stale is False, (
            "Kein echter Eingabewechsel -> darf trotz Review-Status nicht als stale aufgetaucht sein"
        )

        # Jetzt eine echte Änderung: die Datei auf der Platte wird überschrieben
        # (anders als beim Namensabgleich-Test reicht eine reine DB-Mutation der
        # Fingerprint-Zeile hier nicht aus — `input_signature` hängt am echten
        # `File.stat_signature`, ein `discover` am Anfang jedes Jobs würde eine
        # nur simulierte DB-Änderung sonst wieder überschreiben).
        from app.models import File

        left_file = db.query(File).filter(File.id == reviewed_unchanged.left_file_id).one()
        left_path = root_dir / left_file.relative_path

    _draw_motif((240, 240), variant=True).save(left_path, "JPEG", quality=95)

    with session_local() as db:
        job4 = _make_job(db, [root_id])
        job4_id = job4.id
    run_job_sync(job4_id)

    with session_local() as db:
        changed = db.query(MatchRecord).filter(MatchRecord.id == match_id).one()
        assert changed.evaluated_at > first_evaluated_at
        assert changed.match_input_signature != first_signature
        assert changed.stale is True, (
            "Echte Eingabeänderung an bereits geprüftem Paar muss weiterhin als stale auffallen"
        )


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


def test_fingerprint_profile_with_gpu_accel_off_still_completes(app_env, monkeypatch):
    """MDI_GPU_ACCEL=off (Nutzerwunsch 30.12.2026, app/gpu_accel.py) muss die
    Fingerprint-Stufe unverändert laufen lassen (reiner Software-Pfad, wie
    ohnehin auf jedem Rechner ohne erkannte GPU) statt den Job zu stören."""
    from app.db import get_sessionmaker
    from app.models import Fingerprint
    from app.scanner import run_job_sync

    monkeypatch.setenv("MDI_GPU_ACCEL", "off")
    scan_base = app_env["scan_base"]
    root_dir = scan_base / "bilder"
    root_dir.mkdir()
    _draw_motif((120, 120)).save(root_dir / "bild.jpg", "JPEG", quality=95)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Bilder", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import Job

        job = db.get(Job, job_id)
        assert job.state == "completed"
        fp = db.query(Fingerprint).first()
        assert fp is not None
        assert fp.status == "ok"


def test_fingerprint_profile_passes_detected_hwaccel_to_video_extractor(app_env, monkeypatch):
    """Verdrahtungstest: meldet die GPU-Erkennung eine verfügbare Methode, muss
    `_extract_fingerprints` genau deren ffmpeg-Namen an
    `extract_video_fingerprint` durchreichen (app/scanner.py)."""
    import app.scanner as scanner_module
    from app.db import get_sessionmaker
    from app.gpu_accel import GpuCapability
    from app.scanner import run_job_sync

    monkeypatch.setattr(
        scanner_module,
        "detect_gpu_capability",
        lambda: GpuCapability(available=True, method="vaapi", detail="Test"),
    )
    seen_hwaccel: list[str | None] = []
    original = scanner_module.extract_video_fingerprint

    def _spy(path, duration_ms, frame_count, frame_timeout_s, min_frame_stddev, hwaccel=None):
        seen_hwaccel.append(hwaccel)
        return original(path, duration_ms, frame_count, frame_timeout_s, min_frame_stddev, hwaccel)

    monkeypatch.setattr(scanner_module, "extract_video_fingerprint", _spy)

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

    assert seen_hwaccel == ["vaapi"]
