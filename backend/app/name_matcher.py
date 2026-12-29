"""Namensbasierte Kandidatenerkennung (Phase B, Slice 2).

Keine einzelne "magische" Prozentzahl (docs/02 §1, §3): Namensscore,
Jahr-Abgleich und Dauer-Abgleich werden als getrennte, transparente
Belege gespeichert. Gruppen werden für Namens-Kandidaten bewusst NICHT
gebildet ("Fuzzy-Gruppen nicht blind transitiv vereinigen", docs/02 §3) —
stattdessen einzelne Paar-Treffer (MatchRecord), die der Nutzer selbst
begutachtet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

ALGORITHM_VERSION = "name-v2"

_TRAILING_NUMBER_RE = re.compile(r"(\d+|[ivxlcdm]+)$")


@dataclass
class NameCandidateInput:
    file_id: str
    title_guess: str | None
    year_guess: int | None
    year_confident: bool
    duration_ms: int | None
    season: int | None
    episode: int | None


@dataclass
class NameMatchResult:
    name_score: int
    year_match: int | None
    duration_match: int | None
    evidence_coverage: int
    weighted_score: int
    category: str  # name_strong|name_candidate|name_hint|name_conflict
    conflicts: list[dict] = field(default_factory=list)


def _sequel_penalty(a: str, b: str) -> int:
    """"Film" vs. "Film 2": wenn genau eine Seite ein Zahlen-/Nummerierungs-
    Suffix hat, das der anderen fehlt, Score abwerten (docs/02 §2 Stufe 1)."""
    a_tokens = a.split()
    b_tokens = b.split()
    if not a_tokens or not b_tokens:
        return 0
    a_has_suffix = bool(_TRAILING_NUMBER_RE.search(a_tokens[-1])) if len(a_tokens) > 1 else False
    b_has_suffix = bool(_TRAILING_NUMBER_RE.search(b_tokens[-1])) if len(b_tokens) > 1 else False
    a_base = " ".join(a_tokens[:-1]) if a_has_suffix else a
    b_base = " ".join(b_tokens[:-1]) if b_has_suffix else b
    if a_has_suffix != b_has_suffix and a_base == b_base:
        return 25
    return 0


def name_score(title_a: str, title_b: str) -> int:
    ratio = fuzz.ratio(title_a, title_b)
    token_sort = fuzz.token_sort_ratio(title_a, title_b)
    base = round((ratio + token_sort) / 2)
    penalty = _sequel_penalty(title_a, title_b)
    return max(0, round(base - penalty))


def _year_match_score(a: NameCandidateInput, b: NameCandidateInput) -> tuple[int | None, dict | None]:
    if a.year_guess is None or b.year_guess is None:
        return None, None
    diff = abs(a.year_guess - b.year_guess)
    if diff == 0:
        return 100, None
    if diff == 1:
        return 50, None
    if a.year_confident and b.year_confident:
        return 0, {"type": "year_conflict", "left": a.year_guess, "right": b.year_guess}
    return 0, None


def _duration_match_score(a: NameCandidateInput, b: NameCandidateInput) -> int | None:
    if a.duration_ms is None or b.duration_ms is None or a.duration_ms <= 0 or b.duration_ms <= 0:
        return None
    longer = max(a.duration_ms, b.duration_ms)
    shorter = min(a.duration_ms, b.duration_ms)
    rel_diff = (longer - shorter) / longer
    if rel_diff <= 0.02:
        return 100
    if rel_diff <= 0.05:
        return 60
    return 0


def _episode_conflict(a: NameCandidateInput, b: NameCandidateInput) -> dict | None:
    if a.season is None or a.episode is None or b.season is None or b.episode is None:
        return None
    if (a.season, a.episode) != (b.season, b.episode):
        return {
            "type": "episode_conflict",
            "left": f"S{a.season:02d}E{a.episode:02d}",
            "right": f"S{b.season:02d}E{b.episode:02d}",
        }
    return None


def evaluate_pair(
    a: NameCandidateInput,
    b: NameCandidateInput,
    *,
    candidate_min_score: int = 70,
    strong_min_score: int = 90,
) -> NameMatchResult | None:
    if not a.title_guess or not b.title_guess:
        return None

    n_score = name_score(a.title_guess, b.title_guess)
    if n_score < candidate_min_score:
        return None

    year_match, year_conflict = _year_match_score(a, b)
    duration_match = _duration_match_score(a, b)
    episode_conflict = _episode_conflict(a, b)
    # Dauer klar unterschiedlich (>5 % relative Abweichung, docs/02 §3:
    # "wenn der Name ähnlich, die Dauer aber ganz anders ist, ist das ein
    # sichtbarer Widerspruch, kein bloßes Fehlen von Evidenz").
    duration_conflict = (
        {"type": "duration_conflict", "left": a.duration_ms, "right": b.duration_ms}
        if duration_match == 0
        else None
    )

    conflicts = [c for c in (year_conflict, episode_conflict, duration_conflict) if c is not None]

    weights: list[tuple[float, int]] = [(0.60, n_score)]
    if year_match is not None:
        weights.append((0.20, year_match))
    if duration_match is not None:
        weights.append((0.20, duration_match))
    total_weight = sum(w for w, _ in weights)
    weighted_score = round(sum(w * s for w, s in weights) / total_weight) if total_weight else n_score
    evidence_coverage = round(total_weight / 1.0 * 100)

    if conflicts:
        category = "name_conflict"
    elif year_match is None and duration_match is None:
        # Nur Namenshinweis ohne weitere Achse (docs/02 §3: "fehlen Jahr und
        # Dauer, bleibt Kategorie 'Namenshinweis'").
        category = "name_hint"
    elif weighted_score >= strong_min_score:
        category = "name_strong"
    elif weighted_score >= candidate_min_score:
        category = "name_candidate"
    else:
        category = "name_hint"

    return NameMatchResult(
        name_score=n_score,
        year_match=year_match,
        duration_match=duration_match,
        evidence_coverage=evidence_coverage,
        weighted_score=weighted_score,
        category=category,
        conflicts=conflicts,
    )


def bucket_key(title_guess: str | None) -> str | None:
    """Grobe Kandidaten-Bucketierung über das erste Titelwort, um einen
    globalen O(n²)-Vergleich zu vermeiden (docs/02 §2 Stufe 1)."""
    if not title_guess:
        return None
    first = title_guess.split()[0] if title_guess.split() else None
    return first
