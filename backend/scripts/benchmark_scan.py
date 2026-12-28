"""Performance-/Speicher-Benchmark für einen Scan-Job (Phase E, docs/06:
"Performance-/Memory-Tests und Benchmarks mit Dateianzahlen 10k/100k...
Metriken und Limits dokumentieren statt unbelegte Performanceversprechen").

Erzeugt eine synthetische Bibliothek aus kleinen Zufallsdateien in einem
frischen Scratch-Verzeichnis, legt eine eigene Scratch-SQLite-DB an (nie die
echte Konfiguration/Datenbank des Nutzers) und misst einen vollständigen
Job-Durchlauf (Standard: Profil "exact") per Stufe. Kein Netzwerk, keine
echten Medien — rein lokales Entwicklungswerkzeug, nicht Teil der App
selbst (wird nicht importiert, nicht im Docker-Image benötigt).

Aufruf (aus backend/, mit aktivierter venv):
    python scripts/benchmark_scan.py --file-count 10000
    python scripts/benchmark_scan.py --file-count 10000 --file-count 100000 --json results.json

Peak-Speicher: `tracemalloc` (reiner Python-Heap, plattformunabhängig) läuft
immer mit; zusätzlich der vom Betriebssystem gemessene Peak-RSS über
`resource.getrusage`, wo verfügbar (Linux/Mac — auf Windows nicht
vorhanden, dann wird das klar als "nicht verfügbar" ausgewiesen statt eine
Zahl zu erfinden).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import tracemalloc
import uuid
from pathlib import Path

try:
    import resource  # Unix/Mac; auf Windows nicht vorhanden
except ImportError:  # pragma: no cover - plattformabhängig
    resource = None

# Direkter Skriptaufruf (python scripts/benchmark_scan.py) setzt nur das
# Skriptverzeichnis selbst auf sys.path, nicht backend/ — app wäre sonst
# nicht importierbar.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _generate_library(root_dir: Path, file_count: int, min_bytes: int, max_bytes: int) -> float:
    """Erzeugt `file_count` Dateien mit zufälliger Größe/Inhalt in
    Unterordnern zu je 1000 Dateien (vermeidet ein einzelnes Verzeichnis mit
    hunderttausenden Einträgen, was auf manchen Dateisystemen selbst schon
    ein Performance-Faktor wäre, den dieser Benchmark nicht mitmessen will).
    Gibt die Erzeugungsdauer zurück (separat von der Scan-Messung)."""
    start = time.monotonic()
    rng_state = 0
    for i in range(file_count):
        sub = root_dir / f"ordner_{i // 1000:04d}"
        sub.mkdir(parents=True, exist_ok=True)
        size = min_bytes + (rng_state % max(1, max_bytes - min_bytes))
        rng_state = (rng_state * 1103515245 + 12345) & 0x7FFFFFFF
        (sub / f"datei_{i:07d}.bin").write_bytes(os.urandom(size))
    return time.monotonic() - start


def _run_benchmark(file_count: int, profile: str, min_bytes: int, max_bytes: int) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="mdi_bench_"))
    data_dir = scratch / "config"
    scan_base = scratch / "scan"
    scan_base.mkdir(parents=True)
    os.environ["MDI_DATA_DIR"] = str(data_dir)
    os.environ["MDI_SCAN_BASE"] = str(scan_base)
    os.environ["MDI_SQLITE_PATH"] = str(scratch / "bench.sqlite3")
    os.environ["MDI_COOKIE_SECURE"] = "false"
    # Wie in tests/conftest.py: ohne /proc/self/mountinfo (Windows, oder ein
    # Mount, den dieser Benchmark nicht wirklich einbindet) wäre die Root
    # sonst "fail-closed" nicht nutzbar und der Scan würde 0 Dateien finden.
    os.environ["MDI_ALLOW_UNVERIFIED_RO"] = "1"

    # Erst NACH dem Setzen der Env-Variablen importieren — app.config/app.db
    # cachen Settings/Engine global beim ersten Zugriff.
    from app.config import reset_settings_cache
    from app.db import Base, get_engine, get_sessionmaker, reset_engine_cache
    from app.models import Job, JobRoot, Root
    from app import scanner

    reset_settings_cache()
    reset_engine_cache()
    Base.metadata.create_all(bind=get_engine())

    gen_seconds = _generate_library(scan_base, file_count, min_bytes, max_bytes)

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(
            id=str(uuid.uuid4()), label="benchmark", container_path=str(scan_base),
            enabled=True, validation_status="ok",
        )
        db.add(root)
        db.flush()
        job = Job(id=str(uuid.uuid4()), profile=profile, state="queued", stage="discover", options_json="{}")
        db.add(job)
        db.flush()
        db.add(JobRoot(job_id=job.id, root_id=root.id))
        db.commit()
        job_id = job.id

    # Stufenübergänge mitschneiden, ohne scanner.py zu verändern:
    # _save_progress wird bei jedem Stufenwechsel mit stage=... aufgerufen.
    stage_marks: list[tuple[str, float]] = []
    seen_stages: set[str] = set()
    original_save_progress = scanner._save_progress
    bench_start = time.monotonic()

    def _tracking_save_progress(session_local_arg, job_id_arg, progress, stage=None, **kwargs):  # noqa: ANN001
        if stage is not None and stage not in seen_stages:
            seen_stages.add(stage)
            stage_marks.append((stage, time.monotonic() - bench_start))
        return original_save_progress(session_local_arg, job_id_arg, progress, stage=stage, **kwargs)

    scanner._save_progress = _tracking_save_progress
    tracemalloc.start()
    try:
        scanner.run_job_sync(job_id)
    finally:
        scanner._save_progress = original_save_progress
        total_seconds = time.monotonic() - bench_start
        _current, peak_python_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    peak_rss_kb = None
    if resource is not None:
        peak_rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # KiB unter Linux

    with session_local() as db:
        final_job = db.get(Job, job_id)
        final_state = final_job.state if final_job else "?"

    shutil.rmtree(scratch, ignore_errors=True)

    return {
        "file_count": file_count,
        "profile": profile,
        "final_state": final_state,
        "generation_seconds": round(gen_seconds, 2),
        "scan_seconds_total": round(total_seconds, 2),
        "stage_marks_seconds": [(s, round(t, 2)) for s, t in stage_marks],
        "files_per_second": round(file_count / total_seconds, 1) if total_seconds > 0 else None,
        "peak_python_heap_mib": round(peak_python_bytes / (1024 * 1024), 1),
        "peak_rss_mib": round(peak_rss_kb / 1024, 1) if peak_rss_kb is not None else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file-count", type=int, action="append", required=True, help="mehrfach angebbar")
    parser.add_argument("--profile", default="exact", choices=["exact", "name_only", "fingerprint"])
    parser.add_argument("--min-bytes", type=int, default=1024)
    parser.add_argument("--max-bytes", type=int, default=8192)
    parser.add_argument("--json", type=Path, default=None, help="Ergebnisse zusätzlich als JSON schreiben")
    args = parser.parse_args()

    results = []
    for count in args.file_count:
        print(f"\n== Benchmark: {count} Dateien, Profil {args.profile} ==", file=sys.stderr)
        result = _run_benchmark(count, args.profile, args.min_bytes, args.max_bytes)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    if args.json:
        args.json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
