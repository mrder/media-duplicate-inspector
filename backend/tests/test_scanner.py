from __future__ import annotations

import os

import pytest


def _make_root_row(db, label, path, enabled=True):
    from app.models import Root

    root = Root(label=label, container_path=str(path), enabled=enabled, validation_status="ok")
    db.add(root)
    db.commit()
    db.refresh(root)
    return root


def _make_job(db, root_ids, profile="exact", options_json=None):
    from app.models import Job, JobRoot

    job = Job(profile=profile, state="queued", stage="discover", options_json=options_json or "{}")
    db.add(job)
    db.flush()
    for rid in root_ids:
        db.add(JobRoot(job_id=job.id, root_id=rid))
    db.commit()
    db.refresh(job)
    return job


def test_exact_duplicates_detected_across_different_names(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Group, GroupMember, MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme"
    root_dir.mkdir()
    content = b"identical movie bytes " * 1000
    (root_dir / "Interstellar.1080p.mkv").write_bytes(content)
    (root_dir / "Interstellar_copy.mkv").write_bytes(content)
    (root_dir / "unrelated.mkv").write_bytes(b"something else entirely")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme", root_dir)
        root_id = root.id
        job = _make_job(db, [root_id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        files = db.query(File).filter(File.root_id == root_id).all()
        assert len(files) == 3
        hashed = {f.relative_path: f for f in files}
        assert hashed["Interstellar.1080p.mkv"].full_hash == hashed["Interstellar_copy.mkv"].full_hash
        assert hashed["unrelated.mkv"].full_hash != hashed["Interstellar.1080p.mkv"].full_hash

        groups = db.query(Group).filter(Group.type == "exact_duplicate").all()
        assert len(groups) == 1
        members = db.query(GroupMember).filter(GroupMember.group_id == groups[0].id).all()
        assert len(members) == 2
        matches = db.query(MatchRecord).filter(MatchRecord.category == "exact_duplicate").all()
        assert len(matches) == 1


def test_same_size_different_content_not_grouped(app_env):
    from app.db import get_sessionmaker
    from app.models import Group
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    (root_dir / "a.bin").write_bytes(b"A" * 5000)
    (root_dir / "b.bin").write_bytes(b"B" * 5000)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        groups = db.query(Group).filter(Group.type == "exact_duplicate").all()
        assert len(groups) == 0


def test_matching_partial_hash_but_different_middle_not_grouped(app_env):
    from app.config import get_settings
    from app.db import get_sessionmaker
    from app.models import Group
    from app.scanner import run_job_sync

    settings = get_settings()
    settings.scan.partial_hash_bytes = 8

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    head_tail = b"HEAD1234"
    (root_dir / "a.bin").write_bytes(head_tail + b"middleA" + head_tail)
    (root_dir / "b.bin").write_bytes(head_tail + b"middleB" + head_tail)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import File

        files = {f.relative_path: f for f in db.query(File).all()}
        assert files["a.bin"].partial_hash == files["b.bin"].partial_hash
        assert files["a.bin"].full_hash != files["b.bin"].full_hash
        groups = db.query(Group).filter(Group.type == "exact_duplicate").all()
        assert len(groups) == 0


def test_empty_files_are_tagged_but_not_grouped(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Group
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    (root_dir / "empty1.txt").write_bytes(b"")
    (root_dir / "empty2.txt").write_bytes(b"")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        files = db.query(File).all()
        assert all(f.is_empty for f in files)
        assert all(f.full_hash is None for f in files)  # Größe 0 wird nicht gehasht/gruppiert
        groups = db.query(Group).filter(Group.type == "exact_duplicate").all()
        assert len(groups) == 0


def test_hardlink_detected_as_evidence(app_env):
    from app.db import get_sessionmaker
    from app.models import MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    original = root_dir / "orig.bin"
    original.write_bytes(b"hardlinked content" * 100)
    linked = root_dir / "linked.bin"
    try:
        os.link(original, linked)
    except OSError:
        pytest.skip("Hardlinks in dieser Umgebung nicht erstellbar")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        from app.models import File

        files = {f.relative_path: f for f in db.query(File).all()}
        a, b = files["orig.bin"], files["linked.bin"]
        if a.inode is None or b.inode is None or a.dev is None or b.dev is None:
            pytest.skip(
                "Dateiindex/Geräte-ID (inode/dev) auf dieser Plattform nicht im "
                "SQLite-INTEGER-Bereich darstellbar (z. B. manche Windows-Dateisysteme) - "
                "Hardlink-Erkennung ist dort bewusst konservativ deaktiviert, siehe "
                "app.scanner._safe_bigint."
            )
        matches = db.query(MatchRecord).filter(MatchRecord.category == "exact_duplicate").all()
        assert len(matches) == 1
        import json

        evidence_types = {e["type"] for e in json.loads(matches[0].evidence_json)}
        assert "hardlink" in evidence_types


def test_missing_file_marked_not_deleted(app_env):
    from app.db import get_sessionmaker
    from app.models import File
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    victim = root_dir / "gone.bin"
    victim.write_bytes(b"temporary")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id

    run_job_sync(job1_id)
    victim.unlink()

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id

    run_job_sync(job2_id)

    with session_local() as db:
        f = db.query(File).filter(File.relative_path == "gone.bin").first()
        assert f is not None  # niemals aus der DB gelöscht
        assert f.state == "missing"


def test_unreachable_root_does_not_mass_mark_missing(app_env):
    from app.db import get_sessionmaker
    from app.models import File, JobRoot
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    (root_dir / "a.bin").write_bytes(b"content a")
    (root_dir / "b.bin").write_bytes(b"content b")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id

    run_job_sync(job1_id)

    # Root "verschwindet" (z. B. Mountverlust) - Verzeichnis entfernen.
    for child in root_dir.iterdir():
        child.unlink()
    root_dir.rmdir()

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id

    run_job_sync(job2_id)

    with session_local() as db:
        files = db.query(File).filter(File.root_id == root_id).all()
        assert all(f.state == "active" for f in files)  # keine Massen-Missing-Markierung
        jr = db.query(JobRoot).filter(JobRoot.job_id == job2_id).first()
        assert jr.completeness == "partial"


def test_cancel_request_stops_job_cooperatively(app_env):
    from app.db import get_sessionmaker
    from app.models import Job
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    for i in range(10):
        (root_dir / f"f{i}.bin").write_bytes(os.urandom(100))

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id
        job.cancel_requested = True
        db.commit()

    run_job_sync(job_id)

    with session_local() as db:
        job = db.get(Job, job_id)
        assert job.state == "canceled"


def test_inventory_profile_skips_hashing(app_env):
    from app.db import get_sessionmaker
    from app.models import File
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    (root_dir / "a.bin").write_bytes(b"same")
    (root_dir / "b.bin").write_bytes(b"same")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        job = _make_job(db, [root.id], profile="inventory")
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        files = db.query(File).all()
        assert len(files) == 2
        assert all(f.full_hash is None for f in files)


def test_name_only_profile_skips_hashing_but_finds_name_candidates(app_env):
    """Schonender Schnelldurchlauf (docs/03): findet Namens-Kandidaten ohne die
    teure Voll-/Teilhash-Stufe anzufassen."""
    from app.db import get_sessionmaker
    from app.models import File, MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme5"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.1080p.mkv").write_bytes(b"fake 1080p content" * 50)
    (root_dir / "Interstellar.2014.2160p.mkv").write_bytes(b"fake 2160p content, different" * 50)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme5", root_dir)
        job = _make_job(db, [root.id], profile="name_only")
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        files = db.query(File).all()
        assert len(files) == 2
        assert all(f.full_hash is None and f.partial_hash is None for f in files)
        assert db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").count() == 1
        assert db.query(MatchRecord).filter(MatchRecord.method == "full_hash").count() == 0


def test_name_only_profile_excludes_whatsapp_autoname_videos(app_env):
    """Kamera-/Messenger-Autonamen (WhatsApp "VID-...-WA...") sind rein
    zufällig zeichenkettenähnlich (Gerätepräfix + Datum/Zähler) - dürfen
    keine Namens-Kandidaten erzeugen, auch wenn sie im selben Ordner liegen
    (sonst Tausende bedeutungslose Treffer bei echten Bibliotheken)."""
    from app.db import get_sessionmaker
    from app.models import File, MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "whatsapp"
    root_dir.mkdir()
    (root_dir / "VID-20220910-WA0000.mp4").write_bytes(b"clip a content" * 50)
    (root_dir / "VID-20210125-WA0018.mp4").write_bytes(b"clip b content, different" * 50)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "WhatsApp", root_dir)
        job = _make_job(db, [root.id], profile="name_only")
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        files = db.query(File).all()
        assert len(files) == 2
        assert db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").count() == 0


def test_job_filters_limit_what_gets_newly_indexed(app_env):
    """Pro-Job-Filter (docs/04): media_types/extensions/min_size_bytes schränken
    nur ein, was *dieser* Job neu inventarisiert — kein Effekt auf Dateien, die
    der Filter nicht treffen darf, nie ein falsches "missing"."""
    import json

    from app.db import get_sessionmaker
    from app.models import File
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "gemischt"
    root_dir.mkdir()
    (root_dir / "video.mkv").write_bytes(b"x" * 2000)
    (root_dir / "bild.jpg").write_bytes(b"y" * 2000)
    (root_dir / "klein.mkv").write_bytes(b"z" * 10)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Gemischt", root_dir)
        root_id = root.id
        job1 = _make_job(
            db,
            [root_id],
            profile="inventory",
            options_json=json.dumps({"media_types": ["video"], "min_size_bytes": 1000}),
        )
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        files = {f.relative_path: f for f in db.query(File).all()}
        # Nur video.mkv passt (video + >=1000 Bytes); bild.jpg (falsche Medienart)
        # und klein.mkv (zu klein) werden von diesem Job gar nicht erst indexiert.
        assert set(files.keys()) == {"video.mkv"}

    # Zweiter Job ohne Filter: indexiert auch die vorher ausgeklammerten Dateien
    # neu, OHNE dass video.mkv währenddessen fälschlich "missing" war.
    with session_local() as db:
        job2 = _make_job(db, [root_id], profile="inventory")
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        files = {f.relative_path: f for f in db.query(File).all()}
        assert set(files.keys()) == {"video.mkv", "bild.jpg", "klein.mkv"}
        assert all(f.state == "active" for f in files.values())


def test_job_filters_do_not_mark_previously_indexed_files_missing(app_env):
    """Eine Datei, die ein früherer (ungefilterter) Job bereits indexiert hat,
    darf durch den engeren Filter eines späteren Jobs nicht als 'missing'
    markiert werden — sie wurde ja nur nicht erneut angefasst, nicht gelöscht."""
    import json

    from app.db import get_sessionmaker
    from app.models import File
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "gemischt2"
    root_dir.mkdir()
    (root_dir / "video.mkv").write_bytes(b"x" * 2000)
    (root_dir / "bild.jpg").write_bytes(b"y" * 2000)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Gemischt2", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id], profile="inventory")
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        assert {f.relative_path for f in db.query(File).all()} == {"video.mkv", "bild.jpg"}
        job2 = _make_job(
            db, [root_id], profile="inventory", options_json=json.dumps({"media_types": ["video"]})
        )
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        files = {f.relative_path: f for f in db.query(File).all()}
        assert files["bild.jpg"].state == "active", "darf nicht fälschlich missing werden"
        assert files["video.mkv"].state == "active"


def test_rerun_is_idempotent(app_env):
    from app.db import get_sessionmaker
    from app.models import File, Group, MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "data"
    root_dir.mkdir()
    content = b"dup content" * 50
    (root_dir / "a.bin").write_bytes(content)
    (root_dir / "b.bin").write_bytes(content)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Daten", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        assert db.query(File).count() == 2
        assert db.query(Group).filter(Group.type == "exact_duplicate").count() == 1
        assert db.query(MatchRecord).filter(MatchRecord.category == "exact_duplicate").count() == 1


def test_metadata_stage_extracts_image_dimensions(app_env):
    from PIL import Image

    from app.db import get_sessionmaker
    from app.models import File, Media
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "bilder"
    root_dir.mkdir()
    Image.new("RGB", (120, 80), color=(1, 2, 3)).save(root_dir / "foto.jpg", "JPEG")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Bilder", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        f = db.query(File).filter(File.relative_path == "foto.jpg").first()
        assert f is not None
        media = db.query(Media).filter(Media.file_id == f.id).first()
        assert media is not None
        assert media.status == "ok"
        assert media.kind == "image"
        assert media.width == 120
        assert media.height == 80
        assert media.image_format == "JPEG"


def test_metadata_stage_is_idempotent_and_skips_unchanged_files(app_env):
    from PIL import Image

    from app.db import get_sessionmaker
    from app.models import File, Media
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "bilder2"
    root_dir.mkdir()
    Image.new("RGB", (10, 10)).save(root_dir / "a.jpg", "JPEG")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Bilder2", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        first_extracted_at = db.query(Media).join(File).filter(File.root_id == root_id).first().extracted_at

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        assert db.query(Media).join(File).filter(File.root_id == root_id).count() == 1
        second_extracted_at = db.query(Media).join(File).filter(File.root_id == root_id).first().extracted_at
        assert second_extracted_at == first_extracted_at  # nicht erneut analysiert, da stat_signature gleich


def test_metadata_stage_video_audio_fails_gracefully_without_ffprobe_or_logs_error(app_env):
    """Fake .mkv-Inhalt (kein echtes Video): Metadaten-Stufe darf den Job nie abbrechen."""
    from app.db import get_sessionmaker
    from app.models import File, Media
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "videos"
    root_dir.mkdir()
    (root_dir / "clip.mkv").write_bytes(b"not a real video file")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Videos", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        f = db.query(File).filter(File.relative_path == "clip.mkv").first()
        assert f is not None
        media = db.query(Media).filter(Media.file_id == f.id).first()
        assert media is not None
        assert media.status == "error"
        assert media.error_message


def test_name_match_stage_finds_candidate_between_similarly_named_video_files(app_env):
    from app.db import get_sessionmaker
    from app.models import File, MatchRecord, Media
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme2"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.1080p.BluRay.x264-GROUP.mkv").write_bytes(b"fake 1080p content" * 50)
    (root_dir / "Interstellar.2014.2160p.HEVC-GROUP2.mkv").write_bytes(b"fake 2160p content, different" * 50)
    (root_dir / "Completely.Unrelated.Show.S01E01.mkv").write_bytes(b"unrelated" * 50)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme2", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    run_job_sync(job_id)

    with session_local() as db:
        a = db.query(File).filter(File.relative_path == "Interstellar.2014.1080p.BluRay.x264-GROUP.mkv").first()
        b = db.query(File).filter(File.relative_path == "Interstellar.2014.2160p.HEVC-GROUP2.mkv").first()
        assert a is not None and b is not None

        media_a = db.query(Media).filter(Media.file_id == a.id).first()
        assert media_a.title_guess == "interstellar"
        assert media_a.year_guess == 2014

        left_id, right_id = sorted([a.id, b.id])
        match = (
            db.query(MatchRecord)
            .filter(
                MatchRecord.method == "name_fuzzy",
                MatchRecord.left_file_id == left_id,
                MatchRecord.right_file_id == right_id,
            )
            .first()
        )
        assert match is not None
        assert match.category in ("name_strong", "name_candidate")

        unrelated = db.query(File).filter(File.relative_path == "Completely.Unrelated.Show.S01E01.mkv").first()
        no_match = (
            db.query(MatchRecord)
            .filter(
                MatchRecord.method == "name_fuzzy",
                (MatchRecord.left_file_id == unrelated.id) | (MatchRecord.right_file_id == unrelated.id),
            )
            .first()
        )
        assert no_match is None


def test_name_match_stage_is_idempotent_on_rerun(app_env):
    from app.db import get_sessionmaker
    from app.models import MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme3"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.1080p.mkv").write_bytes(b"fake 1080p content" * 50)
    (root_dir / "Interstellar.2014.2160p.mkv").write_bytes(b"fake 2160p content, different" * 50)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme3", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        assert db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").count() == 1


