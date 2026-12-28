from __future__ import annotations

from app.version import APP_BUILD, APP_VERSION


def test_health_exposes_version_unauthenticated(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["detail"]["version"] == APP_VERSION
    assert body["detail"]["build"] == APP_BUILD
    assert "release_date" in body["detail"]
