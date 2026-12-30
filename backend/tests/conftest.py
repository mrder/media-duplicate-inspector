from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "config"
    scan_base = tmp_path / "scan"
    data_dir.mkdir()
    scan_base.mkdir()
    monkeypatch.setenv("MDI_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MDI_SCAN_BASE", str(scan_base))
    monkeypatch.setenv("MDI_COOKIE_SECURE", "0")
    # /proc/self/mountinfo existiert hier nicht (kein Linux-Container) -> für Tests
    # bewusst als "nicht bestätigbar, aber akzeptiert" markieren. Die echte
    # Read-only-Durchsetzung wird separat in test_path_safety.py und beim
    # Docker-Smoke-Test auf Linux geprüft (siehe PROJEKTSTATUS.md).
    monkeypatch.setenv("MDI_ALLOW_UNVERIFIED_RO", "1")
    monkeypatch.delenv("MDI_SESSION_SECRET", raising=False)

    from app import config, db

    config.reset_settings_cache()
    db.reset_engine_cache()
    from app.db import Base, get_engine

    # app.models muss hier (nicht erst in einzelnen Testdateien) importiert
    # sein, damit alle ORM-Klassen bei Base registriert sind, bevor
    # create_all läuft - sonst legt create_all nur die Tabellen an, deren
    # Modul bereits an anderer Stelle geladen wurde (in der vollen Suite
    # durch frühere Testdateien meist schon der Fall, lässt aber eine
    # einzelne Testdatei ohne modulweiten app.models-Import mit
    # "no such table" fehlschlagen).
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())

    yield {"data_dir": data_dir, "scan_base": scan_base}

    db.reset_engine_cache()
    config.reset_settings_cache()


@pytest.fixture()
def app_module(app_env):
    import app.main as main_module

    importlib.reload(main_module)
    return main_module


@pytest.fixture()
def client(app_module):
    from fastapi.testclient import TestClient

    with TestClient(app_module.app) as c:
        yield c


def make_root_dir(scan_base: Path, name: str) -> Path:
    p = scan_base / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def setup_admin(client, username: str = "admin", password: str = "correct horse battery staple") -> None:
    from app.config import get_settings

    settings = get_settings()
    token = settings.bootstrap_token_path.read_text(encoding="utf-8").strip()
    resp = client.post(
        "/api/v1/auth/setup", json={"token": token, "username": username, "password": password}
    )
    assert resp.status_code == 201, resp.text


def login(client, username: str = "admin", password: str = "correct horse battery staple") -> str:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return client.cookies.get("mdi_csrf")
