"""Qualitätsregeln/Behaltensprofile (Phase B, Slice 3, docs/02 §4 + docs/08 Abschnitt B).

Qualität beschreibt Nutzwert, nicht Identität. Es gibt **keine** einzelne
absolute Rangfolge: Ein Profil ist eine konfigurierbare Linse auf dieselben
Rohdaten, niemals eine Entscheidung. Diese Funktionen berechnen daher nie
einen Gesamt-Score oder eine "beste Datei" — nur je Kriterium ein Verdikt
pro Datei ("vorteil"/"nachteil"/"hinweis"/"nicht_vergleichbar"/"gleich").
Fehlende Werte führen immer zu "nicht_vergleichbar", nie zu einer
Abwertung. 4K ist nicht automatisch besser als sauberer 1080p-Encode,
höhere Bitrate ist über Codecs hinweg nicht direkt vergleichbar, FLAC ist
kein Beweis für eine verlustfreie Quelle — diese Vorbehalte stecken in den
Kriteriumsdefinitionen selbst (Vergleichsgruppen, "informational"-Kriterien
ohne Wertung), nicht als Sonderfall im Aufrufer.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, cast

from app.models import Media

Verdict = Literal["vorteil", "nachteil", "hinweis", "nicht_vergleichbar", "gleich"]
Direction = Literal["higher_better", "lower_better", "prefer_true", "prefer_value", "informational"]
Kind = Literal["video", "image", "audio"]


@dataclass
class QualityEntry:
    """Eingabe für evaluate_profile: eine Datei mit ihren (ggf. fehlenden) Metadaten."""

    file_id: str
    size_bytes: int
    media: Media | None


@dataclass
class Criterion:
    key: str
    label: str
    direction: Direction
    extractor: Callable[[QualityEntry], Any]
    display: Callable[[Any], str] = str
    # Nur relevant bei higher_better/lower_better: Werte sind nur innerhalb
    # derselben Gruppe sinnvoll vergleichbar (z. B. Bitrate nur bei
    # gleichem Codec). None = immer in einer gemeinsamen Gruppe.
    comparable_group_key: Callable[[QualityEntry], Any] | None = None


@dataclass
class CriterionResult:
    criterion_key: str
    label: str
    value_display: str
    verdict: Verdict


@dataclass
class QualityProfile:
    id: str
    label: str
    description: str
    scored: bool
    # kind -> Liste von Kriteriumsschlüsseln, die für dieses Profil
    # tatsächlich gewertet werden (alle anderen Kriterien bleiben rein
    # informativ angezeigt, unabhängig von ihrer intrinsischen direction).
    criteria_keys: dict[Kind, list[str]] = field(default_factory=dict)
    min_width: int | None = None
    min_height: int | None = None
    preferred_values: dict[str, list[str]] = field(default_factory=dict)


def _bool_display(v: Any) -> str:
    if v is True:
        return "ja"
    if v is False:
        return "nein"
    return "—"


def _fps_extractor(entry: QualityEntry) -> float | None:
    m = entry.media
    if m is None or not m.fps_num or not m.fps_den:
        return None
    return round(m.fps_num / m.fps_den, 2)


def _resolution_extractor(entry: QualityEntry) -> int | None:
    m = entry.media
    if m is None or not m.width or not m.height:
        return None
    return m.width * m.height


def _json_len(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return len(values) if isinstance(values, list) else None


def _hdr_active(entry: QualityEntry) -> bool | None:
    m = entry.media
    if m is None or m.kind != "video":
        return None
    if m.hdr_hint is None:
        return None
    return m.hdr_hint.lower() not in ("sdr", "")


def _media_attr(attr: str, *, kind: Kind | None = None) -> Callable[[QualityEntry], Any]:
    def extractor(entry: QualityEntry) -> Any:
        m = entry.media
        if m is None or (kind is not None and m.kind != kind):
            return None
        return getattr(m, attr)

    return extractor


def _codec_group(attr: str) -> Callable[[QualityEntry], Any]:
    def group_key(entry: QualityEntry) -> Any:
        m = entry.media
        return getattr(m, attr) if m is not None else None

    return group_key


def _audio_bitrate_group(entry: QualityEntry) -> Any:
    m = entry.media
    if m is None:
        return None
    return (m.audio_codec, m.lossless)


VIDEO_CRITERIA: list[Criterion] = [
    Criterion("resolution", "Auflösung (Pixelfläche)", "higher_better", _resolution_extractor,
              lambda v: f"{v} px²" if v else "—"),
    Criterion("fps", "Bildrate", "higher_better", _fps_extractor, lambda v: f"{v} fps" if v else "—"),
    Criterion("video_codec", "Video-Codec", "informational", _media_attr("video_codec"), lambda v: v or "—"),
    Criterion("bitrate_bps", "Bitrate", "higher_better", _media_attr("bitrate_bps"),
              lambda v: f"{v / 1000:.0f} kbps" if v else "—",
              comparable_group_key=_codec_group("video_codec")),
    Criterion("hdr_hint", "HDR", "prefer_true", _hdr_active, _bool_display),
    Criterion("bit_depth", "Bittiefe", "higher_better", _media_attr("bit_depth"), lambda v: f"{v} bit" if v else "—"),
    Criterion("audio_channels", "Audio-Kanäle", "higher_better", _media_attr("audio_channels"),
              lambda v: str(v) if v else "—"),
    Criterion("audio_languages", "Tonsprachen (Anzahl)", "higher_better",
              lambda e: _json_len(e.media.audio_languages_json) if e.media else None, lambda v: str(v) if v is not None else "—"),
    Criterion("subtitle_languages", "Untertitel (Anzahl)", "higher_better",
              lambda e: _json_len(e.media.subtitle_languages_json) if e.media else None, lambda v: str(v) if v is not None else "—"),
    Criterion("container", "Container", "informational", _media_attr("container"), lambda v: v or "—"),
    Criterion("duration_ms", "Laufzeit", "informational", _media_attr("duration_ms"),
              lambda v: f"{v / 60000:.1f} min" if v else "—"),
]

IMAGE_CRITERIA: list[Criterion] = [
    Criterion("resolution", "Pixelzahl (orientiert)", "higher_better", _resolution_extractor,
              lambda v: f"{v} px²" if v else "—"),
    Criterion("image_format", "Format", "informational", _media_attr("image_format"), lambda v: v or "—"),
    Criterion("has_alpha", "Transparenz", "prefer_true", _media_attr("has_alpha"), _bool_display),
    Criterion("is_animated", "Animiert", "informational", _media_attr("is_animated"), _bool_display),
    Criterion("exif_taken_at", "EXIF-Aufnahmedatum erhalten", "prefer_true",
              lambda e: e.media.exif_taken_at is not None if e.media else None, _bool_display),
]

AUDIO_CRITERIA: list[Criterion] = [
    Criterion("lossless", "Verlustfrei", "prefer_true", _media_attr("lossless"), _bool_display),
    Criterion("sample_rate_hz", "Abtastrate", "higher_better", _media_attr("sample_rate_hz"),
              lambda v: f"{v} Hz" if v else "—"),
    Criterion("audio_channels", "Kanäle", "higher_better", _media_attr("audio_channels"),
              lambda v: str(v) if v else "—"),
    Criterion("bit_depth", "Bittiefe", "higher_better", _media_attr("bit_depth"), lambda v: f"{v} bit" if v else "—"),
    Criterion("bitrate_bps", "Bitrate", "higher_better", _media_attr("bitrate_bps"),
              lambda v: f"{v / 1000:.0f} kbps" if v else "—",
              comparable_group_key=_audio_bitrate_group),
    Criterion("audio_codec", "Audio-Codec", "informational", _media_attr("audio_codec"), lambda v: v or "—"),
    Criterion("duration_ms", "Laufzeit", "informational", _media_attr("duration_ms"),
              lambda v: f"{v / 60000:.1f} min" if v else "—"),
]

CRITERIA: dict[Kind, list[Criterion]] = {
    "video": VIDEO_CRITERIA,
    "image": IMAGE_CRITERIA,
    "audio": AUDIO_CRITERIA,
}

PROFILES: dict[str, QualityProfile] = {
    "default": QualityProfile(
        id="default",
        label="Ohne Wertung (Standard)",
        description="Zeigt alle Rohwerte nebeneinander, ohne Vor-/Nachteile zu werten. Kein Gewinnerzwang.",
        scored=False,
    ),
    "technisch_maximal": QualityProfile(
        id="technisch_maximal",
        label="Maximale technische Ausstattung",
        description="Bevorzugt höhere Auflösung/Bildrate/Bitrate (nur je Codec)/Bittiefe/Kanalzahl/Sprachabdeckung sowie HDR.",
        scored=True,
        criteria_keys={
            "video": ["resolution", "fps", "bitrate_bps", "hdr_hint", "bit_depth", "audio_channels",
                      "audio_languages", "subtitle_languages"],
            "image": ["resolution", "has_alpha", "exif_taken_at"],
            "audio": ["sample_rate_hz", "audio_channels", "bit_depth", "bitrate_bps", "lossless"],
        },
    ),
    "speicher_sparen": QualityProfile(
        id="speicher_sparen",
        label="Speicher sparen",
        description="Bevorzugt die kleinere Datei, mit optionaler Mindestauflösung als Hinweis (keine Löschregel).",
        scored=True,
        criteria_keys={"video": ["resolution"], "image": ["resolution"], "audio": []},
        min_width=1280,
        min_height=720,
    ),
    "kompatible_wiedergabe": QualityProfile(
        id="kompatible_wiedergabe",
        label="Kompatible Wiedergabe",
        description="Bevorzugt breit unterstützte Codecs (H.264/AAC). Unübliche Codecs gelten als Hinweis, nicht als Mangel.",
        scored=True,
        criteria_keys={"video": ["video_codec", "audio_codec"], "image": [], "audio": ["audio_codec"]},
        preferred_values={
            "video_codec": ["h264", "avc", "avc1"],
            "audio_codec": ["aac", "mp3"],
        },
    ),
    "original_verlustfrei": QualityProfile(
        id="original_verlustfrei",
        label="Originaldatei/Verlustfreiheit",
        description=(
            "Bevorzugt verlustfreies Audio (FLAC/ALAC/PCM). Prüft nur die Containerebene, nicht die "
            "tatsächliche Quellqualität — ein verlustfrei codiertes File kann trotzdem aus einer "
            "verlustbehafteten Quelle stammen (FLAC ist kein Beweis für eine verlustfreie Quelle)."
        ),
        scored=True,
        criteria_keys={"video": [], "image": [], "audio": ["lossless"]},
    ),
}


# Kriterien, bei denen "prefer_value" statt higher/lower/prefer_true gilt
# (Mitgliedschaft in profile.preferred_values[key]).
_PREFER_VALUE_KEYS = {"video_codec", "audio_codec"}


def list_profiles() -> list[QualityProfile]:
    return list(PROFILES.values())


def _common_kind(entries: list[QualityEntry]) -> Kind | None:
    kinds = {e.media.kind for e in entries if e.media is not None}
    if len(kinds) == 1:
        return cast(Kind, next(iter(kinds)))
    return None


def _informational_verdicts(values: list[Any]) -> list[Verdict]:
    verdicts: list[Verdict] = ["nicht_vergleichbar"] * len(values)
    present = [i for i, v in enumerate(values) if v is not None]
    if len(present) >= 2 and len({values[i] for i in present}) == 1:
        for i in present:
            verdicts[i] = "gleich"
    else:
        for i in present:
            verdicts[i] = "hinweis"
    return verdicts


def _higher_lower_verdicts(
    criterion: Criterion, values: list[Any], entries: list[QualityEntry]
) -> list[Verdict]:
    verdicts: list[Verdict] = ["nicht_vergleichbar"] * len(values)
    groups: dict[Any, list[int]] = defaultdict(list)
    for i, v in enumerate(values):
        if v is None:
            continue
        gk = criterion.comparable_group_key(entries[i]) if criterion.comparable_group_key else "_all_"
        groups[gk].append(i)
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        group_values = [values[i] for i in idxs]
        best = max(group_values) if criterion.direction == "higher_better" else min(group_values)
        if len(set(group_values)) == 1:
            for i in idxs:
                verdicts[i] = "gleich"
        else:
            for i in idxs:
                verdicts[i] = "vorteil" if values[i] == best else "nachteil"
    return verdicts


def _prefer_true_verdicts(values: list[Any]) -> list[Verdict]:
    verdicts: list[Verdict] = ["nicht_vergleichbar"] * len(values)
    present = [i for i, v in enumerate(values) if v is not None]
    if len(present) < 2:
        return verdicts
    true_idxs = [i for i in present if values[i] is True]
    false_idxs = [i for i in present if values[i] is False]
    if true_idxs and false_idxs:
        for i in true_idxs:
            verdicts[i] = "vorteil"
        for i in false_idxs:
            verdicts[i] = "nachteil"
    else:
        for i in present:
            verdicts[i] = "gleich"
    return verdicts


def _prefer_value_verdicts(criterion: Criterion, values: list[Any], profile: QualityProfile) -> list[Verdict]:
    verdicts: list[Verdict] = ["nicht_vergleichbar"] * len(values)
    preferred = profile.preferred_values.get(criterion.key, [])
    for i, v in enumerate(values):
        if v is None:
            continue
        verdicts[i] = "vorteil" if v in preferred else "hinweis"
    return verdicts


def _min_resolution_results(profile: QualityProfile, entries: list[QualityEntry]) -> list[CriterionResult]:
    results: list[CriterionResult] = []
    for e in entries:
        m = e.media
        if m is None or not m.width or not m.height:
            results.append(CriterionResult("mindestauflösung", "Mindestauflösung", "nicht verfügbar",
                                            "nicht_vergleichbar"))
            continue
        ok = (profile.min_width is None or m.width >= profile.min_width) and (
            profile.min_height is None or m.height >= profile.min_height
        )
        results.append(
            CriterionResult(
                "mindestauflösung",
                "Mindestauflösung",
                f"{m.width}×{m.height} ({'erfüllt' if ok else 'unterschritten'}, "
                f"Mindestwert {profile.min_width}×{profile.min_height})",
                "vorteil" if ok else "hinweis",
            )
        )
    return results


def evaluate_profile(profile_id: str, entries: list[QualityEntry]) -> list[list[CriterionResult]]:
    """Wertet ein Behaltensprofil für eine Menge von Dateien aus.

    Gibt pro Eingabedatei (in derselben Reihenfolge wie `entries`) eine
    Liste von Kriterienergebnissen zurück. Es wird nie ein Gesamt-Score
    oder eine "beste Datei" berechnet.
    """
    if profile_id not in PROFILES:
        raise KeyError(f"Unbekanntes Behaltensprofil: {profile_id}")
    profile = PROFILES[profile_id]
    results: list[list[CriterionResult]] = [[] for _ in entries]

    kind = _common_kind(entries)
    if kind is None:
        return results
    criteria = CRITERIA.get(kind, [])

    for criterion in criteria:
        values = [criterion.extractor(e) for e in entries]
        apply_scoring = profile.scored and criterion.key in profile.criteria_keys.get(kind, [])
        if not apply_scoring:
            verdicts = _informational_verdicts(values)
        elif criterion.direction in ("higher_better", "lower_better"):
            verdicts = _higher_lower_verdicts(criterion, values, entries)
        elif criterion.direction == "prefer_true":
            verdicts = _prefer_true_verdicts(values)
        elif criterion.key in _PREFER_VALUE_KEYS:
            verdicts = _prefer_value_verdicts(criterion, values, profile)
        else:
            verdicts = _informational_verdicts(values)
        for i, (v, verdict) in enumerate(zip(values, verdicts)):
            results[i].append(
                CriterionResult(
                    criterion_key=criterion.key,
                    label=criterion.label,
                    value_display=criterion.display(v) if v is not None else "nicht verfügbar",
                    verdict=verdict,
                )
            )

    if profile.scored and (profile.min_width or profile.min_height) and kind in ("video", "image"):
        for i, r in enumerate(_min_resolution_results(profile, entries)):
            results[i].append(r)

    return results
