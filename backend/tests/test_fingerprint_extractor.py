from __future__ import annotations

import json
import subprocess

import pytest
from PIL import Image, ImageDraw

from app.fingerprint_extractor import (
    extract_audio_fingerprint,
    extract_image_fingerprint,
    extract_video_fingerprint,
)


def _make_jpeg(path, size=(200, 200), color=(10, 20, 30), noise=False):
    img = Image.new("RGB", size, color)
    if noise:
        # Ein paar große, unterschiedlich gefärbte Ellipsen statt Volltonfarbe,
        # damit der Schwarzbild-/Standbildfilter dieses Bild NICHT verwirft.
        # Großflächige Formen (keine feine Textur) überstehen eine
        # Verkleinerung auf die pHash-Zielgröße (32x32) robust, ein feines
        # Muster/Schachbrett würde durch die Skalierung stark verzerrt.
        draw = ImageDraw.Draw(img)
        w, h = size
        draw.ellipse([0, 0, w * 0.6, h * 0.6], fill=(230, 230, 230))
        draw.ellipse([w * 0.4, h * 0.4, w, h], fill=(20, 150, 20))
    img.save(path, "JPEG", quality=95)
    return path


def test_extract_image_fingerprint_identical_and_resized_are_close(tmp_path):
    a_path = tmp_path / "a.jpg"
    a = _make_jpeg(a_path, size=(200, 200), noise=True)
    with Image.open(a_path) as original:
        resized = original.resize((100, 100))
        b = tmp_path / "b.jpg"
        resized.save(b, "JPEG")  # exakt dasselbe Motiv, nur verkleinert
    c = _make_jpeg(tmp_path / "c.jpg", size=(200, 200), color=(250, 5, 5))  # komplett andere Farbe

    result_a = extract_image_fingerprint(a, max_pixels=64_000_000)
    result_b = extract_image_fingerprint(b, max_pixels=64_000_000)
    result_c = extract_image_fingerprint(c, max_pixels=64_000_000)

    assert result_a.status == "ok"
    assert result_b.status == "ok"
    assert result_c.status == "ok"
    assert result_a.phash_hex is not None
    # Gleicher Inhalt in anderer Auflösung: identischer oder nahezu identischer Hash.
    assert bin(int(result_a.phash_hex, 16) ^ int(result_b.phash_hex, 16)).count("1") <= 4
    # Komplett andere Farbe: deutlich mehr abweichende Bits.
    assert bin(int(result_a.phash_hex, 16) ^ int(result_c.phash_hex, 16)).count("1") > 10


def test_extract_image_fingerprint_unreadable_file_is_error(tmp_path):
    bogus = tmp_path / "not_an_image.jpg"
    bogus.write_bytes(b"not a real jpeg")
    result = extract_image_fingerprint(bogus, max_pixels=64_000_000)
    assert result.status == "error"
    assert result.phash_hex is None


def test_extract_video_fingerprint_without_duration_is_error(tmp_path):
    result = extract_video_fingerprint(
        tmp_path / "irrelevant.mkv", duration_ms=None, frame_count=10,
        frame_timeout_s=5, min_frame_stddev=4.0,
    )
    assert result.status == "error"
    assert "Laufzeit" in (result.error_message or "")