def test_job_name_threshold_overrides_global_setting(app_env):
    """Pro-Job-Filter `name_threshold` (docs/04) überschreibt für diesen Job die
    sonst admin-/config-weite Mindest-Ähnlichkeit — hier so hoch gesetzt, dass
    das sonst gefundene Paar nicht mehr als Kandidat auftaucht."""
    import json

    from app.db import get_sessionmaker
    from app.models import MatchRecord
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme7"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.mkv").write_bytes(b"a" * 1000)
    (root_dir / "Interstellar2.2014.mkv").write_bytes(b"b" * 1000)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme7", root_dir)
        root_id = root.id
        job = _make_job(
            db, [root_id], profile="name_only", options_json=json.dumps({"name_threshold": 97})
        )
        job_id = job.id
    run_job_sync(job_id)

    with session_local() as db:
        # "interstellar" vs "interstellar2" scort 96 (siehe app.name_matcher) —
        # mit dem auf 97 angehobenen Job-Schwellenwert kein Kandidat mehr.
        assert db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").count() == 0


def test_name_match_refreshes_when_inputs_change(app_env):
    """Vorher: ein einmal gefundenes Namens-Kandidatenpaar wurde nie wieder neu
    bewertet, selbst wenn sich Titel/Jahr/Dauer einer beteiligten Datei änderten
    (stale blieb technisch immer False). Jetzt: Eingabeänderung -> Neubewertung;
    unreviewt wird still aktualisiert, bereits reviewt wird als stale geflaggt."""
    from app.db import get_sessionmaker
    from app.models import Media, MatchRecord, Review
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "filme4"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.1080p.mkv").write_bytes(b"fake 1080p content" * 50)
    (root_dir / "Interstellar.2014.2160p.mkv").write_bytes(b"fake 2160p content, different" * 50)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Filme4", root_dir)
        root_id = root.id
        job1 = _make_job(db, [root_id])
        job1_id = job1.id
    run_job_sync(job1_id)

    with session_local() as db:
        match = db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").one()
        match_id = match.id
        first_evaluated_at = match.evaluated_at
        first_fingerprint = match.match_input_signature
        assert match.stale is False
        assert first_fingerprint is not None

        # Eingabe ändert sich (z.B. Titel-Parser-Update liefert eine neue Dauer-
        # Schätzung), ohne dass die Datei selbst erneut gehasht/umbenannt wird.
        left_file_id = match.left_file_id
        media = db.query(Media).filter(Media.file_id == left_file_id).one()
        media.duration_ms = (media.duration_ms or 0) + 999_999
        db.commit()

    with session_local() as db:
        job2 = _make_job(db, [root_id])
        job2_id = job2.id
    run_job_sync(job2_id)

    with session_local() as db:
        refreshed = db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").one()
        assert refreshed.id == match_id, "Paar darf nicht dupliziert werden, nur aktualisiert"
        assert refreshed.match_input_signature != first_fingerprint
        assert refreshed.evaluated_at > first_evaluated_at
        assert refreshed.stale is False, "Noch nicht von Hand geprüft -> still aktualisieren, nicht stale"

        # Jetzt von Hand reviewen, dann die Eingabe erneut ändern.
        db.add(Review(target_type="pair", target_id=match_id, status="reviewed"))
        media = db.query(Media).filter(Media.file_id == left_file_id).one()
        media.duration_ms = (media.duration_ms or 0) + 123_456
        db.commit()

    with session_local() as db:
        job3 = _make_job(db, [root_id])
        job3_id = job3.id
    run_job_sync(job3_id)

    with session_local() as db:
        final = db.query(MatchRecord).filter(MatchRecord.method == "name_fuzzy").one()
        assert final.id == match_id
        assert final.stale is True, "Bereits geprüftes Paar: Änderung muss als stale auffallen, nicht stillschweigend überschrieben werden"


