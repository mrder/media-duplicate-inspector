from __future__ import annotations

from conftest import setup_admin


def _make_root(app_env, label: str):
    from app.db import get_sessionmaker
    from app.models import Root

    root_dir = app_env["scan_base"] / label
    root_dir.mkdir()
    session_local = get_sessionmaker()
    with session_local() as db:
        root = Root(label=label, container_path=str(root_dir), enabled=True, validation_status="ok")
        db.add(root)
        db.commit()
        db.refresh(root)
        return root.id


def _add_file(root_id: str, relative_path: str, media_type: str, state: str = "active"):
    from app.db import get_sessionmaker
    from app.models import File

    session_local = get_sessionmaker()
    with session_local() as db:
        db.add(
            File(
                root_id=root_id,
                relative_path=relative_path,
                size_bytes=1,
                mtime_ns=0,
                extension=relative_path.rsplit(".", 1)[-1],
                media_type=media_type,
                state=state,
                stat_signature="1:1",
            )
        )
        db.commit()


def test_content_type_hint_empty_root_has_no_dominant(client, app_env):
    setup_admin(client)
    root_id = _make_root(app_env, "leer")

    resp = client.get(f"/api/v1/roots/{root_id}/content-type-hint")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dominant"] is None
    assert body["sample_size"] == 0
    assert body["counts"] == {}


def test_content_type_hint_dominant_video(client, app_env):
    setup_admin(client)
    root_id = _make_root(app_env, "filme")
    _add_file(root_id, "a.mkv", "video")
    _add_file(root_id, "b.mkv", "video")
    _add_file(root_id, "c.mkv", "video")
    _add_file(root_id, "d.jpg", "image")

    resp = client.get(f"/api/v1/roots/{root_id}/content-type-hint")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dominant"] == "video"
    assert body["sample_size"] == 4
    assert body["counts"]["video"] == 3


def test_content_type_hint_mixed_when_no_majority(client, app_env):
    setup_admin(client)
    root_id = _make_root(app_env, "gemischt")
    _add_file(root_id, "a.mkv", "video")
    _add_file(root_id, "b.jpg", "image")

    resp = client.get(f"/api/v1/roots/{root_id}/content-type-hint")
    assert resp.status_code == 200, resp.text
    assert resp.json()["dominant"] == "mixed"


def test_content_type_hint_ignores_inactive_files(client, app_env):
    setup_admin(client)
    root_id = _make_root(app_env, "inaktiv")
    _add_file(root_id, "a.mkv", "video", state="missing")

    resp = client.get(f"/api/v1/roots/{root_id}/content-type-hint")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dominant"] is None
    assert body["sample_size"] == 0


def test_content_type_hint_404_for_unknown_root(client, app_env):
    setup_admin(client)
    resp = client.get("/api/v1/roots/does-not-exist/content-type-hint")
    assert resp.status_code == 404
