from __future__ import annotations

from app.fingerprint_matcher import (
    band_keys,
    evaluate_audio_pair,
    evaluate_image_pair,
    evaluate_video_pair,
    hamming_similarity_hex,
)


def test_hamming_similarity_identical_hash_is_100():
    assert hamming_similarity_hex("abcdef0123456789", "abcdef0123456789") == 100


def test_hamming_similarity_fully_different_hash_is_0():
    assert hamming_similarity_hex("0000000000000000", "ffffffffffffffff") == 0


def test_band_keys_returns_four_bands_matching_shared_value():
    # Gleicher Hash -> alle 4 Bänder stimmen überein (Voraussetzung für den
    # Mehrband-Index: ein gemeinsames Band reicht, um als Kandidat zu gelten).
    a = band_keys("abcdef0123456789")
    b = band_keys("abcdef0123456789")
    assert len(a) == 4
    assert a == b


def test_band_keys_differ_for_different_hashes():
    a = band_keys("0000000000000000")
    b = band_keys("ffffffffffffffff")
    assert set(a).isdisjoint(set(b))


def test_evaluate_image_pair_below_threshold_is_none():
    # 1 Bit Unterschied von 64 -> Score 98, über jeder sinnvollen Schwelle.
    assert evaluate_image_pair("0000000000000001", "0000000000000000", min_score=85) is not None
    # Sehr unterschiedliche Hashes unterschreiten die Schwelle.
    assert evaluate_image_pair("0000000000000000", "ffffffffffffffff", min_score=85) is None


def test_evaluate_image_pair_strong_category_for_near_identical():
    result = evaluate_image_pair("0000000000000000", "0000000000000000", min_score=85)
    assert result is not None
    assert result.score == 100
    assert result.category == "image_similar_strong"


def test_evaluate_video_pair_requires_minimum_matched_frames():
    frames_a = [(i * 1000, "0000000000000000") for i in range(5)]
    frames_b_weak = [(0, "0000000000000001")] + [
        (i * 1000, "ffffffffffffffff") for i in range(1, 5)
    ]
    result = evaluate_video_pair(frames_a, frames_b_weak, min_score=85, min_matched_frames=3)
    assert result is None  # nur 1 von 5 Frames passt -> unter der Mindestanzahl


def test_evaluate_video_pair_accepts_matching_frame_set():
    frames_a = [(i * 1000, "0000000000000000") for i in range(5)]
    frames_b = [(i * 1000, "0000000000000000") for i in range(5)]
    result = evaluate_video_pair(frames_a, frames_b, min_score=85, min_matched_frames=3)
    assert result is not None
    assert result.matched_frames == 5
    assert result.category == "video_similar_strong"


def test_evaluate_video_pair_tolerates_small_offset():
    # frames_b ist frames_a um einen Frame-Index verschoben (z.B. leicht
    # andere Gesamtlaufzeit) -> bei Offset 0 passt nichts zusammen, erst die
    # Offset-Suche (hier -1) findet die eigentliche Übereinstimmung.
    distinct_hashes = [
        "0000000000000000",
        "000000000000ffff",
        "00000000ffff0000",
        "0000ffff00000000",
        "ffff000000000000",
        "ffffffffffffffff",
    ]
    frames_a = [(i * 1000, distinct_hashes[i]) for i in range(6)]
    frames_b = [(0, "f0f0f0f0f0f0f0f0")] + [
        (i * 1000, distinct_hashes[i - 1]) for i in range(1, 6)
    ]
    result = evaluate_video_pair(frames_a, frames_b, min_score=85, min_matched_frames=4, max_offset=2)
    assert result is not None
    assert result.matched_frames >= 4
    assert result.best_offset == -1


def test_evaluate_audio_pair_matches_identical_fingerprint():
    chroma = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    result = evaluate_audio_pair(chroma, 30.0, list(chroma), 30.0, min_score=85)
    assert result is not None
    assert result.score == 100
    assert result.category == "audio_similar_strong"
    assert result.conflicts == []


def test_evaluate_audio_pair_flags_duration_conflict_despite_match():
    chroma = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    result = evaluate_audio_pair(chroma, 30.0, list(chroma), 10.0, min_score=85)
    assert result is not None
    assert result.conflicts
    assert result.conflicts[0]["type"] == "duration_conflict"
    assert result.category == "audio_similar"  # Konflikt verhindert "strong"


def test_evaluate_audio_pair_rejects_dissimilar_fingerprints():
    chroma_a = [0] * 20
    chroma_b = [0xFFFFFFFF] * 20
    assert evaluate_audio_pair(chroma_a, 30.0, chroma_b, 30.0, min_score=85) is None


def test_evaluate_audio_pair_tolerates_small_offset():
    base = list(range(1, 21))
    shifted = [999] + base[:-1]  # um 1 verschobene Sequenz
    result = evaluate_audio_pair(base, 30.0, shifted, 30.0, min_score=85, max_offset=2)
    assert result is not None
