from __future__ import annotations

from conftest import login, setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def _seed_file_with_media(app_env) -> str:
    from app.db import get_sessionmaker
    from app.models import File, Media, Root

    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label="Medien", container_path=str(app_env["scan_base"]), enabled=True, validation_status="ok")
        db.add(root)
        db.commit()
        db.refresh(root)
        f = File(
            root_id=root.id,
            relative_path="film.mkv",
            size_bytes=1000,
            mtime_ns=0,
            stat_signature="sig",
        )
        db.add(f)
        db.flush()
        db.add(
            Media(
                file_id=f.id,
                kind="video",
                source="ffprobe",
                algorithm_version="v1",
                input_signature="sig",
                status="ok",
                title_guess="Film",
                year_guess=2020,
            )
        )
        db.commit()
        return f.id


def test_tmdb_settings_default_disabled_and_no_key(client, app_env):
    setup_admin(client)
    resp = client.get("/api/v1/tmdb/settings")
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "has_api_key": False}


def test_tmdb_settings_update_masks_api_key(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)

    resp = client.put(
        "/api/v1/tmdb/settings", json={"enabled": True, "api_key": "geheim-123"}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == {"enabled": True, "has_api_key": True}
    assert "geheim-123" not in resp.text

    # Erneutes Lesen zeigt den Schlüssel weiterhin nie im Klartext.
    resp = client.get("/api/v1/tmdb/settings")
    assert resp.json() == {"enabled": True, "has_api_key": True}
    assert "geheim-123" not in resp.text

    # api_key weglassen (None) lässt den gespeicherten Schlüssel unverändert.
    resp = client.put("/api/v1/tmdb/settings", json={"enabled": False}, headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "has_api_key": True}

    # Leerer String löscht den Schlüssel.
    resp = client.put("/api/v1/tmdb/settings", json={"enabled": False, "api_key": ""}, headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "has_api_key": False}


def test_tmdb_settings_requires_admin(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    client.post(
        "/api/v1/users",
        json={"username": "viewer1", "password": "correct horse battery staple", "role": "viewer"},
        headers=headers,
    )
    login(client, "viewer1", "correct horse battery staple")
    resp = client.get("/api/v1/tmdb/settings")
    assert resp.status_code == 403


def test_tmdb_search_rejected_when_disabled(client, app_env):
    setup_admin(client)
    resp = client.get("/api/v1/tmdb/search", params={"query": "Testfilm"})
    assert resp.status_code == 409
    assert "deaktiviert" in resp.json()["detail"]


def test_tmdb_search_rejected_without_api_key(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    client.put("/api/v1/tmdb/settings", json={"enabled": True}, headers=headers)
    resp = client.get("/api/v1/tmdb/search", params={"query": "Testfilm"})
    assert resp.status_code == 409
    assert "Schlüssel" in resp.json()["detail"]


def test_tmdb_search_returns_normalized_candidates(client, app_env, monkeypatch):
    import app.tmdb_client as tmdb_client

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "results": [
                    {"id": 603, "title": "Testfilm", "release_date": "2020-05-01", "overview": "Ein Test."},
                    {"id": 604, "title": "Ohne Jahr", "release_date": "", "overview": None},
                ]
            }

    captured = {}

    def _fake_get(url, params=None, headers=None, timeout=None, follow_redirects=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["follow_redirects"] = follow_redirects
        return _FakeResponse()

    monkeypatch.setattr(tmdb_client.httpx, "get", _fake_get)

    setup_admin(client)
    headers = _csrf_headers(client)
    client.put("/api/v1/tmdb/settings", json={"enabled": True, "api_key": "geheim-123"}, headers=headers)

    resp = client.get("/api/v1/tmdb/search", params={"query": "Testfilm", "year": 2020})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == [
        {"tmdb_id": 603, "title": "Testfilm", "year": 2020, "overview": "Ein Test."},
        {"tmdb_id": 604, "title": "Ohne Jahr", "year": None, "overview": None},
    ]
    # API-Key wird nicht in der URL übertragen, sondern im Authorization-Header.
    assert "geheim-123" not in captured["url"]
    assert captured["headers"]["Authorization"] == "Bearer geheim-123"
    assert captured["follow_redirects"] is False


def test_tmdb_search_surfaces_invalid_key_error(client, app_env, monkeypatch):
    import app.tmdb_client as tmdb_client

    class _FakeResponse:
        status_code = 401

        def json(self):
            return {}

    monkeypatch.setattr(tmdb_client.httpx, "get", lambda *a, **k: _FakeResponse())

    setup_admin(client)
    headers = _csrf_headers(client)
    client.put("/api/v1/tmdb/settings", json={"enabled": True, "api_key": "falsch"}, headers=headers)

    resp = client.get("/api/v1/tmdb/search", params={"query": "Testfilm"})
    assert resp.status_code == 502
    assert "ungültig" in resp.json()["detail"]


def test_tmdb_confirm_and_clear_match(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    file_id = _seed_file_with_media(app_env)

    resp = client.post(
        f"/api/v1/tmdb/files/{file_id}/confirm",
        json={"tmdb_id": 603, "title": "Testfilm", "year": 2020},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    from app.db import get_sessionmaker
    from app.models import Media

    session_local = get_sessionmaker()
    with session_local() as db:
        media = db.query(Media).filter(Media.file_id == file_id).first()
        assert media.tmdb_id == 603
        assert media.tmdb_title == "Testfilm"
        assert media.tmdb_year == 2020
        assert media.tmdb_confirmed_at is not None
        assert media.tmdb_confirmed_by_user_id is not None

    resp = client.get("/api/v1/files")
    assert resp.status_code == 200
    entry = next(item for item in resp.json()["items"] if item["id"] == file_id)
    assert entry["media"]["tmdb_id"] == 603
    assert entry["media"]["tmdb_title"] == "Testfilm"

    resp = client.delete(f"/api/v1/tmdb/files/{file_id}/match", headers=headers)
    assert resp.status_code == 204

    with session_local() as db:
        media = db.query(Media).filter(Media.file_id == file_id).first()
        assert media.tmdb_id is None
        assert media.tmdb_confirmed_at is None


def test_tmdb_confirm_unknown_file_returns_404(client, app_env):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.post(
        "/api/v1/tmdb/files/unbekannt/confirm",
        json={"tmdb_id": 1, "title": "x"},
        headers=headers,
    )
    assert resp.status_code == 404
