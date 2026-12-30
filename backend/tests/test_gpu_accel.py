from __future__ import annotations

import subprocess
from pathlib import Path

from app import gpu_accel
from app.gpu_accel import detect_gpu_capability


class _FakeProc:
    def __init__(self, returncode: int = 0, stdout: bytes = b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = b""


def test_detect_gpu_capability_off_mode_never_calls_subprocess(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("subprocess.run darf bei MDI_GPU_ACCEL=off nicht aufgerufen werden")

    monkeypatch.setattr(subprocess, "run", _boom)
    cap = detect_gpu_capability(mode="off")
    assert cap.available is False
    assert cap.method is None
    assert "off" in cap.detail


def test_detect_gpu_capability_no_ffmpeg_is_graceful(monkeypatch):
    def _raise(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", _raise)
    cap = detect_gpu_capability(mode="auto")
    assert cap.available is False
    assert cap.method is None
    assert "ffmpeg" in cap.detail.lower()


def test_detect_gpu_capability_ffmpeg_without_relevant_hwaccel(monkeypatch):
    def _fake_run(cmd, capture_output, timeout, check):
        assert cmd[:2] == ["ffmpeg", "-hide_banner"]
        return _FakeProc(stdout=b"Hardware acceleration methods:\nnone\nauto\n")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    cap = detect_gpu_capability(mode="auto")
    assert cap.available is False
    assert "unterstützt kein" in cap.detail


def test_detect_gpu_capability_cuda_listed_but_no_device(monkeypatch):
    def _fake_run(cmd, capture_output, timeout, check):
        return _FakeProc(stdout=b"Hardware acceleration methods:\ncuda\n")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setattr(gpu_accel.Path, "glob", lambda self, pattern: iter([]))
    monkeypatch.setattr(gpu_accel.Path, "is_dir", lambda self: False)
    cap = detect_gpu_capability(mode="nvdec")
    assert cap.available is False
    assert "Gerät" in cap.detail


def test_detect_gpu_capability_device_present_but_smoke_test_fails(monkeypatch, tmp_path):
    calls: list[list[str]] = []

    def _fake_run(cmd, capture_output, timeout, check):
        calls.append(cmd)
        if "-hwaccels" in cmd:
            return _FakeProc(stdout=b"Hardware acceleration methods:\nvaapi\n")
        if cmd[0] == "ffmpeg" and "-f" in cmd:
            # Software-Encode des winzigen Testbilds gelingt...
            Path(cmd[-1]).write_bytes(b"fake-mp4")
            return _FakeProc(returncode=0)
        if cmd[0] == "ffmpeg" and "-hwaccel" in cmd:
            # ...aber der Hwaccel-Testdecode schlägt fehl (Geräte sichtbar,
            # aber keine passenden Treiberbibliotheken im Container).
            return _FakeProc(returncode=1)
        raise AssertionError(f"unerwarteter Aufruf: {cmd}")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setattr(gpu_accel.Path, "is_dir", lambda self: True)
    monkeypatch.setattr(gpu_accel.Path, "glob", lambda self, pattern: iter([Path("/dev/dri/renderD128")]))
    cap = detect_gpu_capability(mode="vaapi")
    assert cap.available is False
    assert "Testdecode fehlgeschlagen" in cap.detail
    assert any("-hwaccels" in c for c in calls)


def test_detect_gpu_capability_full_success_path(monkeypatch):
    def _fake_run(cmd, capture_output, timeout, check):
        if "-hwaccels" in cmd:
            return _FakeProc(stdout=b"Hardware acceleration methods:\nvaapi\n")
        if "-f" in cmd:
            Path(cmd[-1]).write_bytes(b"fake-mp4")
            return _FakeProc(returncode=0)
        if "-hwaccel" in cmd:
            Path(cmd[-1]).write_bytes(b"fake-jpg")
            return _FakeProc(returncode=0)
        raise AssertionError(f"unerwarteter Aufruf: {cmd}")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    monkeypatch.setattr(gpu_accel.Path, "is_dir", lambda self: True)
    monkeypatch.setattr(gpu_accel.Path, "glob", lambda self, pattern: iter([Path("/dev/dri/renderD128")]))
    cap = detect_gpu_capability(mode="vaapi")
    assert cap.available is True
    assert cap.method == "vaapi"


def test_detect_gpu_capability_real_call_on_this_machine_has_no_gpu():
    """Lebender Sanity-Check (kein Mock): auf diesem Entwicklungsrechner ohne
    Nvidia-GPU und ohne ffmpeg muss die Erkennung sauber `available=False`
    liefern, nie eine Exception werfen (AGENTS.md: keine Vortäuschung)."""
    cap = detect_gpu_capability(mode="auto")
    assert cap.available is False
    assert cap.method is None
    assert cap.detail
