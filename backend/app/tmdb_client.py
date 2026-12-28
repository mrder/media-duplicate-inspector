"""Optionaler, rein lesender TMDb-Client (siehe AGENTS.md Abschnitt 2: externe
Dienste standardmäßig aus, API-Keys nur serverseitig, nur GET, Host-Allowlist,
begrenzte Timeouts, keine Weiterleitung an andere Hosts). Keine Posts/Deletes,
keine Bilder/Poster werden geladen — nur Text-Metadaten (ID/Titel/Jahr), um
den Funktionsumfang in V1 bewusst klein zu halten (siehe PROJEKTSTATUS.md).
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

TMDB_HOST = "https://api.themoviedb.org"
_SEARCH_PATH = "/3/search/movie"
_TIMEOUT_SECONDS = 8.0


class TmdbError(Exception):
    """Für den Nutzer sichtbarer Fehler (AGENTS.md: Fehler sichtbar melden, nicht verschlucken)."""


@dataclass
class TmdbCandidate:
    tmdb_id: int
    title: str
    year: int | None
    overview: str | None


def search_movies(api_key: str, query: str, year: int | None = None, timeout_s: float = _TIMEOUT_SECONDS) -> list[TmdbCandidate]:
    """Durchsucht TMDb nach Filmtiteln. Reine GET-Anfrage an einen festen Host,
    keine Weiterleitungen, begrenzter Timeout. Wirft TmdbError bei ungültigem
    Schlüssel, Netzwerkfehler oder unerwarteter Antwort — nie stillschweigend
    leer zurückgeben, damit der Fehler für den Nutzer sichtbar bleibt."""
    params: dict[str, str | int] = {"query": query, "include_adult": "false"}
    if year is not None:
        params["year"] = year
    try:
        resp = httpx.get(
            f"{TMDB_HOST}{_SEARCH_PATH}",
            params=params,
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            timeout=timeout_s,
            follow_redirects=False,
        )
    except httpx.TimeoutException as exc:
        raise TmdbError("TMDb hat nicht rechtzeitig geantwortet (Timeout).") from exc
    except httpx.HTTPError as exc:
        raise TmdbError(f"TMDb nicht erreichbar: {exc}") from exc

    if resp.status_code == 401:
        raise TmdbError("TMDb-API-Schlüssel ungültig oder abgelehnt.")
    if resp.status_code == 429:
        raise TmdbError("TMDb-Rate-Limit erreicht — bitte später erneut versuchen.")
    if resp.status_code != 200:
        raise TmdbError(f"TMDb antwortete mit Status {resp.status_code}.")

    try:
        data = resp.json()
        results = data["results"]
    except (ValueError, KeyError, TypeError) as exc:
        raise TmdbError("TMDb-Antwort hatte ein unerwartetes Format.") from exc

    candidates: list[TmdbCandidate] = []
    for item in results[:20]:
        if not isinstance(item, dict) or "id" not in item or "title" not in item:
            continue
        release_date = item.get("release_date") or ""
        year_val: int | None = None
        if len(release_date) >= 4 and release_date[:4].isdigit():
            year_val = int(release_date[:4])
        overview = item.get("overview")
        candidates.append(
            TmdbCandidate(
                tmdb_id=int(item["id"]),
                title=str(item["title"]),
                year=year_val,
                overview=(str(overview)[:500] if overview else None),
            )
        )
    return candidates