def test_progress_reports_stage_total_for_hash_and_metadata_stages(app_env, monkeypatch):
    """Fortschrittsbalken/ETA (Nutzerwunsch 28.12.2026): hash/metadata müssen ihre
    jeweilige Gesamtzahl *vorab* kennen (stage_total), bevor die erste Datei
    verarbeitet ist (stage_processed startet bei 0 je Stufe) — sonst könnte das
    Frontend keinen sinnvollen %/ETA-Balken zeichnen. discover/match/report haben
    bewusst keine Gesamtzahl (None), statt eine erfundene Zahl vorzutäuschen."""
    import app.scanner as scanner_module
    from PIL import Image

    from app.db import get_sessionmaker
    from app.scanner import run_job_sync

    scan_base = app_env["scan_base"]
    root_dir = scan_base / "mix"
    root_dir.mkdir()
    # 3 gleich große Dateien: 2 inhaltsgleich (-> Vollhash-Kandidaten), 1 abweichend
    # (scheidet schon beim Teilhash aus, siehe Teilhash-Abtastlänge in den Settings).
    same_size_content = b"x" * 4096
    (root_dir / "a.bin").write_bytes(same_size_content)
    (root_dir / "b.bin").write_bytes(same_size_content)
    (root_dir / "c.bin").write_bytes(b"y" * 4096)
    Image.new("RGB", (10, 10), color=(1, 2, 3)).save(root_dir / "foto.jpg", "JPEG")

    session_local = get_sessionmaker()
    with session_local() as db:
        root = _make_root_row(db, "Mix", root_dir)
        job = _make_job(db, [root.id])
        job_id = job.id

    snapshots: list[dict] = []
    original_save_progress = scanner_module._save_progress

    def _spying_save_progress(session_local_arg, job_id_arg, progress, stage=None):
        original_save_progress(session_local_arg, job_id_arg, progress, stage=stage)
        snapshots.append({"stage": stage, **progress.as_dict()})

    monkeypatch.setattr(scanner_module, "_save_progress", _spying_save_progress)

    run_job_sync(job_id)

    hash_snapshots = [s for s in snapshots if s["stage"] == "hash"]
    assert len(hash_snapshots) >= 2, "Mindestens Teilhash- und Vollhash-Substufe müssen je einen Snapshot liefern"

    partial_starts = [s for s in hash_snapshots if (s.get("stage_detail") or "").startswith("Teilhash")]
    assert partial_starts, "Kein Snapshot mit Teilhash-Detail gefunden"
    assert partial_starts[0]["stage_total"] == 3, "Alle 3 gleich großen Dateien sind Teilhash-Kandidaten"
    assert partial_starts[0]["stage_processed"] == 0, "Direkt nach Stufenstart darf noch nichts verarbeitet sein"

    full_starts = [s for s in hash_snapshots if (s.get("stage_detail") or "").startswith("Vollhash")]
    assert full_starts, "Kein Snapshot mit Vollhash-Detail gefunden"
    assert full_starts[0]["stage_total"] == 2, "Nur a.bin/b.bin teilen sich einen Teilhash, c.bin scheidet vorher aus"
    assert full_starts[0]["stage_processed"] == 0

    metadata_snapshots = [
        s for s in snapshots if s["stage"] == "metadata" and (s.get("stage_detail") or "").startswith("Technische")
    ]
    assert metadata_snapshots, "Metadaten-Stufe muss mindestens einen Snapshot mit eigener Gesamtzahl liefern"
    assert metadata_snapshots[0]["stage_total"] == 1, "Nur foto.jpg ist eine Metadaten-Kandidatin"
    assert metadata_snapshots[0]["stage_processed"] == 0, "Direkt nach Stufenstart darf noch nichts verarbeitet sein"
    assert metadata_snapshots[-1]["stage_processed"] == 1, "Am Stufenende muss die einzige Kandidatin verarbeitet sein"

    for s in snapshots:
        if s.get("stage_total"):
            assert s["stage_processed"] <= s["stage_total"], (
                f"stage_processed darf stage_total nie überschreiten (Stufe {s['stage']})"
            )

    discover_or_match_snapshots = [s for s in snapshots if s["stage"] in ("discover", "match", "report", None)]
    assert any(s.get("stage_total") is None for s in discover_or_match_snapshots), (
        "discover/match/report dürfen keine erfundene Gesamtzahl vortäuschen"
    )
