from __future__ import annotations

from conftest import login, setup_admin


def _csrf_headers(client) -> dict:
    return {"X-CSRF-Token": client.cookies.get("mdi_csrf")}


def test_get_settings_includes_fuzzy_thresholds_with_config_defaults(client):
    setup_admin(client)
    resp = client.get("/api/v1/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name_candidate_min_score"] == 70
    assert body["name_strong_min_score"] == 90
    assert body["name_match_top_k"] == 5
    assert body["name_match_max_pairs"] == 20_000


def test_patch_fuzzy_threshold_persists_and_is_returned(client):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.patch(
        "/api/v1/settings", json={"values": {"name_candidate_min_score": 60}}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name_candidate_min_score"] == 60

    resp = client.get("/api/v1/settings")
    assert resp.json()["name_candidate_min_score"] == 60


def test_patch_fuzzy_threshold_rejects_out_of_range(client):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.patch(
        "/api/v1/settings", json={"values": {"name_candidate_min_score": 101}}, headers=headers
    )
    assert resp.status_code == 400


def test_patch_fuzzy_threshold_rejects_non_integer(client):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.patch(
        "/api/v1/settings", json={"values": {"name_candidate_min_score": "hoch"}}, headers=headers
    )
    assert resp.status_code == 400


def test_patch_rejects_strong_below_candidate(client):
    setup_admin(client)
    headers = _csrf_headers(client)
    resp = client.patch(
        "/api/v1/settings",
        json={"values": {"name_candidate_min_score": 80, "name_strong_min_score": 70}},
        headers=headers,
    )
    assert resp.status_code == 400


def test_patch_settings_requires_admin(client):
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
    resp = client.patch(
        "/api/v1/settings",
        json={"values": {"name_candidate_min_score": 50}},
        headers=_csrf_headers(client),
    )
    assert resp.status_code == 403


def test_scanner_uses_db_overridden_threshold(client, app_env):
    """Eine über /settings gesetzte Schwelle wirkt tatsächlich auf den nächsten
    Scan, nicht nur auf die API-Antwort (direkt gegen die Scanner-Hilfsfunktion
    geprüft statt über volle Score-Berechnungen, deren konkrete Werte
    Implementationsdetail des Namensabgleichs sind, siehe app.name_matcher)."""
    from app.config import get_settings
    from app.db import get_sessionmaker
    from app.scanner import _effective_name_thresholds

    setup_admin(client)
    headers = _csrf_headers(client)

    scan = get_settings().scan
    session_local = get_sessionmaker()
    with session_local() as db:
        assert _effective_name_thresholds(db, scan) == (
            scan.name_candidate_min_score,
            scan.name_strong_min_score,
            scan.name_match_top_k,
            scan.name_match_max_pairs,
        )

    resp = client.patch(
        "/api/v1/settings",
        json={
            "values": {
                "name_candidate_min_score": 55,
                "name_strong_min_score": 95,
                "name_match_top_k": 3,
                "name_match_max_pairs": 500,
            }
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text

    with session_local() as db:
        assert _effective_name_thresholds(db, scan) == (55, 95, 3, 500)
