from __future__ import annotations

import time

from conftest import login, setup_admin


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

    resp = client.get("/api/v1/exports/matches")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    body = resp.text
    assert "original.dat" in body or "kopie.dat" in body
