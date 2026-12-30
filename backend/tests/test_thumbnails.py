from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image

from app.thumbnails import (
    THUMBNAIL_LARGE_DIM,
    THUMBNAIL_MAX_DIM,
    ThumbnailError,
    render_image_thumbnail,
    render_video_frame,
)


def _make_jpeg(path: Path, width: int, height: int) -> None:
    Image.new("RGB", (width, height), color=(10, 20, 30)).save(path, "JPEG")


def test_render_image_thumbnail_scales_down_and_returns_jpeg_bytes(tmp_path):
    p = tmp_path / "pic.jpg"
    _make_jpeg(p, 1000, 500)
    data = render_image_thumbnail(p, max_pixels=10_000_000, max_dim=200)
    assert data[:2] == b"\xff\xd8"  # JPEG-Magic-Bytes
    out = Image.open(__import__("io").BytesIO(data))
    assert max(out.size) <= 200


def test_render_image_thumbnail_large_dim_bigger_than_default(tmp_path):
    p = tmp_path / "pic.jpg"
    _make_jpeg(p, 2000, 1000)
    thumb = render_image_thumbnail(p, max_pixels=10_000_000, max_dim=THUMBNAIL_MAX_DIM)
    large = render_image_thumbnail(p, max_pixels=10_000_000, max_dim=THUMBNAIL_LARGE_DIM)
    thumb_img = Image.open(__import__("io").BytesIO(thumb))
    large_img = Image.open(__import__("io").BytesIO(large))
    assert max(thumb_img.size) <= THUMBNAIL_MAX_DIM
    assert max(large_img.size) <= THUMBNAIL_LARGE_DIM
    assert max(large_img.size) > max(thumb_img.size)


def test_render_image_thumbnail_rejects_corrupt_file(tmp_path):
    p = tmp_path / "broken.jpg"
    p.write_bytes(b"not actually an image")
    try:
        render_image_thumbnail(p, max_pixels=10_000_000)
        assert False, "sollte ThumbnailError auslösen"
    except ThumbnailError as exc:
        assert "nicht lesbar" in str(exc) or "Bildformat" in str(exc)


def test_render_video_frame_without_ffmpeg_binary_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())
    )
    p = tmp_path / "clip.mkv"
    p.write_bytes(b"x")
    try:
        render_video_frame(p, timeout_s=5)
        assert False, "sollte ThumbnailError auslösen"
    except ThumbnailError as exc:
        assert "ffmpeg" in str(exc).lower()


def test_render_video_frame_handles_timeout(tmp_path, monkeypatch):
    def _raise_timeout(*a, **k):
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=5)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)
    p = tmp_path / "clip.mkv"
    p.write_bytes(b"x")
    try:
        render_video_frame(p, timeout_s=5)
        assert False, "sollte ThumbnailError auslösen"
    except ThumbnailError as exc:
        assert "timeout" in str(exc).lower()


def test_render_video_frame_retries_at_start_for_short_clips(tmp_path, monkeypatch):
    calls: list[list[str]] = []

    def _fake_run(cmd, **kwargs):
        calls.append(cmd)
        ss_index = cmd.index("-ss") + 1
        if cmd[ss_index] == "0.0":
            return subprocess.CompletedProcess(cmd, 0, stdout=b"\xff\xd8fake", stderr=b"")
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"frame not found")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    p = tmp_path / "short_clip.mkv"
    p.write_bytes(b"x")
    data = render_video_frame(p, timeout_s=5, seek_seconds=2.0)
    assert data == b"\xff\xd8fake"
    assert len(calls) == 2


def test_render_video_frame_fails_when_both_attempts_empty(tmp_path, monkeypatch):
    def _fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"no frame")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    p = tmp_path / "clip.mkv"
    p.write_bytes(b"x")
    try:
        render_video_frame(p, timeout_s=5)
        assert False, "sollte ThumbnailError auslösen"
    except ThumbnailError as exc:
        assert "frame" in str(exc).lower()
