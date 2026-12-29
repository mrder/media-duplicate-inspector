from __future__ import annotations

from app.name_matcher import NameCandidateInput, bucket_key, evaluate_pair, name_score


def _f(file_id, title, year=None, year_confident=False, duration_ms=None, season=None, episode=None):
    return NameCandidateInput(
        file_id=file_id,
        title_guess=title,
        year_guess=year,
        year_confident=year_confident,
        duration_ms=duration_ms,
        season=season,
        episode=episode,
    )


def test_identical_titles_score_100():
    assert name_score("interstellar", "interstellar") == 100


def test_sequel_titles_are_penalized():
    plain = name_score("film", "film 3")
    unrelated = name_score("film", "film 3") - 0  # sanity: no crash
    assert plain < 100
    assert unrelated >= 0


def test_strong_match_with_same_name_year_and_duration():
    a = _f("a", "interstellar", year=2014, year_confident=False, duration_ms=10_140_000)
    b = _f("b", "interstellar", year=2014, year_confident=False, duration_ms=10_150_000)
    result = evaluate_pair(a, b)
    assert result is not None
    assert result.category == "name_strong"
    assert result.year_match == 100
    assert result.duration_match == 100
    assert result.evidence_coverage == 100


def test_name_only_match_stays_hint_category():
    a = _f("a", "some rare documentary title")
    b = _f("b", "some rare documentary title")
    result = evaluate_pair(a, b)
    assert result is not None
    assert result.category == "name_hint"
    assert result.evidence_coverage == 60


def test_year_conflict_downgrades_to_conflict_category():
    a = _f("a", "the movie", year=2010, year_confident=True, duration_ms=5_000_000)
    b = _f("b", "the movie", year=2020, year_confident=True, duration_ms=5_000_000)
    result = evaluate_pair(a, b)
    assert result is not None
    assert result.category == "name_conflict"
    assert any(c["type"] == "year_conflict" for c in result.conflicts)


def test_episode_conflict_downgrades_even_with_matching_name():
    a = _f("a", "the mandalorian", season=1, episode=1, duration_ms=2_400_000)
    b = _f("b", "the mandalorian", season=1, episode=2, duration_ms=2_400_000)
    result = evaluate_pair(a, b)
    assert result is not None
    assert result.category == "name_conflict"
    assert any(c["type"] == "episode_conflict" for c in result.conflicts)


def test_below_candidate_threshold_returns_none():
    a = _f("a", "completely different movie title here")
    b = _f("b", "another totally unrelated show name")
    assert evaluate_pair(a, b) is None


def test_missing_title_returns_none():
    a = _f("a", None)
    b = _f("b", "interstellar")
    assert evaluate_pair(a, b) is None


def test_duration_mismatch_beyond_threshold_is_a_visible_conflict():
    # Gleicher Name, aber Dauer komplett unterschiedlich: das ist ein
    # sichtbarer Widerspruch (z. B. unterschiedliche Filme/Episoden mit
    # zufällig ähnlichem Namen), kein bloßes "keine weitere Evidenz".
    a = _f("a", "interstellar", duration_ms=10_000_000)
    b = _f("b", "interstellar", duration_ms=5_000_000)
    result = evaluate_pair(a, b)
    assert result is not None
    assert result.duration_match == 0
    assert result.category == "name_conflict"
    assert any(c["type"] == "duration_conflict" for c in result.conflicts)


def test_bucket_key_uses_first_title_word():
    assert bucket_key("interstellar 2014") == "interstellar"
    assert bucket_key(None) is None
    assert bucket_key("") is None
