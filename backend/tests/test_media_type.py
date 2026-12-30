from __future__ import annotations

from app.media_type import classify


def test_classify_known_video_extensions():
    for ext in ("mkv", "mp4", "3gp", "mts", "m2v", "vob", "ogv"):
        assert classify(ext) == "video", ext


def test_classify_known_image_extensions():
    for ext in ("jpg", "cr2", "cr3", "arw", "dng", "orf", "rw2", "avif", "jxl"):
        assert classify(ext) == "image", ext


def test_classify_known_audio_extensions():
    for ext in ("mp3", "flac", "aiff", "aif", "dsf", "mka"):
        assert classify(ext) == "audio", ext


def test_classify_unknown_extension_is_other():
    assert classify("xyz123") == "other"


def test_classify_is_case_and_dot_insensitive():
    assert classify(".MKV") == "video"
    assert classify("MP3") == "audio"