def test_extract_video_fingerprint_without_ffmpeg_binary_is_graceful(tmp_path, monkeypatch):
    def _raise(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", _raise)
    result = extract_video_fingerprint(
        tmp_path / "video.mkv", duration_ms=60_000, frame_count=3,
        frame_timeout_s=5, min_frame_stddev=4.0,
    )
    assert result.status == "error"
    assert "ffmpeg" in (result.error_message or "").lower()


def test_extract_video_fingerprint_samples_frames_and_skips_solid_ones(tmp_path, monkeypatch):
    """Simuliert ffmpeg: jeder Aufruf schreibt ein Fake-Frame-JPEG an die
    erwartete Zielposition. Ein Frame ist absichtlich einfarbig (Schwarzbild)
    und muss vom Standbildfilter verworfen werden, nicht gehasht."""
    call_count = {"n": 0}

    def _fake_run(cmd, capture_output, timeout, check):
        call_count["n"] += 1
        out_path = cmd[-1]
        if call_count["n"] == 2:
            _make_jpeg(out_path, size=(64, 64), color=(0, 0, 0))  # Schwarzbild
        else:
            _make_jpeg(out_path, size=(64, 64), noise=True)

        class FakeProc:
            returncode = 0
            stdout = b""
            stderr = b""

        return FakeProc()

    monkeypatch.setattr(subprocess, "run", _fake_run)
    result = extract_video_fingerprint(
        tmp_path / "video.mkv", duration_ms=60_000, frame_count=4,
        frame_timeout_s=5, min_frame_stddev=4.0,
    )
    assert result.status == "ok"
    # 4 Frames angefragt, 1 Schwarzbild verworfen -> 3 verwertbare Hashes.
    assert len(result.frame_hashes) == 3
    assert all(fh.phash_hex for fh in result.frame_hashes)


def test_extract_video_fingerprint_falls_back_to_software_when_hwaccel_fails(tmp_path, monkeypatch):
    """GPU-Erkennung (Nutzerwunsch 30.12.2026): schlägt der Hwaccel-Aufruf für
    einen Frame fehl (z. B. Codec von der GPU nicht unterstützt), muss
    automatisch ohne `-hwaccel` erneut versucht werden — nie als Jobfehler
    zählen, solange der Software-Pfad funktioniert."""
    calls: list[list[str]] = []

    def _fake_run(cmd, capture_output, timeout, check):
        calls.append(cmd)

        class FakeProc:
            stdout = b""
            stderr = b""

        proc = FakeProc()
        if "-hwaccel" in cmd:
            proc.returncode = 1  # GPU-Pfad schlägt fehl
        else:
            proc.returncode = 0
            _make_jpeg(cmd[-1], size=(64, 64), noise=True)
        return proc

    monkeypatch.setattr(subprocess, "run", _fake_run)
    result = extract_video_fingerprint(
        tmp_path / "video.mkv", duration_ms=60_000, frame_count=2,
        frame_timeout_s=5, min_frame_stddev=4.0, hwaccel="cuda",
    )
    assert result.status == "ok"
    assert len(result.frame_hashes) == 2
    # Pro Frame zwei Aufrufe: erst der gescheiterte Hwaccel-Versuch, dann der
    # erfolgreiche Software-Fallback.
    assert len(calls) == 4
    assert sum(1 for c in calls if "-hwaccel" in c) == 2


def test_extract_audio_fingerprint_parses_raw_json(tmp_path, monkeypatch):
    fake_payload = json.dumps({"duration": 123.4, "fingerprint": [11, 22, 33, 44]}).encode("utf-8")

    def _fake_run(cmd, capture_output, timeout, check):
        class FakeProc:
            returncode = 0
            stdout = fake_payload
            stderr = b""

        return FakeProc()

    monkeypatch.setattr(subprocess, "run", _fake_run)
    result = extract_audio_fingerprint(tmp_path / "song.mp3", timeout_s=10, max_length_s=120)
    assert result.status == "ok"
    assert result.chroma_raw == [11, 22, 33, 44]
    assert result.chroma_duration_s == pytest.approx(123.4)


def test_extract_audio_fingerprint_without_fpcalc_binary_is_graceful(tmp_path, monkeypatch):
    def _raise(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", _raise)
    result = extract_audio_fingerprint(tmp_path / "song.mp3", timeout_s=10, max_length_s=120)
    assert result.status == "error"
    assert "fpcalc" in (result.error_message or "").lower()


def test_extract_audio_fingerprint_rejects_non_list_fingerprint(tmp_path, monkeypatch):
    fake_payload = json.dumps({"duration": 5.0, "fingerprint": "AQADtEl0"}).encode("utf-8")

    def _fake_run(cmd, capture_output, timeout, check):
        class FakeProc:
            returncode = 0
            stdout = fake_payload
            stderr = b""

        return FakeProc()

    monkeypatch.setattr(subprocess, "run", _fake_run)
    result = extract_audio_fingerprint(tmp_path / "song.mp3", timeout_s=10, max_length_s=120)
    assert result.status == "error"
