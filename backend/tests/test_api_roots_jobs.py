from __future__ import annotations

import time

from conftest import login, make_root_dir, setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def test_create_root_rejects_path_outside_scan_base(client, app_env):
    setup_admin(client)
    outside = str(app_env["data_dir"])
    resp = client.post(
        "/api/v1/roots",
        json={"label": "Böse Root", "container_path": outside},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 400


def test_create_root_rejects_scan_base_itself(client, app_env):
    """Der gesamte Scan-Basisordner selbst (nicht einer seiner Unterordner)
    darf nicht als Root angelegt werden — genau das passierte auf dem echten
    Server (Root "Media" = /scan), blockierte danach dauerhaft jede korrekt
    abgegrenzte Root über die Überschneidungsprüfung und ließ sich wegen
    eines separaten Performance-Fehlers (siehe PROJEKTSTATUS.md) auch nicht
    mehr entfernen."""
    setup_admin(client)
    resp = client.post(
        "/api/v1/roots",
        json={"label": "Media", "container_path": str(app_env["scan_base"])},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 400
    assert "Scan-Basisordner" in resp.json()["detail"]
    assert client.get("/api/v1/roots").json() == []


def test_create_root_rejects_traversal_segments(client):
    setup_admin(client)
    resp = client.post(
        "/api/v1/roots",
        json={"label": "Traversal", "container_path": "/scan/../etc"},
        headers=_csrf_headers(client),
    )
    assert resp.status_code in (400, 404)


def test_viewer_cannot_create_root(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.post(
        "/api/v1/users",
        json={"username": "viewer1", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    client.cookies.clear()
    login(client, "viewer1", "correct horse battery staple")
    resp = client.post(
        "/api/v1/roots",
        json={"label": "x", "container_path": str(app_env["scan_base"] / "x")},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 403


def test_discover_lists_unconfigured_subdirs_and_excludes_configured(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    scan_base = app_env["scan_base"]
    (scan_base / "filme").mkdir()
    (scan_base / "serien").mkdir()

    resp = client.get("/api/v1/roots/discover")
    assert resp.status_code == 200, resp.text
    names = {d["name"] for d in resp.json()}
    assert {"filme", "serien"} <= names

    create_resp = client.post(
        "/api/v1/roots",
        json={"label": "Filme", "container_path": str(scan_base / "filme")},
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text

    resp = client.get("/api/v1/roots/discover")
    names = {d["name"] for d in resp.json()}
    assert "filme" not in names
    assert "serien" in names


def test_browse_scan_base_descends_and_flags_configured_roots(client, app_env):
    """Verzeichnis-Browser ab scan_base: Nutzer klickt sich durch Unterordner
    statt den Container-Pfad blind einzutippen; schon konfigurierte Roots
    sind klar markiert, damit nicht versehentlich dieselbe oder eine
    überlappende Root doppelt entsteht."""
    setup_admin(client)
    headers = _csrf_headers(client)
    scan_base = app_env["scan_base"]
    make_root_dir(scan_base, "wurzel1/filme")
    make_root_dir(scan_base, "wurzel1/serien")

    resp = client.get("/api/v1/roots/browse")
    assert resp.status_code == 200, resp.text
    top = resp.json()
    assert top["is_scan_base"] is True
    assert top["already_root"] is False
    assert {e["name"] for e in top["entries"]} == {"wurzel1"}

    resp = client.get("/api/v1/roots/browse", params={"relative_path": "wurzel1"})
    assert resp.status_code == 200, resp.text
    nested = resp.json()
    assert nested["container_path"] == str(scan_base / "wurzel1")
    assert {e["name"] for e in nested["entries"]} == {"filme", "serien"}
    assert all(e["already_root"] is False for e in nested["entries"])

    create_resp = client.post(
        "/api/v1/roots",
        json={"label": "Filme", "container_path": str(scan_base / "wurzel1" / "filme")},
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text

    resp = client.get("/api/v1/roots/browse", params={"relative_path": "wurzel1"})
    by_name = {e["name"]: e for e in resp.json()["entries"]}
    assert by_name["filme"]["already_root"] is True
    assert by_name["filme"]["already_root_label"] == "Filme"
    assert by_name["serien"]["already_root"] is False


def test_browse_scan_base_rejects_traversal(client, app_env):
    setup_admin(client)
    resp = client.get("/api/v1/roots/browse", params={"relative_path": "../etc"})
    assert resp.status_code == 400


def test_viewer_cannot_browse_scan_base(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.post(
        "/api/v1/users",
        json={"username": "viewer3", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    client.cookies.clear()
    login(client, "viewer3", "correct horse battery staple")
    resp = client.get("/api/v1/roots/browse")
    assert resp.status_code == 403


def test_viewer_cannot_discover_roots(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.post(
        "/api/v1/users",
        json={"username": "viewer2", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    client.cookies.clear()
    login(client, "viewer2", "correct horse battery staple")
    resp = client.get("/api/v1/roots/discover")
    assert resp.status_code == 403


def test_full_scan_job_via_api_detects_exact_duplicates(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)

    root_dir = app_env["scan_base"] / "medien"
    root_dir.mkdir()
    content = b"API end-to-end duplicate content " * 200
    (root_dir / "original.dat").write_bytes(content)
    (root_dir / "kopie.dat").write_bytes(content)
    (root_dir / "anders.dat").write_bytes(b"komplett andere bytes")

    resp = client.post(
        "/api/v1/roots",
        json={"label": "Medien", "container_path": str(root_dir), "enabled": True},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    root_id = resp.json()["id"]
    assert resp.json()["enabled"] is True

    resp = client.post(
        "/api/v1/jobs", json={"root_ids": [root_id], "profile": "exact"}, headers=headers
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]

    final_state = None
    for _ in range(100):
        resp = client.get(f"/api/v1/jobs/{job_id}")
        assert resp.status_code == 200
        state = resp.json()["state"]
        if state in ("completed", "completed_with_errors", "failed", "canceled"):
            final_state = state
            break
        time.sleep(0.1)
    assert final_state == "completed", f"Job endete nicht erfolgreich: {final_state}"

    resp = client.get("/api/v1/files", params={"root_id": root_id, "limit": 10})
    assert resp.status_code == 200
    files_page = resp.json()
    assert files_page["page"]["total"] == 3

    resp = client.get("/api/v1/groups", params={"group_type": "exact_duplicate"})
    assert resp.status_code == 200
    groups_page = resp.json()
    assert groups_page["page"]["total"] == 1
    group_id = groups_page["items"][0]["id"]
    assert groups_page["items"][0]["member_count"] == 2

    resp = client.get(f"/api/v1/groups/{group_id}")
    assert resp.status_code == 200
    detail = resp.json()
    assert len(detail["members"]) == 2
    assert len(detail["matches"]) == 1
    assert detail["matches"][0]["evidence"][0]["type"] == "sha256"

    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 200
    dash = resp.json()
    assert dash["indexed_files"] == 3
    assert dash["exact_duplicate_groups"] == 1
    # Eine der beiden Kopien gilt als Gruppen-Repräsentant (hypothetisch
    # behalten), nur die andere zählt als Einsparpotenzial.
    assert dash["estimated_saving_bytes"] == len(content)

    resp = client.get("/api/v1/exports/matches")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    body = resp.text
    assert "original.dat" in body or "kopie.dat" in body


def test_full_scan_job_via_api_finds_name_candidate(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)

    root_dir = app_env["scan_base"] / "filme"
    root_dir.mkdir()
    (root_dir / "Interstellar.2014.1080p.BluRay.x264-GROUP.mkv").write_bytes(b"content a" * 300)
    (root_dir / "Interstellar.2014.2160p.HEVC-GROUP2.mkv").write_bytes(b"content b, different" * 300)

    resp = client.post(
        "/api/v1/roots",
        json={"label": "Filme", "container_path": str(root_dir), "enabled": True},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    root_id = resp.json()["id"]

    resp = client.post(
        "/api/v1/jobs", json={"root_ids": [root_id], "profile": "exact"}, headers=headers
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]

    final_state = None
    for _ in range(100):
        resp = client.get(f"/api/v1/jobs/{job_id}")
        state = resp.json()["state"]
        if state in ("completed", "completed_with_errors", "failed", "canceled"):
            final_state = state
            break
        time.sleep(0.1)
    assert final_state in ("completed", "completed_with_errors")

    resp = client.get("/api/v1/matches", params={"method": "name_fuzzy"})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    match = items[0]
    assert match["category"] in ("name_strong", "name_candidate")
    assert "Interstellar" in match["left_relative_path"] or "Interstellar" in match["right_relative_path"]
    evidence_types = {e["type"] for e in match["evidence"]}
    assert "name_score" in evidence_types
    # Als eigene, sortierbare Spalte denormalisiert (nicht nur im evidence-JSON) —
    # Wert aus evidence_json und Spalte müssen übereinstimmen.
    raw_score = next(e["value"] for e in match["evidence"] if e["type"] == "name_score")
    assert match["name_score"] == raw_score
    assert isinstance(match["name_score"], int)

    resp = client.get(
        "/api/v1/matches", params={"method": "name_fuzzy", "sort": "name_score", "sort_direction": "desc"}
    )
    assert resp.status_code == 200
    assert resp.json()["items"][0]["id"] == match["id"]

    # Review eines Namens-Kandidaten-Paares (target_type "pair") funktioniert
    # über den bereits vorhandenen generischen Review-Mechanismus.
    resp = client.put(
        f"/api/v1/reviews/pair/{match['id']}",
        json={"status": "reviewed", "note": "gleiche Auflösungsvariante", "chosen_keep_file_ids": []},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text


def test_job_filters_limit_indexing_via_api(client, app_env):
    """Pro-Job-Filter (docs/04): media_types/min_size_bytes über die echte API
    gesetzt, wirken auf den Scan und werden in der Job-Antwort gespiegelt."""
    setup_admin(client)
    headers = _csrf_headers(client)

    root_dir = app_env["scan_base"] / "gefiltert"
    root_dir.mkdir()
    (root_dir / "video.mkv").write_bytes(b"x" * 2000)
    (root_dir / "bild.jpg").write_bytes(b"y" * 2000)

    resp = client.post(
        "/api/v1/roots",
        json={"label": "Gefiltert", "container_path": str(root_dir), "enabled": True},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    root_id = resp.json()["id"]

    resp = client.post(
        "/api/v1/jobs",
        json={
            "root_ids": [root_id],
            "profile": "inventory",
            "media_types": ["video"],
            "min_size_bytes": 500,
        },
        headers=headers,
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]
    assert resp.json()["filters"] == {"media_types": ["video"], "min_size_bytes": 500}

    final_state = None
    for _ in range(100):
        resp = client.get(f"/api/v1/jobs/{job_id}")
        state = resp.json()["state"]
        if state in ("completed", "completed_with_errors", "failed", "canceled"):
            final_state = state
            break
        time.sleep(0.1)
    assert final_state == "completed"
    assert resp.json()["filters"] == {"media_types": ["video"], "min_size_bytes": 500}

    resp = client.get("/api/v1/files", params={"root_id": root_id})
    assert resp.status_code == 200
    paths = {f["relative_path"] for f in resp.json()["items"]}
    assert paths == {"video.mkv"}


def test_job_rejects_invalid_media_type_filter(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.post(
        "/api/v1/jobs",
        json={"root_ids": ["does-not-matter"], "media_types": ["nonsense"]},
        headers=headers,
    )
    assert resp.status_code == 422


def test_root_overlap_blocks_creation_even_when_existing_root_disabled(client, app_env):
    """Eine überlagernde, aber deaktivierte Root blockiert weiterhin neue Roots
    darunter (AGENTS.md: nie dieselben Dateien über zwei Roots sehen) —
    das ist beabsichtigt, keine Falschmeldung."""
    setup_admin(client)
    headers = _csrf_headers(client)
    make_root_dir(app_env["scan_base"], "wurzel1/nested")

    resp = client.post(
        "/api/v1/roots",
        json={"label": "Media", "container_path": str(app_env["scan_base"] / "wurzel1"), "enabled": False},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    resp = client.post(
        "/api/v1/roots",
        json={"label": "nested", "container_path": str(app_env["scan_base"] / "wurzel1" / "nested")},
        headers=headers,
    )
    assert resp.status_code == 409
    assert "Media" in resp.json()["detail"]


def test_delete_root_frees_path_for_new_overlapping_root(client, app_env):
    """Die eigentliche Lösung für den obigen Fall: eine fehlkonfigurierte
    Root löschen (nur App-Index, keine Quelldatei betroffen), danach ist der
    Pfad wieder frei für eine korrekt abgegrenzte Root.

    Eine Root auf dem gesamten scan_base selbst lässt sich seit der
    Schutzregel in `create_root` nicht mehr neu anlegen (siehe
    `test_create_root_rejects_scan_base_itself`) — genau so eine Root kann
    aber aus einer älteren Version bereits in der DB stehen (live beim
    Nutzer aufgetreten), daher hier bewusst direkt in der DB simuliert statt
    über die jetzt blockierende API."""
    from app.db import get_sessionmaker
    from app.models import Root

    setup_admin(client)
    headers = _csrf_headers(client)
    make_root_dir(app_env["scan_base"], "wurzel1")

    session_local = get_sessionmaker()
    with session_local() as db:
        legacy_root = Root(
            label="Media", container_path=str(app_env["scan_base"]), enabled=False,
            validation_status="ok",
        )
        db.add(legacy_root)
        db.commit()
        db.refresh(legacy_root)
        root_id = legacy_root.id

    resp = client.delete(f"/api/v1/roots/{root_id}", headers=headers)
    assert resp.status_code == 204

    resp = client.get("/api/v1/roots")
    assert resp.json() == []

    resp = client.post(
        "/api/v1/roots",
        json={"label": "wurzel1", "container_path": str(app_env["scan_base"] / "wurzel1")},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text


def test_cascade_delete_lookups_use_an_index_not_a_full_table_scan(app_env):
    """Direkter Regressionstest für die eigentliche Ursache: ohne
    `ix_matches_right_file_id`/`ix_group_members_file_id` sucht SQLite beim
    Kaskaden-Löschen einer Root mit vielen Dateien per vollem Tabellenscan
    über `matches`/`group_members` — bei einer großen Bibliothek praktisch
    nie fertig werdend. Prüft den Query-Plan direkt, damit ein künftiges
    Entfernen dieser Indizes sofort auffällt, auch ohne Daten in Skalengröße."""
    import sqlite3

    from app.config import get_settings
    from app.db import get_sessionmaker

    # Tabellen anlegen (Migrationen laufen in Tests nicht, app_env legt das
    # Schema per Base.metadata.create_all an) und Verbindung schließen, bevor
    # dieselbe Datei außerhalb von SQLAlchemy geöffnet wird.
    get_sessionmaker()
    con = sqlite3.connect(str(get_settings().sqlite_path))
    try:
        plan = con.execute("EXPLAIN QUERY PLAN DELETE FROM matches WHERE right_file_id = 'x'").fetchall()
        assert any("ix_matches_right_file_id" in str(row) for row in plan), plan
        plan = con.execute("EXPLAIN QUERY PLAN DELETE FROM group_members WHERE file_id = 'x'").fetchall()
        assert any("ix_group_members_file_id" in str(row) for row in plan), plan
    finally:
        con.close()


def test_delete_root_cascades_cleanly_when_file_is_right_side_of_match(client, app_env):
    """Regression: Löschen einer Root mit indizierten Dateien blieb praktisch
    hängen (voller Tabellenscan statt Indexsuche), sobald eine ihrer Dateien
    die *rechte* Seite eines Treffers war oder Mitglied einer Gruppe —
    `matches.right_file_id`/`group_members.file_id` hatten keinen eigenen
    Index (nur als zweite Spalte eines Unique-Index, für ein Lookup nach
    dieser Spalte allein nicht nutzbar). Migration `e091a69b5777` behebt das;
    dieser Test prüft die tatsächliche Kaskade über die echte API, nicht nur
    den Query-Plan."""
    from app.db import get_sessionmaker
    from app.models import File, Group, GroupMember, MatchRecord, Root

    setup_admin(client)
    headers = _csrf_headers(client)
    root_dir = app_env["scan_base"] / "zuloeschen"
    root_dir.mkdir()
    other_dir = app_env["scan_base"] / "andere_root"
    other_dir.mkdir()

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="ZuLoeschen", container_path=str(root_dir), enabled=True, validation_status="ok")
        other_root = Root(label="Andere", container_path=str(other_dir), enabled=True, validation_status="ok")
        db.add_all([root, other_root])
        db.commit()
        db.refresh(root)
        db.refresh(other_root)

        file_in_target_root = File(
            root_id=root.id, relative_path="a.dat", size_bytes=10, mtime_ns=0,
            extension="dat", media_type="other", stat_signature="a",
        )
        file_in_other_root = File(
            root_id=other_root.id, relative_path="b.dat", size_bytes=10, mtime_ns=0,
            extension="dat", media_type="other", stat_signature="b",
        )
        db.add_all([file_in_target_root, file_in_other_root])
        db.commit()
        db.refresh(file_in_target_root)
        db.refresh(file_in_other_root)

        # Datei der zu löschenden Root ist bewusst die *rechte* Seite —
        # genau der bisher ungeprüfte Pfad (right_file_id ohne eigenen Index).
        match = MatchRecord(
            left_file_id=file_in_other_root.id,
            right_file_id=file_in_target_root.id,
            method="full_hash",
            algorithm_version="sha256-v1",
            category="exact_duplicate",
        )
        group = Group(type="exact_duplicate", stable_key="k1")
        db.add_all([match, group])
        db.commit()
        db.refresh(group)
        db.add(GroupMember(group_id=group.id, file_id=file_in_target_root.id, role="member"))
        db.commit()

        root_id = root.id
        match_id = match.id
        file_id = file_in_target_root.id
        other_root_id = other_root.id
        other_file_id = file_in_other_root.id

    resp = client.delete(f"/api/v1/roots/{root_id}", headers=headers)
    assert resp.status_code == 204, resp.text

    with session_local() as db:
        assert db.get(Root, root_id) is None
        assert db.get(File, file_id) is None
        assert db.get(MatchRecord, match_id) is None
        assert db.query(GroupMember).filter(GroupMember.file_id == file_id).count() == 0
        # Die andere Root und ihre Datei bleiben unberührt.
        assert db.get(Root, other_root_id) is not None
        assert db.get(File, other_file_id) is not None


def test_delete_root_requires_admin(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    make_root_dir(app_env["scan_base"], "wurzel1")
    resp = client.post(
        "/api/v1/roots",
        json={"label": "Media", "container_path": str(app_env["scan_base"] / "wurzel1"), "enabled": False},
        headers=headers,
    )
    root_id = resp.json()["id"]

    resp = client.post(
        "/api/v1/users",
        json={"username": "viewer2", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    client.cookies.clear()
    login(client, "viewer2", "correct horse battery staple")
    resp = client.delete(f"/api/v1/roots/{root_id}", headers=_csrf_headers(client))
    assert resp.status_code == 403


def test_delete_nonexistent_root_returns_404(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.delete("/api/v1/roots/does-not-exist", headers=headers)
    assert resp.status_code == 404
