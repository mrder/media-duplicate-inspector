"""Titel-/Jahr-/Edition-/Episodenerkennung aus Dateinamen (Phase B, Slice 2).

Reine, deterministische Heuristik ohne externe Dienste (docs/02 Stufe 1).
Rohname bleibt immer erhalten; nichts wird "erfunden" — nur strukturell
klar erkennbare Segmente (Klammern, Endsegmente, bekannte Release-Tokens)
werden interpretiert. Siehe docs/02 §2 Stufe 1 für die genaue Spezifikation.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

ALGORITHM_VERSION = "title-v3"

_SEPARATORS_RE = re.compile(r"[._\-()\[\]{}]+")
_WHITESPACE_RE = re.compile(r"\s+")

# Kamera-/Messenger-Autonamen (WhatsApp "VID-20220910-WA0000", Android
# "VID_20220910_193012"/"PXL_...", diverse Kamerapräfixe, Screenrecorder):
# reine Zeichenkettenähnlichkeit zwischen zwei solcher Namen ist bedeutungslos,
# da sie nur aus Gerätepräfix + Datum/Zähler bestehen und rein zufällig
# ähnlich aussehen (bestätigt an echten Daten: Tausende Namens-"Treffer"
# zwischen völlig unabhängigen WhatsApp-Videos). Nur Tokens, die ENTWEDER
# reine Ziffern ENTWEDER ein bekanntes Gerätepräfix(+Ziffern) sind, UND bei
# denen mindestens ein Gerätepräfix-Token vorkommt, gelten als Autoname -
# ein echter Titel mit eingestreuten Zahlen (z. B. "Spider Man 2") hat immer
# mindestens ein "echtes" Wort-Token und bleibt unberührt.
_CAPTURE_PREFIX_RE = re.compile(
    r"^(vid|img|mov|mvi|pxl|dsc|dscn|dscf|wa|mvimg|gopro|gp|dji|"
    r"screenrecording|screenrecord|screen|recording|rec|clip|snap|snapchat|video|insta360)(\d+)?$"
)

_SEASON_EPISODE_RE = re.compile(r"\bS(\d{1,2})E(\d{1,3})(?:E(\d{1,3}))?\b", re.IGNORECASE)
_SEASON_EPISODE_X_RE = re.compile(r"\b(\d{1,2})[x×](\d{1,3})\b", re.IGNORECASE)
_SPECIAL_RE = re.compile(r"\bspecial\b", re.IGNORECASE)

_YEAR_RE = re.compile(r"(?<!\d)(1[89]\d{2}|20\d{2})(?!\d)")
_BRACKET_YEAR_RE = re.compile(r"[\(\[](1[89]\d{2}|20\d{2})[\)\]]")

# Release-Marker, die nur aus einem erkennbaren Endsegment entfernt werden,
# nie aus der Mitte eines Titels (docs/02: "keine beliebigen Zahlen, Roman
# Numerals, Fortsetzungen, Titelwörter oder Editionsmarker abschneiden").
_RELEASE_TOKENS = {
    "480p", "576p", "720p", "1080p", "1440p", "2160p", "4k", "8k",
    "bluray", "blu-ray", "bdrip", "brrip", "webdl", "web-dl", "webrip", "web",
    "hdtv", "dvdrip", "dvd", "remux", "hdrip", "hdr", "hdr10", "dv", "sdr",
    "x264", "x265", "h264", "h265", "hevc", "avc", "av1", "xvid", "divx",
    "dts", "dts-hd", "ac3", "eac3", "aac", "truehd", "atmos", "flac",
    "dl", "dual", "multi", "german", "deutsch", "english", "subbed", "dubbed",
    "ger", "eng", "nf", "amzn", "dsnp", "proper", "repack", "internal", "retail",
}

# Edition-Hinweise: separat gespeichert, nicht als Rauschen entfernt
# (docs/02: "Extrahierte Edition ... als zunächst unbestätigt getrennt
# speichern").
_EDITION_PHRASES = [
    "extended cut", "director's cut", "directors cut", "theatrical cut",
    "theatrical version", "special edition", "ultimate edition",
    "collector's edition", "collectors edition", "remastered",
    "extended", "uncut", "unrated", "anniversary edition", "final cut",
]


@dataclass
class ParsedTitle:
    raw: str
    title_guess: str | None
    title_guess_source: str  # filename|parent_folder
    year_guess: int | None
    year_confident: bool
    edition_raw: str | None
    season: int | None
    episode: int | None
    episode_is_absolute: bool
    is_special: bool
    conflicting_years: list[int] = field(default_factory=list)


def normalize_title(raw: str) -> str:
    """NFKC + casefold + Trennzeichen vereinheitlichen (docs/02 Stufe 1)."""
    text = unicodedata.normalize("NFKC", raw)
    text = _SEPARATORS_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text.casefold()


def _extract_season_episode(tokens_text: str) -> tuple[int | None, int | None, bool, bool]:
    m = _SEASON_EPISODE_RE.search(tokens_text)
    if m:
        season = int(m.group(1))
        episode = int(m.group(2))
        is_special = bool(_SPECIAL_RE.search(tokens_text))
        return season, episode, False, is_special
    m = _SEASON_EPISODE_X_RE.search(tokens_text)
    if m:
        season = int(m.group(1))
        episode = int(m.group(2))
        is_special = bool(_SPECIAL_RE.search(tokens_text))
        return season, episode, False, is_special
    return None, None, False, bool(_SPECIAL_RE.search(tokens_text))


def _looks_like_capture_dump(tokens: list[str]) -> bool:
    """True, wenn alle Tokens Ziffern oder bekannte Kamera-/Messenger-
    Gerätepräfixe sind UND (mindestens ein Gerätepräfix-Token dabei ist ODER
    mindestens eine Ziffernfolge lang genug ist, um eindeutig ein Zeitstempel/
    Zähler statt eine plausible Jahreszahl zu sein).

    Manche Kameras benennen Dateien ganz ohne Geräte-Präfix, rein nach
    Datum/Uhrzeit (z. B. "20131206_230416.mp4" = 6.12.2013, 23:04:16 Uhr,
    bestätigt an echten Nutzerdaten: zwei völlig unabhängige Videos vom
    selben Tag wurden sonst als 80 % namensähnlich gemeldet). Die Schwelle
    ab 5 Ziffern trennt das sicher von einer kurzen, potenziell echten
    Jahreszahl im Titel (max. 4 Ziffern, z. B. Dateiname "1917.2019...",
    siehe test_ambiguous_numeric_title_does_not_guess_wrong_year) — ein
    Titel-Token mit 5+ Ziffern am Stück ist praktisch nie ein echter Titel."""
    if len(tokens) < 2:
        return False
    has_prefix_token = False
    has_long_digit_token = False
    for t in tokens:
        if t.isdigit():
            if len(t) >= 5:
                has_long_digit_token = True
            continue
        if _CAPTURE_PREFIX_RE.match(t):
            has_prefix_token = True
            continue
        return False
    return has_prefix_token or has_long_digit_token


def _extract_edition(normalized: str) -> str | None:
    for phrase in _EDITION_PHRASES:
        if phrase in normalized:
            return phrase
    return None


def _extract_year(stem: str, normalized: str) -> tuple[int | None, bool, list[int]]:
    bracket_match = _BRACKET_YEAR_RE.search(stem)
    if bracket_match:
        return int(bracket_match.group(1)), True, []

    candidates = [int(y) for y in _YEAR_RE.findall(normalized)]
    if not candidates:
        return None, False, []
    if len(candidates) > 1:
        # Mehrere Jahreszahlen (z. B. Titel "1917" + echtes Release-Jahr):
        # als nicht eindeutig behandeln, aber Kandidaten für Konfliktprüfung
        # festhalten (docs/02: "Jahr mit Vorsicht ... erkennen").
        return None, False, candidates

    year = candidates[0]
    tokens = normalized.split()
    # Steht die Jahreszahl als erstes Token (und ist damit potenziell Teil
    # des Titels selbst, z. B. "1917" oder "2001"), nur werten, wenn noch
    # weitere Tokens danach folgen, die nach einer Release-Angabe aussehen.
    if tokens and tokens[0] == str(year):
        rest = tokens[1:]
        if not rest or not any(t in _RELEASE_TOKENS for t in rest):
            return None, False, [year]
    return year, False, []


def _strip_trailing_release_segment(tokens: list[str]) -> list[str]:
    """Entfernt bekannte Release-Tokens vom Ende her, nie beliebige
    Titelwörter (docs/02: "keine beliebigen ... Titelwörter ... abschneiden").
    Eine abschließende unbekannte Gruppenkennung (z. B. "-GROUP") wird nur
    entfernt, wenn sie unmittelbar auf einen erkannten Release-Token folgt —
    also klar Teil eines Release-Segments ist, nie wenn sie direkt auf den
    Titel folgt."""
    toks = list(tokens)
    if len(toks) >= 2 and toks[-1] not in _RELEASE_TOKENS and toks[-2] in _RELEASE_TOKENS:
        toks = toks[:-1]
    end = len(toks)
    while end > 0 and toks[end - 1] in _RELEASE_TOKENS:
        end -= 1
    return toks[:end] if end > 0 else toks


def parse_filename(filename: str, parent_folder: str | None = None) -> ParsedTitle:
    stem = filename
    for ext in (
        ".mkv", ".mp4", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".webm", ".ts",
        ".mp3", ".flac", ".m4a", ".wav", ".ogg", ".aac", ".wma", ".opus",
    ):
        if stem.lower().endswith(ext):
            stem = stem[: -len(ext)]
            break

    normalized = normalize_title(stem)
    season, episode, episode_is_absolute, is_special = _extract_season_episode(normalized)
    edition_raw = _extract_edition(normalized)
    year_guess, year_confident, conflicting_years = _extract_year(stem, normalized)

    tokens = normalized.split()
    # Episode-/Jahr-Marker und alles danach als Release-Segment behandeln.
    cut_at = len(tokens)
    if season is not None:
        for i, t in enumerate(tokens):
            if re.match(r"^s\d{1,2}e\d{1,3}", t) or re.match(r"^\d{1,2}[x×]\d{1,3}$", t):
                cut_at = i
                break
    title_tokens = tokens[:cut_at]
    if year_guess is not None:
        # Jahr wurde strukturiert erkannt (Klammer oder eindeutiges loses
        # Token) -> aus dem Titelsegment entfernen, da bereits als eigenes
        # Feld gespeichert.
        filtered = [t for t in title_tokens if t != str(year_guess)]
        title_tokens = filtered or title_tokens
    for phrase in _EDITION_PHRASES:
        if phrase in " ".join(title_tokens):
            title_tokens = " ".join(title_tokens).replace(phrase, "").split()

    title_tokens = _strip_trailing_release_segment(title_tokens)
    is_capture_dump = _looks_like_capture_dump(title_tokens)
    title_guess = None if is_capture_dump else (" ".join(title_tokens).strip() or None)
    source = "filename"

    # Kein Fallback auf den Ordnernamen für Autonamen: der Ordner (z. B.
    # "WhatsApp Video") ist für alle Dateien darin identisch und würde das
    # Problem nur verschieben (alle Dateien bekämen denselben "Titel").
    if not is_capture_dump and (not title_guess or len(title_guess) < 2) and parent_folder:
        fallback = normalize_title(parent_folder)
        if fallback:
            title_guess = fallback
            source = "parent_folder"

    return ParsedTitle(
        raw=filename,
        title_guess=title_guess,
        title_guess_source=source,
        year_guess=year_guess,
        year_confident=year_confident,
        edition_raw=edition_raw,
        season=season,
        episode=episode,
        episode_is_absolute=episode_is_absolute,
        is_special=is_special,
        conflicting_years=conflicting_years,
    )
