"""Bewertung perzeptueller Fingerprint-Kandidatenpaare (Phase D).

Kein Score ist ein Beweis (AGENTS.md: "Ähnliche Namen niemals als Beweis
deklarieren" gilt sinngemäß auch hier) — jedes Ergebnis ist ein Hinweis mit
Score, Sampling-Parametern und ggf. Konflikten, nie ein automatischer Treffer.

Mehrband-Indexierung (docs/02 §4, "Mehrband-Index"): ein 64-Bit-pHash wird
in 4 Bänder à 16 Bit zerlegt; zwei Dateien gelten nur dann als Kandidat,
wenn mindestens ein Band exakt übereinstimmt — das vermeidet einen globalen
O(n²)-Vergleich (docs: "keine all-pairs über gesamte Bibliothek"), ohne
echte Nahtreffer zu verpassen (klassisches LSH-Banding-Argument: bei
genügend Bändern liegt ein ähnliches Paar mit hoher Wahrscheinlichkeit in
mindestens einem gemeinsamen Band).

Audio/Video erlauben zusätzlich eine kleine Offset-Suche (docs/02 §4:
"Segment-/Offsetabgleich implementieren"), um leicht unterschiedliche
Startpunkte/Schnittfassungen zu tolerieren — bewusst klein begrenzt, keine
vollständige Zeitversatzsuche (das wäre laut docs "optional", hier nicht
Teil der ersten Umsetzung).
"""

from __future__ import annotations

from dataclasses import dataclass, field

ALGORITHM_VERSION = "fp-v1"

BAND_BITS = 16
BAND_COUNT = 4
HASH_BITS = BAND_BITS * BAND_COUNT


@dataclass
class ImageMatchResult:
    score: int
    category: str  # image_similar_strong|image_similar


@dataclass
class VideoMatchResult:
    score: int
    matched_frames: int
    sampled_frames: int
    best_offset: int
    category: str  # video_similar_strong|video_similar


@dataclass
class AudioMatchResult:
    score: int
    best_offset: int
    duration_left_s: float | None
    duration_right_s: float | None
    category: str  # audio_similar_strong|audio_similar
    conflicts: list[dict] = field(default_factory=list)


def _hash_to_int(hex_str: str) -> int:
    return int(hex_str, 16)


def band_keys(phash_hex: str) -> list[tuple[int, int]]:
    """4 Bänder à 16 Bit für die LSH-artige Kandidatenbucketierung."""
    value = _hash_to_int(phash_hex)
    mask = (1 << BAND_BITS) - 1
    return [(i, (value >> (i * BAND_BITS)) & mask) for i in range(BAND_COUNT)]


def hamming_similarity_hex(a_hex: str, b_hex: str) -> int:
    """0-100: 100 = identischer Hash, 0 = alle 64 Bit unterschiedlich."""
    dist = bin(_hash_to_int(a_hex) ^ _hash_to_int(b_hex)).count("1")
    return round(100 * (1 - dist / HASH_BITS))


def evaluate_image_pair(a_hex: str, b_hex: str, *, min_score: int) -> ImageMatchResult | None:
    score = hamming_similarity_hex(a_hex, b_hex)
    if score < min_score:
        return None
    category = "image_similar_strong" if score >= 95 else "image_similar"
    return ImageMatchResult(score=score, category=category)


def evaluate_video_pair(
    frames_a: list[tuple[int, str]],
    frames_b: list[tuple[int, str]],
    *,
    min_score: int,
    min_matched_frames: int,
    max_offset: int = 2,
) -> VideoMatchResult | None:
    """frames_* sind zeitlich sortierte (t_ms, phash_hex)-Listen gleicher
    Sampling-Fraktionen (siehe fingerprint_extractor); ein Index-Offset
    toleriert leicht unterschiedliche Gesamtlaufzeiten/Schnittfassungen."""
    best_avg = 0
    best_matched = 0
    best_offset = 0
    for offset in range(-max_offset, max_offset + 1):
        pa, pb = (frames_a[offset:], frames_b) if offset >= 0 else (frames_a, frames_b[-offset:])
        n = min(len(pa), len(pb))
        if n == 0:
            continue
        scores = [hamming_similarity_hex(pa[i][1], pb[i][1]) for i in range(n)]
        matched = [s for s in scores if s >= min_score]
        if not matched:
            continue
        avg = round(sum(matched) / len(matched))
        if len(matched) > best_matched or (len(matched) == best_matched and avg > best_avg):
            best_matched, best_avg, best_offset = len(matched), avg, offset
    if best_matched < min_matched_frames:
        return None
    sampled = min(len(frames_a), len(frames_b))
    category = (
        "video_similar_strong"
        if best_avg >= 92 and best_matched >= max(min_matched_frames, round(sampled * 0.7))
        else "video_similar"
    )
    return VideoMatchResult(
        score=best_avg,
        matched_frames=best_matched,
        sampled_frames=sampled,
        best_offset=best_offset,
        category=category,
    )


def evaluate_audio_pair(
    chroma_a: list[int],
    duration_a_s: float | None,
    chroma_b: list[int],
    duration_b_s: float | None,
    *,
    min_score: int,
    max_offset: int = 5,
    min_overlap: int = 10,
) -> AudioMatchResult | None:
    best_score = 0
    best_offset = 0
    for offset in range(-max_offset, max_offset + 1):
        pa, pb = (chroma_a[offset:], chroma_b) if offset >= 0 else (chroma_a, chroma_b[-offset:])
        n = min(len(pa), len(pb))
        if n < min_overlap:
            continue
        bit_errors = sum(bin(x ^ y).count("1") for x, y in zip(pa[:n], pb[:n], strict=False))
        score = round(100 * (1 - bit_errors / (n * 32)))
        if score > best_score:
            best_score, best_offset = score, offset
    if best_score < min_score:
        return None

    conflicts: list[dict] = []
    if duration_a_s is not None and duration_b_s is not None:
        longer, shorter = max(duration_a_s, duration_b_s), min(duration_a_s, duration_b_s)
        if longer > 0 and (longer - shorter) / longer > 0.1:
            conflicts.append(
                {"type": "duration_conflict", "left": duration_a_s, "right": duration_b_s}
            )

    category = "audio_similar_strong" if best_score >= 95 and not conflicts else "audio_similar"
    return AudioMatchResult(
        score=best_score,
        best_offset=best_offset,
        duration_left_s=duration_a_s,
        duration_right_s=duration_b_s,
        category=category,
        conflicts=conflicts,
    )
