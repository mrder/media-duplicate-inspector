from __future__ import annotations

from datetime import datetime, timezone

from app.models import Media
from app.quality_rules import QualityEntry, evaluate_profile, list_profiles


def _media(kind: str, **kwargs) -> Media:
    defaults = dict(
        file_id="f",
        kind=kind,
        source="ffprobe",
        algorithm_version="v1",
        input_signature="sig",
        extracted_at=datetime.now(timezone.utc),
        status="ok",
        audio_languages_json="[]",
        subtitle_languages_json="[]",
    )
    defaults.update(kwargs)
    return Media(**defaults)


def _entry(file_id: str, size_bytes: int, media: Media | None) -> QualityEntry:
    return QualityEntry(file_id=file_id, size_bytes=size_bytes, media=media)


def test_list_profiles_returns_expected_ids():
    ids = {p.id for p in list_profiles()}
    assert ids == {"default", "technisch_maximal", "speicher_sparen", "kompatible_wiedergabe", "original_verlustfrei"}


def test_default_profile_never_declares_vorteil_or_nachteil():
    a = _entry("a", 1000, _media("video", width=1920, height=1080, video_codec="h264"))
    b = _entry("b", 2000, _media("video", width=3840, height=2160, video_codec="h264"))
    results = evaluate_profile("default", [a, b])
    all_verdicts = {r.verdict for file_results in results for r in file_results}
    assert "vorteil" not in all_verdicts
    assert "nachteil" not in all_verdicts
    res_a = next(r for r in results[0] if r.criterion_key == "resolution")
    res_b = next(r for r in results[1] if r.criterion_key == "resolution")
    assert res_a.verdict == "hinweis"
    assert res_b.verdict == "hinweis"


def test_technisch_maximal_prefers_higher_resolution():
    a = _entry("a", 1000, _media("video", width=1920, height=1080, video_codec="h264"))
    b = _entry("b", 2000, _media("video", width=3840, height=2160, video_codec="h264"))
    results = evaluate_profile("technisch_maximal", [a, b])
    res_a = next(r for r in results[0] if r.criterion_key == "resolution")
    res_b = next(r for r in results[1] if r.criterion_key == "resolution")
    assert res_a.verdict == "nachteil"
    assert res_b.verdict == "vorteil"


def test_bitrate_not_comparable_across_different_codecs():
    a = _entry("a", 1000, _media("video", width=1920, height=1080, video_codec="h264", bitrate_bps=5_000_000))
    b = _entry("b", 2000, _media("video", width=1920, height=1080, video_codec="hevc", bitrate_bps=2_000_000))
    results = evaluate_profile("technisch_maximal", [a, b])
    rate_a = next(r for r in results[0] if r.criterion_key == "bitrate_bps")
    rate_b = next(r for r in results[1] if r.criterion_key == "bitrate_bps")
    assert rate_a.verdict == "nicht_vergleichbar"
    assert rate_b.verdict == "nicht_vergleichbar"


def test_missing_value_is_not_comparable_never_a_disadvantage():
    a = _entry("a", 1000, _media("video", width=1920, height=1080))
    b = _entry("b", 2000, _media("video", width=None, height=None))
    results = evaluate_profile("technisch_maximal", [a, b])
    res_a = next(r for r in results[0] if r.criterion_key == "resolution")
    res_b = next(r for r in results[1] if r.criterion_key == "resolution")
    assert res_a.verdict == "nicht_vergleichbar"
    assert res_b.verdict == "nicht_vergleichbar"


def test_duration_stays_informational_even_in_scored_profile():
    a = _entry("a", 1000, _media("video", width=1920, height=1080, duration_ms=120_000))
    b = _entry("b", 2000, _media("video", width=1920, height=1080, duration_ms=90_000))
    results = evaluate_profile("technisch_maximal", [a, b])
    dur_a = next(r for r in results[0] if r.criterion_key == "duration_ms")
    dur_b = next(r for r in results[1] if r.criterion_key == "duration_ms")
    assert dur_a.verdict == "hinweis"
    assert dur_b.verdict == "hinweis"


def test_original_verlustfrei_prefers_lossless_audio():
    flac = _entry("a", 5000, _media("audio", audio_codec="flac", lossless=True))
    mp3 = _entry("b", 1000, _media("audio", audio_codec="mp3", lossless=False))
    results = evaluate_profile("original_verlustfrei", [flac, mp3])
    lossless_a = next(r for r in results[0] if r.criterion_key == "lossless")
    lossless_b = next(r for r in results[1] if r.criterion_key == "lossless")
    assert lossless_a.verdict == "vorteil"
    assert lossless_b.verdict == "nachteil"


def test_speicher_sparen_marks_min_resolution():
    low = _entry("a", 1000, _media("video", width=640, height=360))
    high = _entry("b", 5000, _media("video", width=1920, height=1080))
    results = evaluate_profile("speicher_sparen", [low, high])
    min_res_low = next(r for r in results[0] if r.criterion_key == "mindestauflösung")
    min_res_high = next(r for r in results[1] if r.criterion_key == "mindestauflösung")
    assert min_res_low.verdict == "hinweis"
    assert "unterschritten" in min_res_low.value_display
    assert min_res_high.verdict == "vorteil"
    assert "erfüllt" in min_res_high.value_display


def test_kompatible_wiedergabe_never_declares_unusual_codec_a_disadvantage():
    h264 = _entry("a", 1000, _media("video", video_codec="h264"))
    av1 = _entry("b", 1000, _media("video", video_codec="av1"))
    results = evaluate_profile("kompatible_wiedergabe", [h264, av1])
    codec_a = next(r for r in results[0] if r.criterion_key == "video_codec")
    codec_b = next(r for r in results[1] if r.criterion_key == "video_codec")
    assert codec_a.verdict == "vorteil"
    assert codec_b.verdict == "hinweis"
    assert codec_b.verdict != "nachteil"


def test_mixed_media_kinds_yield_no_crash_and_no_shared_criteria():
    video = _entry("a", 1000, _media("video", width=1920, height=1080))
    image = _entry("b", 1000, _media("image", width=1920, height=1080))
    results = evaluate_profile("technisch_maximal", [video, image])
    assert results[0] == []
    assert results[1] == []


def test_hdr_prefer_true_scoring():
    hdr = _entry("a", 1000, _media("video", hdr_hint="hdr10"))
    sdr = _entry("b", 1000, _media("video", hdr_hint="sdr"))
    results = evaluate_profile("technisch_maximal", [hdr, sdr])
    hdr_a = next(r for r in results[0] if r.criterion_key == "hdr_hint")
    hdr_b = next(r for r in results[1] if r.criterion_key == "hdr_hint")
    assert hdr_a.verdict == "vorteil"
    assert hdr_b.verdict == "nachteil"


def test_unknown_profile_raises_key_error():
    import pytest

    with pytest.raises(KeyError):
        evaluate_profile("does_not_exist", [_entry("a", 1, None)])
