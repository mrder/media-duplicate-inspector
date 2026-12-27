import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { FileEntry, FilesPage as FilesPageData, RootInfo } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import { formatBytes, formatDateTime } from "../utils/format";

const PAGE_SIZE = 50;

type SortField = "name" | "size" | "last_seen";

export default function FilesPage() {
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
                <th>Hash</th>
                <th>Zustand</th>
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
                <td>Zuerst gesehen</td>
                <td>{formatDateTime(selected.first_seen_at)}</td>
              </tr>
              <tr>
                <td>Letzte Analyse</td>
                <td>{formatDateTime(selected.last_indexed_at)}</td>
              </tr>
            </tbody>
          </table>
          <p className="faint" style={{ marginTop: 8 }}>
            Technische und semantische Metadaten (Auflösung, Codec, Titel/IDs) folgen in Phase B.
          </p>
          <button className="btn btn-secondary btn-small" onClick={() => setSelected(null)}>
            Schließen
          </button>
        </div>
      )}
    </div>
  );
}
