import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { FileEntry, FilesPage as FilesPageData, MediaInfo, RootInfo, TmdbCandidate } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { formatBytes, formatDateTime, formatDuration } from "../utils/format";

const PAGE_SIZE = 50;

type SortField = "name" | "size" | "last_seen" | "duration" | "modified";

function mediaSummary(media: MediaInfo | null): string {
  if (!media) return "—";
  if (media.status === "error") return "Fehler";
  if (media.status === "unsupported") return "Nicht unterstützt";
  if (media.kind === "video") {
    const res = media.width && media.height ? `${media.width}×${media.height}` : "?";
    return `${res} · ${formatDuration(media.duration_ms)}`;
  }
  if (media.kind === "image") {
    return media.width && media.height ? `${media.width}×${media.height}` : "?";
  }
  if (media.kind === "audio") {
    return formatDuration(media.duration_ms);
  }
  return "—";
}

function TmdbPanel({
  file,
  media,
  canManage,
  onUpdated,
}: {
  file: FileEntry;
  media: MediaInfo;
  canManage: boolean;
  onUpdated: (patch: Partial<MediaInfo>) => void;
}) {
  const [query, setQuery] = useState(media.title_guess ?? "");
  const [year, setYear] = useState(media.year_guess ? String(media.year_guess) : "");
  const [results, setResults] = useState<TmdbCandidate[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function search() {
    setError(null);
    setBusy(true);
    setResults(null);
    try {
      const candidates = await api.get<TmdbCandidate[]>("/tmdb/search", {
        query,
        year: year ? Number(year) : undefined,
      });
      setResults(candidates);
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "TMDb-Suche fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  async function confirm(candidate: TmdbCandidate) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/tmdb/files/${file.id}/confirm`, {
        tmdb_id: candidate.tmdb_id,
        title: candidate.title,
        year: candidate.year,
      });
      onUpdated({
        tmdb_id: candidate.tmdb_id,
        tmdb_title: candidate.title,
        tmdb_year: candidate.year,
        tmdb_confirmed_at: new Date().toISOString(),
      });
      setResults(null);
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Bestätigen fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  async function clearMatch() {
    setBusy(true);
    setError(null);
    try {
      await api.delete(`/tmdb/files/${file.id}/match`);
      onUpdated({ tmdb_id: null, tmdb_title: null, tmdb_year: null, tmdb_confirmed_at: null });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Entfernen fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 12 }}>
      <p className="section-title">TMDb-Zuordnung</p>
      {media.tmdb_id ? (
        <p className="faint">
          {media.tmdb_title} {media.tmdb_year ? `(${media.tmdb_year})` : ""} · TMDb-ID {media.tmdb_id}
          {canManage && (
            <button className="btn btn-secondary btn-small" style={{ marginLeft: 10 }} disabled={busy} onClick={() => void clearMatch()}>
              Entfernen
            </button>
          )}
        </p>
      ) : (
        <p className="faint">Keine TMDb-Zuordnung — immer manuell bestätigt, nie automatisch zugewiesen.</p>
      )}
      {canManage && !media.tmdb_id && (
        <div>
          {error && <div className="error-banner">{error}</div>}
          <div className="toolbar">
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="tmdb-query">Titel</label>
              <input id="tmdb-query" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="tmdb-year">Jahr (optional)</label>
              <input id="tmdb-year" type="number" value={year} onChange={(e) => setYear(e.target.value)} style={{ width: 90 }} />
            </div>
            <button className="btn btn-secondary btn-small" disabled={busy || !query} onClick={() => void search()}>
              {busy ? "Suche…" : "TMDb durchsuchen"}
            </button>
          </div>
          {results && results.length === 0 && <p className="faint">Keine Treffer.</p>}
          {results && results.length > 0 && (
            <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
              {results.map((c) => (
                <li key={c.tmdb_id} className="faint" style={{ marginBottom: 4 }}>
                  {c.title} {c.year ? `(${c.year})` : ""}
                  <button className="btn btn-secondary btn-small" style={{ marginLeft: 10 }} disabled={busy} onClick={() => void confirm(c)}>
                    Bestätigen
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export default function FilesPage() {
  const { user } = useAuth();
  const canManage = user?.role === "admin";
  const [rootId, setRootId] = useState("");
  const [mediaType, setMediaType] = useState("");
  const [search, setSearch] = useState("");
  const [state, setState] = useState("");
  const [sort, setSort] = useState<SortField>("name");
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<FileEntry | null>(null);

  const rootsQuery = useQuery({ queryKey: ["roots"], queryFn: () => api.get<RootInfo[]>("/roots") });

  const filesQuery = useQuery({
    queryKey: ["files", rootId, mediaType, search, state, sort, sortDirection, offset],
    queryFn: () =>
      api.get<FilesPageData>("/files", {
        root_id: rootId || undefined,
        media_type: mediaType || undefined,
        search: search || undefined,
        state: state || undefined,
        sort,
        sort_direction: sortDirection,
        limit: PAGE_SIZE,
        offset,
      }),
  });

  function changeSort(field: SortField) {
    if (sort === field) {
      setSortDirection((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSort(field);
      setSortDirection("asc");
    }
    setOffset(0);
  }

  const page = filesQuery.data?.page;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Dateien</h1>
          <p>Serverseitig paginierter Dateiindex mit Suche, Filtern und Sortierung über die echte API.</p>
        </div>
      </div>

      <div className="toolbar">
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="f-search">Suche (Pfad/Erweiterung)</label>
          <input
            id="f-search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            placeholder="z. B. interstellar"
          />
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="f-root">Root</label>
          <select
            id="f-root"
            value={rootId}
            onChange={(e) => {
              setRootId(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Alle</option>
            {rootsQuery.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="f-type">Medienart</label>
          <select
            id="f-type"
            value={mediaType}
            onChange={(e) => {
              setMediaType(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Alle</option>
            <option value="video">Video</option>
            <option value="image">Bild</option>
            <option value="audio">Audio</option>
            <option value="other">Sonstige</option>
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="f-state">Zustand</label>
          <select
            id="f-state"
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Alle</option>
            <option value="active">Aktiv</option>
            <option value="missing">Fehlt</option>
            <option value="quarantined">In Quarantäne</option>
          </select>
        </div>
      </div>

      {filesQuery.error && <ErrorBanner error={filesQuery.error} />}
      {filesQuery.isLoading && <LoadingState />}

      {filesQuery.data && filesQuery.data.items.length === 0 && (
        <EmptyState>Keine Dateien gefunden. Passe die Filter an oder starte zuerst einen Scan.</EmptyState>
      )}

      {filesQuery.data && filesQuery.data.items.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th onClick={() => changeSort("name")} style={{ cursor: "pointer" }}>
                  Pfad {sort === "name" ? (sortDirection === "asc" ? "▲" : "▼") : ""}
                </th>
                <th>Root</th>
                <th>Typ</th>
                <th onClick={() => changeSort("size")} className="num" style={{ cursor: "pointer" }}>
                  Größe {sort === "size" ? (sortDirection === "asc" ? "▲" : "▼") : ""}
                </th>
                <th onClick={() => changeSort("duration")} style={{ cursor: "pointer" }}>
                  Auflösung/Dauer {sort === "duration" ? (sortDirection === "asc" ? "▲" : "▼") : ""}
                </th>
                <th>Hash</th>
                <th>Zustand</th>
                <th onClick={() => changeSort("modified")} style={{ cursor: "pointer" }}>
                  Geändert am {sort === "modified" ? (sortDirection === "asc" ? "▲" : "▼") : ""}
                </th>
                <th onClick={() => changeSort("last_seen")} style={{ cursor: "pointer" }}>
                  Zuletzt gesehen {sort === "last_seen" ? (sortDirection === "asc" ? "▲" : "▼") : ""}
                </th>
              </tr>
            </thead>
            <tbody>
              {filesQuery.data.items.map((f) => (
                <tr key={f.id} onClick={() => setSelected(f)} style={{ cursor: "pointer" }}>
                  <td className="path" title={f.relative_path}>
                    {f.relative_path}
                  </td>
                  <td>{f.root_label}</td>
                  <td>{f.media_type}</td>
                  <td className="num">{f.is_empty ? "0 B (leer)" : formatBytes(f.size_bytes)}</td>
                  <td>{mediaSummary(f.media)}</td>
                  <td>
                    {f.full_hash ? (
                      <span className="badge ok">Vollhash</span>
                    ) : f.partial_hash ? (
                      <span className="badge warn">Teilhash</span>
                    ) : (
                      <span className="badge">Nicht analysiert</span>
                    )}
                    {f.has_hardlink_sibling && <span className="badge accent" style={{ marginLeft: 4 }}>Hardlink</span>}
                  </td>
                  <td>
                    <StatusBadge status={f.state} />
                  </td>
                  <td>{formatDateTime(f.modified_at)}</td>
                  <td>{formatDateTime(f.last_seen_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {page && page.total > PAGE_SIZE && (
        <div className="toolbar" style={{ marginTop: 12 }}>
          <button className="btn btn-secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
            Zurück
          </button>
          <span className="muted">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} von {page.total}
          </span>
          <button className="btn btn-secondary" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>
            Weiter
          </button>
        </div>
      )}

      {selected && (
        <div className="card" style={{ marginTop: 16 }}>
          <p className="section-title">Dateidetails</p>
          <p className="path">{selected.relative_path}</p>
          <table className="data-table">
            <tbody>
              <tr>
                <td>Root</td>
                <td>{selected.root_label}</td>
              </tr>
              <tr>
                <td>Größe</td>
                <td>{formatBytes(selected.size_bytes)}</td>
              </tr>
              <tr>
                <td>Vollhash (SHA-256)</td>
                <td className="path">{selected.full_hash ?? "Noch nicht berechnet"}</td>
              </tr>
              <tr>
                <td>Teilhash</td>
                <td className="path">{selected.partial_hash ?? "—"}</td>
              </tr>
              <tr>
                <td>Zustand</td>
                <td>
                  <StatusBadge status={selected.state} />
                </td>
              </tr>
              <tr>
                <td>Geändert am</td>
                <td>{formatDateTime(selected.modified_at)}</td>
              </tr>
              <tr>
                <td>Zuerst gesehen</td>
                <td>{formatDateTime(selected.first_seen_at)}</td>
              </tr>
              <tr>
                <td>Letzte Analyse</td>
                <td>{formatDateTime(selected.last_indexed_at)}</td>
              </tr>
            </tbody>
          </table>
          <p className="section-title" style={{ marginTop: 16 }}>
            Technische Metadaten
          </p>
          {!selected.media && <p className="faint">Nicht analysiert (Scan-Profil ohne Metadatenstufe oder noch nicht gelaufen).</p>}
          {selected.media?.status === "error" && (
            <p className="faint">Fehler bei der Analyse: {selected.media.error_message ?? "unbekannt"}</p>
          )}
          {selected.media?.status === "unsupported" && (
            <p className="faint">Nicht auswertbar: {selected.media.error_message ?? "Format nicht erkannt"}</p>
          )}
          {selected.media?.status === "ok" && (
            <table className="data-table">
              <tbody>
                {selected.media.kind === "video" && (
                  <>
                    <tr>
                      <td>Auflösung</td>
                      <td>{selected.media.width && selected.media.height ? `${selected.media.width}×${selected.media.height}` : "—"}</td>
                    </tr>
                    <tr>
                      <td>Dauer</td>
                      <td>{formatDuration(selected.media.duration_ms)}</td>
                    </tr>
                    <tr>
                      <td>Bildrate</td>
                      <td>{selected.media.fps_num && selected.media.fps_den ? (selected.media.fps_num / selected.media.fps_den).toFixed(2) + " fps" : "—"}</td>
                    </tr>
                    <tr>
                      <td>Video-Codec</td>
                      <td>{selected.media.video_codec ?? "—"} {selected.media.hdr_hint ? `(${selected.media.hdr_hint.toUpperCase()})` : ""}</td>
                    </tr>
                    <tr>
                      <td>Audio-Codec</td>
                      <td>
                        {selected.media.audio_codec ?? "—"}
                        {selected.media.audio_channels ? ` · ${selected.media.audio_channels} Kanäle` : ""}
                        {selected.media.audio_languages.length > 0 ? ` · ${selected.media.audio_languages.join(", ")}` : ""}
                      </td>
                    </tr>
                    <tr>
                      <td>Bitrate</td>
                      <td>{selected.media.bitrate_bps ? `${Math.round(selected.media.bitrate_bps / 1000)} kbit/s` : "—"}</td>
                    </tr>
                    <tr>
                      <td>Container</td>
                      <td>{selected.media.container ?? "—"}</td>
                    </tr>
                    {selected.media.title_guess && (
                      <tr>
                        <td>Titel (erkannt)</td>
                        <td>
                          {selected.media.title_guess}
                          {selected.media.year_guess ? ` (${selected.media.year_guess})` : ""}
                          <span className="faint" style={{ marginLeft: 6 }}>
                            — {selected.media.title_guess_source === "parent_folder" ? "aus Ordnername" : "aus Dateiname"},
                            unbestätigt
                          </span>
                        </td>
                      </tr>
                    )}
                    {selected.media.edition_raw && (
                      <tr>
                        <td>Edition (Hinweis)</td>
                        <td>{selected.media.edition_raw}</td>
                      </tr>
                    )}
                    {selected.media.season !== null && selected.media.episode !== null && (
                      <tr>
                        <td>Staffel/Episode</td>
                        <td>
                          S{String(selected.media.season).padStart(2, "0")}E{String(selected.media.episode).padStart(2, "0")}
                          {selected.media.is_special ? " (Special)" : ""}
                        </td>
                      </tr>
                    )}
                  </>
                )}
                {selected.media.kind === "image" && (
                  <>
                    <tr>
                      <td>Abmessungen</td>
                      <td>{selected.media.width && selected.media.height ? `${selected.media.width}×${selected.media.height}` : "—"}</td>
                    </tr>
                    <tr>
                      <td>Format</td>
                      <td>{selected.media.image_format ?? "—"}</td>
                    </tr>
                    <tr>
                      <td>Transparenz</td>
                      <td>{selected.media.has_alpha ? "Ja" : "Nein"}</td>
                    </tr>
                    <tr>
                      <td>Animiert</td>
                      <td>{selected.media.is_animated ? "Ja" : "Nein"}</td>
                    </tr>
                    <tr>
                      <td>Aufnahmedatum (EXIF)</td>
                      <td>{selected.media.exif_taken_at ? formatDateTime(selected.media.exif_taken_at) : "Nicht vorhanden"}</td>
                    </tr>
                  </>
                )}
                {selected.media.kind === "audio" && (
                  <>
                    <tr>
                      <td>Dauer</td>
                      <td>{formatDuration(selected.media.duration_ms)}</td>
                    </tr>
                    <tr>
                      <td>Codec</td>
                      <td>{selected.media.audio_codec ?? "—"}</td>
                    </tr>
                    <tr>
                      <td>Abtastrate</td>
                      <td>{selected.media.sample_rate_hz ? `${selected.media.sample_rate_hz} Hz` : "—"}</td>
                    </tr>
                    <tr>
                      <td>Kanäle</td>
                      <td>{selected.media.audio_channels ?? "—"}</td>
                    </tr>
                    <tr>
                      <td>Bitrate</td>
                      <td>{selected.media.bitrate_bps ? `${Math.round(selected.media.bitrate_bps / 1000)} kbit/s` : "—"}</td>
                    </tr>
                    <tr>
                      <td>Verlustfrei</td>
                      <td>{selected.media.lossless === null ? "Unbekannt" : selected.media.lossless ? "Ja" : "Nein"}</td>
                    </tr>
                  </>
                )}
              </tbody>
            </table>
          )}
          {selected.media?.status === "ok" && selected.media.kind === "video" && (
            <TmdbPanel
              file={selected}
              media={selected.media}
              canManage={canManage}
              onUpdated={(patch) =>
                setSelected((cur) => (cur && cur.media ? { ...cur, media: { ...cur.media, ...patch } } : cur))
              }
            />
          )}
          <p className="faint" style={{ marginTop: 8 }}>
            Namensbasierte Ähnlichkeit, Qualitätsbewertung und erweiterte Vergleichsmatrix folgen in einer späteren Phase-B-Stufe.
          </p>
          <button className="btn btn-secondary btn-small" onClick={() => setSelected(null)}>
            Schließen
          </button>
        </div>
      )}
    </div>
  );
}
