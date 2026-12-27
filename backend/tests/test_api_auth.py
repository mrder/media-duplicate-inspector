from __future__ import annotations

from conftest import setup_admin


def test_setup_requires_valid_token(client):
    resp = client.post(
        "/api/v1/auth/setup",
        json={"token": "wrong-token", "username": "admin", "password": "correct horse battery staple"},
    )
    assert resp.status_code == 403


def test_setup_then_login_flow(client):
    setup_admin(client)
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"


def test_setup_cannot_run_twice(client):
    setup_admin(client)
    from app.config import get_settings

    # Token-Datei wurde nach erfolgreichem Setup gelöscht.
    assert not get_settings().bootstrap_token_path.exists()
    resp = client.post(
        "/api/v1/auth/setup",
        json={"token": "irrelevant", "username": "admin2", "password": "correct horse battery staple"},
    )
    assert resp.status_code == 403


def test_login_wrong_password_rejected(client):
    setup_admin(client)
    client.cookies.clear()
    resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "falsch"})
    assert resp.status_code == 401


def test_unauthenticated_access_rejected(client):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_state_changing_request_requires_csrf_header(client):
    setup_admin(client)
    # Kein X-CSRF-Token-Header gesetzt -> muss verweigert werden, obwohl Session-Cookie gültig ist.
    resp = client.post("/api/v1/roots", json={"label": "x", "container_path": "/scan/x"})
    assert resp.status_code == 403


def test_state_changing_request_with_csrf_header_succeeds_for_admin(client, tmp_path):
    import os

    setup_admin(client)
    csrf = client.cookies.get("mdi_csrf")
    scan_base_root = os.environ["MDI_SCAN_BASE"]
    new_root = f"{scan_base_root}/freigabe"
    os.makedirs(new_root, exist_ok=True)
    resp = client.post(
        "/api/v1/roots",
        json={"label": "Freigabe", "container_path": new_root},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201, resp.text


def test_logout_invalidates_session(client):
    setup_admin(client)
    csrf = client.cookies.get("mdi_csrf")
    resp = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert resp.status_code == 200
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
