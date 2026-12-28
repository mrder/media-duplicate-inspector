from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image

from app.metadata_extractor import extract_image, extract_video_audio


def _make_jpeg(path: Path, width: int, height: int, with_exif_date: bool = False) -> None:
    img = Image.new("RGB", (width, height), color=(10, 20, 30))
    if with_exif_date:
        exif = img.getexif()
        exif[36867] = "2021:05:17 14:30:00"  # DateTimeOriginal
        img.save(path, "JPEG", exif=exif)
    else:
        img.save(path, "JPEG")


def test_extract_image_reads_dimensions_and_format(tmp_path):
    p = tmp_path / "pic.jpg"
    _make_jpeg(p, 64, 32)
    result = extract_image(p, max_pixels=10_000_000)
    assert result.status == "ok"
    assert result.kind == "image"
    assert result.width == 64
    assert result.height == 32
    assert result.image_format == "JPEG"


def test_extract_image_reads_exif_date(tmp_path):
    p = tmp_path / "pic_exif.jpg"
    _make_jpeg(p, 16, 16, with_exif_date=True)
    result = extract_image(p, max_pixels=10_000_000)
    assert result.status == "ok"
    assert result.exif_taken_at == "2021-05-17T14:30:00"


def test_extract_image_rejects_too_many_pixels(tmp_path):
    p = tmp_path / "big.jpg"
    _make_jpeg(p, 200, 200)
    result = extract_image(p, max_pixels=1000)  # 200*200 = 40000 > 1000
    assert result.status in ("error", "unsupported")
    assert result.error_message is not None


def test_extract_image_rejects_corrupt_file(tmp_path):
    p = tmp_path / "broken.jpg"
    p.write_bytes(b"not actually an image")
    result = extract_image(p, max_pixels=10_000_000)
    assert result.status == "error"
    assert result.kind == "unsupported"
    assert result.error_message is not None


def test_extract_video_audio_without_ffprobe_binary_is_graceful(tmp_path, monkeypatch):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())
    )
    p = tmp_path / "whatever.mkv"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=1_000_000)
    assert result.status == "error"
    assert "ffprobe" in (result.error_message or "").lower()


def test_extract_video_audio_handles_timeout(tmp_path, monkeypatch):
    def _raise_timeout(*a, **k):
        raise subprocess.TimeoutExpired(cmd="ffprobe", timeout=5)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)
    p = tmp_path / "slow.mkv"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=1_000_000)
    assert result.status == "error"
    assert "timeout" in (result.error_message or "").lower()


def test_extract_video_audio_handles_invalid_json(tmp_path, monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = b"not json at all"
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
    p = tmp_path / "x.mkv"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=1_000_000)
    assert result.status == "error"
    assert "json" in (result.error_message or "").lower()


def _fake_ffprobe_payload(streams: list[dict], duration: str = "120.5", bit_rate: str = "500000") -> bytes:
    return json.dumps(
        {"format": {"duration": duration, "format_name": "matroska,webm", "bit_rate": bit_rate}, "streams": streams}
    ).encode("utf-8")


def test_extract_video_audio_parses_video_stream(tmp_path, monkeypatch):
    streams = [
        {
            "codec_type": "video",
            "width": 1920,
            "height": 1080,
            "r_frame_rate": "24000/1001",
            "codec_name": "hevc",
            "color_transfer": "smpte2084",
            "disposition": {"attached_pic": 0},
        },
        {
            "codec_type": "audio",
            "codec_name": "eac3",
            "channels": 6,
            "sample_rate": "48000",
            "tags": {"language": "deu"},
        },
        {"codec_type": "subtitle", "tags": {"language": "eng"}},
    ]

    class FakeProc:
        returncode = 0
        stdout = _fake_ffprobe_payload(streams)
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
    p = tmp_path / "movie.mkv"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=1_000_000)

    assert result.status == "ok"
    assert result.kind == "video"
    assert result.duration_ms == 120500
    assert result.width == 1920
    assert result.height == 1080
    assert result.fps_num == 24000
    assert result.fps_den == 1001
    assert result.video_codec == "hevc"
    assert result.hdr_hint == "hdr10"
    assert result.audio_codec == "eac3"
    assert result.audio_channels == 6
    assert result.audio_languages == ["deu"]
    assert result.subtitle_languages == ["eng"]


def test_extract_video_audio_skips_cover_art_and_classifies_as_audio(tmp_path, monkeypatch):
    streams = [
        {"codec_type": "video", "codec_name": "mjpeg", "disposition": {"attached_pic": 1}, "width": 500, "height": 500},
        {"codec_type": "audio", "codec_name": "flac", "channels": 2, "sample_rate": "44100"},
    ]

    class FakeProc:
        returncode = 0
        stdout = _fake_ffprobe_payload(streams, duration="200.0", bit_rate="900000")
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
    p = tmp_path / "song.flac"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=1_000_000)

    assert result.status == "ok"
    assert result.kind == "audio"
    assert result.audio_codec == "flac"
    assert result.lossless is True
    assert result.sample_rate_hz == 44100


def test_extract_video_audio_rejects_oversized_output(tmp_path, monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = b"x" * 100
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
    p = tmp_path / "x.mkv"
    p.write_bytes(b"x")
    result = extract_video_audio(p, timeout_s=5, max_output_bytes=10)
    assert result.status == "error"
    assert "limit" in (result.error_message or "").lower()
