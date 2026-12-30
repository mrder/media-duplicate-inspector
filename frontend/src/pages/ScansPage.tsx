import { Fragment, useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type {
  BrowseResult,
  CleanupStatus,
  DiscoveredRoot,
  Job,
  JobProgress,
  RootContentTypeHint,
  RootInfo,
  ScanErrorEntry,
  Schedule,
} from "../api/types";
import { ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { formatBytes, formatDateTime } from "../utils/format";

function DiscoveredRootsCard({ onCreated }: { onCreated: () => void }) {
  const query = useQuery({
    queryKey: ["roots-discover"],
    queryFn: () => api.get<DiscoveredRoot[]>("/roots/discover"),
  });
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function activate(d: DiscoveredRoot) {
    setError(null);
    setBusyPath(d.container_path);
    try {
      await api.post("/roots", { label: d.name, container_path: d.container_path, enabled: true });
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Root konnte nicht angelegt werden.");
    } finally {
      setBusyPath(null);
    }
  }

  if (query.isLoading) return <LoadingState />;
  const discovered = query.data ?? [];
  if (discovered.length === 0) {
    return <p className="muted">Keine neuen Verzeichnisse unterhalb von /scan gefunden. Pfade werden über die Docker-Mounts (ENV/Volumes) bereitgestellt.</p>;
  }

  return (
    <div>
      <p className="faint" style={{ marginTop: 0 }}>
        Unterhalb von /scan gemountete Verzeichnisse, die noch keine Root sind. Mit "Aktivieren" sofort als
        Scan-Wurzel freigeben — Pfad muss nicht nochmal eingetippt werden.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th>Verzeichnis</th>
              <th>Pfad</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {discovered.map((d) => (
              <tr key={d.container_path}>
                <td>{d.name}</td>
                <td className="path" title={d.container_path}>
                  {d.container_path}
                </td>
                <td>
                  <StatusBadge status={d.validation_status} />
                  {d.validation_message && <div className="faint" style={{ marginTop: 2 }}>{d.validation_message}</div>}
                </td>
                <td>
                  <button
                    className="btn btn-small"
                    disabled={busyPath === d.container_path || d.validation_status === "error"}
                    onClick={() => void activate(d)}
                  >
                    {busyPath === d.container_path ? "Wird aktiviert…" : "Aktivieren"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DirectoryBrowser({
  onPick,
  onClose,
}: {
  onPick: (containerPath: string, name: string) => void;
  onClose: () => void;
}) {
  const [relativePath, setRelativePath] = useState("");
  const query = useQuery({
    queryKey: ["roots-browse", relativePath],
    queryFn: () => api.get<BrowseResult>("/roots/browse", { relative_path: relativePath }),
  });

  function enter(name: string) {
    setRelativePath((cur) => (cur ? `${cur}/${name}` : name));
  }
  function up() {
    setRelativePath((cur) => {
      const parts = cur.split("/").filter(Boolean);
      parts.pop();
      return parts.join("/");
    });
  }

  const data = query.data;
  const currentName = relativePath.split("/").filter(Boolean).pop() ?? "";

  return (
    <div className="card" style={{ marginTop: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
        <p className="section-title" style={{ margin: 0 }}>
          Verzeichnis auswählen
        </p>
        <button className="btn btn-secondary btn-small" onClick={onClose}>
          Schließen
        </button>
      </div>
      {query.error && <ErrorBanner error={query.error} />}
      {query.isLoading && <LoadingState />}
      {data && (
        <>
          <p className="path" style={{ marginBottom: 8 }} title={data.container_path}>
            {data.container_path}
            {data.already_root && (
              <span className="badge warn" style={{ marginLeft: 8 }}>
                bereits Root "{data.already_root_label}"
              </span>
            )}
          </p>
          <div className="chip-group" style={{ marginBottom: 10 }}>
            <button className="btn btn-secondary btn-small" disabled={data.is_scan_base} onClick={up}>
              ↑ Eine Ebene hoch
            </button>
            <button
              className="btn btn-small"
              disabled={data.is_scan_base || data.already_root}
              title={
                data.is_scan_base
                  ? "Der gesamte Scan-Basisordner kann nicht als Root gewählt werden — einen Unterordner wählen."
                  : data.already_root
                    ? "Dieser Ordner ist bereits eine Root."
                    : undefined
              }
              onClick={() => onPick(data.container_path, currentName)}
            >
              Diesen Ordner auswählen
            </button>
          </div>
          {data.entries.length === 0 ? (
            <p className="muted">Keine weiteren Unterordner.</p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: 0, listStyle: "none" }}>
              {data.entries.map((e) => (
                <li key={e.name} style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 0" }}>
                  <button className="btn btn-secondary btn-small" onClick={() => enter(e.name)}>
                    📁 {e.name}
                  </button>
                  {e.already_root && (
                    <span className="badge" style={{ fontSize: 12 }}>
                      bereits Root "{e.already_root_label}"
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

function NewRootForm({ onCreated }: { onCreated: () => void }) {
  const [label, setLabel] = useState("");
  const [containerPath, setContainerPath] = useState("/scan/");
  const [hostHint, setHostHint] = useState("");
  const [hostHintTouched, setHostHintTouched] = useState(false);
  const [enabled, setEnabled] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.post("/roots", {
        label,
        container_path: containerPath,
        host_display_hint: hostHint.trim() || null,
        enabled,
      });
      setLabel("");
      setContainerPath("/scan/");
      setHostHint("");
      setHostHintTouched(false);
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Root konnte nicht angelegt werden.");
    } finally {
      setBusy(false);
    }
  }

  // Die App sieht nur den Container-Pfad (/scan/...) — welcher echte Pfad auf
  // dem Unraid-Host (z. B. /mnt/user/Filme) dahinter gemountet ist, legt das
  // Docker-/Unraid-Template fest und ist der App nicht bekannt/prüfbar (siehe
  // docs/09). Dieser Vorschlag ist nur eine Orientierungshilfe nach der in
  // docs/03 genannten Namenskonvention — der Nutzer muss ihn bestätigen/
  // korrigieren, nichts wird automatisch übernommen.
  function suggestHostHint(path: string): string {
    // Nur bei einem echten POSIX "/scan/<name>..."-Pfad (Produktion/Docker)
    // einen Vorschlag wagen — bei einem anders aufgebauten container_path
    // (z. B. einem Windows-Pfad in einer lokalen Entwicklungsumgebung) lieber
    // gar keinen Vorschlag zeigen als einen irreführenden.
    const match = /^\/scan\/([^/]+)/.exec(path);
    return match ? `/mnt/user/${match[1]}` : "";
  }

  function pickFromBrowser(path: string, name: string) {
    setContainerPath(path);
    if (!label) setLabel(name);
    if (!hostHintTouched) setHostHint(suggestHostHint(path));
    setBrowserOpen(false);
  }

  return (
    <form onSubmit={onSubmit}>
      {error && <div className="error-banner">{error}</div>}
      <div className="field">
        <label htmlFor="root-label">Bezeichnung</label>
        <input id="root-label" value={label} onChange={(e) => setLabel(e.target.value)} required style={{ width: "100%" }} />
      </div>
      <div className="field">
        <label htmlFor="root-path">Container-Pfad (unterhalb von /scan, read-only gemountet)</label>
        <div style={{ display: "flex", gap: 8 }}>
          <input
            id="root-path"
            value={containerPath}
            onChange={(e) => {
              setContainerPath(e.target.value);
              if (!hostHintTouched) setHostHint(suggestHostHint(e.target.value));
            }}
            required
            style={{ flex: 1 }}
          />
          <button type="button" className="btn btn-secondary" onClick={() => setBrowserOpen((v) => !v)}>
            {browserOpen ? "Browser schließen" : "Durchsuchen…"}
          </button>
        </div>
      </div>
      {browserOpen && <DirectoryBrowser onPick={pickFromBrowser} onClose={() => setBrowserOpen(false)} />}
      <div className="field">
        <label htmlFor="root-host-hint">Echter Pfad auf dem Host (nur Hinweistext, nicht geprüft)</label>
        <input
          id="root-host-hint"
          value={hostHint}
          onChange={(e) => {
            setHostHint(e.target.value);
            setHostHintTouched(true);
          }}
          placeholder="z. B. /mnt/user/Filme"
          style={{ width: "100%" }}
        />
        <p className="faint" style={{ marginTop: 4 }}>
          Die App sieht nur den Container-Pfad oben — welche echte Freigabe auf dem Unraid-Host
          dahintersteckt, bestimmt dein Docker-/Unraid-Template und kann die App nicht auslesen oder
          prüfen. Dieses Feld ist nur eine Gedächtnisstütze für dich (vorausgefüllter Vorschlag nach
          Namenskonvention, bitte kontrollieren/anpassen).
        </p>
      </div>
      <div className="field" style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 12 }}>
        <input id="root-enabled" type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        <label htmlFor="root-enabled" style={{ margin: 0 }}>
          Nach Validierung aktivieren
        </label>
      </div>
      <button className="btn" type="submit" disabled={busy}>
        {busy ? "Wird angelegt…" : "Root anlegen"}
      </button>
    </form>
  );
}

const CONTENT_TYPE_LABELS: Record<string, string> = {
  video: "Video-Dateien",
  image: "Bild-Dateien",
  audio: "Audio-Dateien",
  other: "sonstige Dateien",
  mixed: "gemischte Inhalte",
};

function ContentTypeHintBadge({ rootId }: { rootId: string }) {
  const query = useQuery({
    queryKey: ["root-content-type-hint", rootId],
    queryFn: () => api.get<RootContentTypeHint>(`/roots/${rootId}/content-type-hint`),
  });
  const hint = query.data;
  if (!hint || hint.sample_size === 0 || !hint.dominant) return null;
  const label = CONTENT_TYPE_LABELS[hint.dominant] ?? hint.dominant;
  return (
    <div
      className="faint"
      style={{ marginTop: 2 }}
      title={`Basiert auf ${hint.sample_size} bereits indexierten Dateien — reiner Hinweis, keine Automatik.`}
    >
      überwiegend {label} erkannt
    </div>
  );
}

function RootsTable({
  roots,
  canManage,
  onChanged,
  cleanupStatus,
}: {
  roots: RootInfo[];
  canManage: boolean;
  onChanged: () => void;
  cleanupStatus: CleanupStatus | undefined;
}) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState("");
  const [editHostHint, setEditHostHint] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function removeRoot(root: RootInfo) {
    if (
      !window.confirm(
        `Root "${root.label}" (${root.container_path}) wirklich entfernen?\n\nDas löscht nur den App-eigenen Index (gefundene Dateien, Treffer, Reviews) für diese Wurzel — keine echte Datei auf dem Host wird angefasst. Danach kannst du bei Bedarf neu scannen.`,
      )
    ) {
      return;
    }
    setError(null);
    setBusyId(root.id);
    try {
      await api.delete(`/roots/${root.id}`);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Root konnte nicht entfernt werden.");
    } finally {
      setBusyId(null);
    }
  }

  async function toggleEnabled(root: RootInfo) {
    setBusyId(root.id);
    try {
      await api.patch(`/roots/${root.id}`, { enabled: !root.enabled });
      onChanged();
    } catch {
      // Fehler wird über die anschließende Neuabfrage sichtbar (Status bleibt unverändert).
    } finally {
      setBusyId(null);
    }
  }

  async function revalidate(root: RootInfo) {
    setBusyId(root.id);
    try {
      await api.post(`/roots/${root.id}/validate`);
      onChanged();
    } finally {
      setBusyId(null);
    }
  }

  async function toggleCleanupEnabled(root: RootInfo) {
    setError(null);
    setBusyId(root.id);
    try {
      await api.post(`/roots/${root.id}/${root.cleanup_enabled ? "cleanup-disable" : "cleanup-enable"}`);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Aufräumen konnte nicht umgeschaltet werden.");
    } finally {
      setBusyId(null);
    }
  }

  function startEdit(root: RootInfo) {
    setEditingId(root.id);
    setEditLabel(root.label);
    setEditHostHint(root.host_display_hint ?? "");
  }

  async function saveEdit(root: RootInfo) {
    const trimmedLabel = editLabel.trim();
    const trimmedHint = editHostHint.trim();
    const patch: Record<string, unknown> = {};
    if (trimmedLabel && trimmedLabel !== root.label) patch.label = trimmedLabel;
    if (trimmedHint !== (root.host_display_hint ?? "")) patch.host_display_hint = trimmedHint || null;
    if (Object.keys(patch).length === 0) {
      setEditingId(null);
      return;
    }
    setBusyId(root.id);
    try {
      await api.patch(`/roots/${root.id}`, patch);
      onChanged();
      setEditingId(null);
    } finally {
      setBusyId(null);
    }
  }

  if (roots.length === 0) {
    return <p className="muted">Noch keine Scan-Wurzel konfiguriert.</p>;
  }

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th>Label</th>
            <th>Container-Pfad</th>
            <th>Host-Pfad (Hinweis)</th>
            <th>Status</th>
            <th>Aktiviert</th>
            <th>
              Aufräumen
              <span
                className="faint"
                style={{ marginLeft: 4, cursor: "help" }}
                title="Verschiebt nicht behaltene Exakt-Duplikate in Quarantäne (siehe Gruppen-Review auf der Treffer-Seite). Nie Löschen, standardmäßig aus."
              >
                ⓘ
              </span>
            </th>
            {canManage && <th>Aktionen</th>}
          </tr>
        </thead>
        <tbody>
          {roots.map((r) => (
            <tr key={r.id}>
              {editingId === r.id ? (
                <>
                  <td>
                    <input
                      value={editLabel}
                      onChange={(e) => setEditLabel(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void saveEdit(r);
                        if (e.key === "Escape") setEditingId(null);
                      }}
                      autoFocus
                      style={{ width: 140 }}
                    />
                  </td>
                  <td className="path" title={r.container_path}>
                    {r.container_path}
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <input
                        value={editHostHint}
                        onChange={(e) => setEditHostHint(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") void saveEdit(r);
                          if (e.key === "Escape") setEditingId(null);
                        }}
                        placeholder="z. B. /mnt/user/Filme"
                        style={{ width: 160 }}
                      />
                      <button className="btn btn-small" disabled={busyId === r.id} onClick={() => void saveEdit(r)}>
                        Speichern
                      </button>
                      <button className="btn btn-secondary btn-small" onClick={() => setEditingId(null)}>
                        Abbrechen
                      </button>
                    </div>
                  </td>
                </>
              ) : (
                <>
                  <td>
                    {r.label}
                    {canManage && (
                      <button
                        className="btn btn-secondary btn-small"
                        style={{ marginLeft: 8 }}
                        onClick={() => startEdit(r)}
                        title="Label/Host-Pfad-Hinweis bearbeiten"
                      >
                        Bearbeiten
                      </button>
                    )}
                    <ContentTypeHintBadge rootId={r.id} />
                  </td>
                  <td className="path" title={r.container_path}>
                    {r.container_path}
                  </td>
                  <td className="path faint" title={r.host_display_hint ?? ""}>
                    {r.host_display_hint ?? "—"}
                  </td>
                </>
              )}
              <td>
                <StatusBadge status={r.validation_status} />
                {r.validation_message && <div className="faint" style={{ marginTop: 2 }}>{r.validation_message}</div>}
              </td>
              <td>{r.enabled ? "Ja" : "Nein"}</td>
              <td>
                {!cleanupStatus?.enabled ? (
                  <span className="faint" title="Auf dem Server MDI_QUARANTINE_DIR setzen, um diese Funktion zu aktivieren.">
                    deaktiviert
                  </span>
                ) : (
                  <>
                    <StatusBadge status={r.cleanup_enabled ? "aktiv" : "deaktiviert"} />
                    {canManage && (
                      <button
                        className="btn btn-secondary btn-small"
                        style={{ marginLeft: 6 }}
                        disabled={busyId === r.id}
                        onClick={() => void toggleCleanupEnabled(r)}
                        title={
                          r.cleanup_enabled
                            ? "Aufräumen für diese Root wieder deaktivieren."
                            : "Nur möglich, wenn der Mount dieser Root gerade tatsächlich beschreibbar ist (Docker-Volume ohne :ro)."
                        }
                      >
                        {r.cleanup_enabled ? "Deaktivieren" : "Aktivieren"}
                      </button>
                    )}
                  </>
                )}
              </td>
              {canManage && (
                <td>
                  <div className="chip-group">
                    <button className="btn btn-secondary btn-small" disabled={busyId === r.id} onClick={() => void revalidate(r)}>
                      Prüfen
                    </button>
                    <button className="btn btn-secondary btn-small" disabled={busyId === r.id} onClick={() => void toggleEnabled(r)}>
                      {r.enabled ? "Deaktivieren" : "Aktivieren"}
                    </button>
                    <button className="btn btn-danger btn-small" disabled={busyId === r.id} onClick={() => void removeRoot(r)}>
                      Entfernen
                    </button>
                  </div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}

const MEDIA_TYPE_OPTIONS: { value: "video" | "image" | "audio" | "other"; label: string }[] = [
  { value: "video", label: "Video" },
  { value: "image", label: "Bild" },
  { value: "audio", label: "Audio" },
  { value: "other", label: "Sonstige" },
];

function JobCreator({ roots, onStarted }: { roots: RootInfo[]; onStarted: () => void }) {
  const [selected, setSelected] = useState<string[]>([]);
  const [profile, setProfile] = useState<"inventory" | "exact" | "name_only" | "fingerprint">("exact");
  const [mediaTypes, setMediaTypes] = useState<string[]>([]);
  const [extensions, setExtensions] = useState("");
  const [minSizeMib, setMinSizeMib] = useState("");
  const [nameThreshold, setNameThreshold] = useState("");
  const [candidateLimit, setCandidateLimit] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const enabledRoots = roots.filter((r) => r.enabled);

  function toggle(id: string) {
    setSelected((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  }

  function toggleMediaType(value: string) {
    setMediaTypes((cur) => (cur.includes(value) ? cur.filter((x) => x !== value) : [...cur, value]));
  }

  async function start() {
    setError(null);
    if (selected.length === 0) {
      setError("Bitte mindestens eine aktivierte Root auswählen.");
      return;
    }
    setBusy(true);
    try {
      const extensionList = extensions
        .split(",")
        .map((e) => e.trim())
        .filter(Boolean);
      await api.post("/jobs", {
        root_ids: selected,
        profile,
        media_types: mediaTypes.length > 0 ? mediaTypes : undefined,
        extensions: extensionList.length > 0 ? extensionList : undefined,
        min_size_bytes: minSizeMib ? Math.round(Number(minSizeMib) * 1024 * 1024) : undefined,
        name_threshold: nameThreshold ? Number(nameThreshold) : undefined,
        candidate_limit_per_file: candidateLimit ? Number(candidateLimit) : undefined,
      });
      setSelected([]);
      onStarted();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Job konnte nicht gestartet werden.");
    } finally {
      setBusy(false);
    }
  }

  if (enabledRoots.length === 0) {
    return <p className="muted">Keine aktivierte Root vorhanden. Erst oben eine Root anlegen und aktivieren.</p>;
  }

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="field">
        <label>Wurzeln</label>
        <div className="chip-group">
          {enabledRoots.map((r) => (
            <label key={r.id} style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input type="checkbox" checked={selected.includes(r.id)} onChange={() => toggle(r.id)} />
              {r.label}
            </label>
          ))}
        </div>
      </div>
      <div className="field">
        <label htmlFor="profile">Profil</label>
        <select
          id="profile"
          value={profile}
          onChange={(e) => setProfile(e.target.value as "inventory" | "exact" | "name_only" | "fingerprint")}
        >
          <option value="exact">Exakte Duplikate (Inventar + Hash + Gruppierung)</option>
          <option value="name_only">Nur Namen (schnell, ohne Hashing — technische Metadaten + Namensabgleich)</option>
          <option value="inventory">Nur Inventar (schnell, kein Hashing)</option>
          <option value="fingerprint">Ähnlichkeitssuche (Bild/Video/Audio-Fingerprints) — hohe Last</option>
        </select>
        {profile === "name_only" && (
          <p className="faint" style={{ marginTop: 6 }}>
            Liest nur Datei-Header (ffprobe/Pillow), nicht den vollständigen Dateiinhalt — schont die Festplatte,
            findet aber keine exakten Byte-Duplikate. Für die volle Prüfung später zusätzlich "Exakte Duplikate"
            laufen lassen.
          </p>
        )}
        {profile === "fingerprint" && (
          <p className="faint" style={{ marginTop: 6 }}>
            Sucht ähnliche Bilder/Videos/Musik auch bei komplett unterschiedlichen Dateinamen (z. B. derselbe Film in
            anderer Qualität) über Perceptual Hashing — liest dafür jede Datei vollständig bzw. extrahiert
            Einzelbilder per ffmpeg, verursacht also spürbar mehr Last als "Nur Namen". Ergebnis ist immer nur ein
            Ähnlichkeits-Hinweis mit Score, nie ein automatischer Treffer.
          </p>
        )}
      </div>
      <details style={{ marginBottom: 12 }}>
        <summary style={{ cursor: "pointer" }}>Erweiterte Filter (optional, nur für diesen Scan)</summary>
        <p className="faint" style={{ marginTop: 6 }}>
          Schränken nur ein, was <strong>dieser</strong> Scan neu inventarisiert bzw. bewertet. Bereits indexierte
          Dateien aus früheren Scans bleiben unabhängig davon Teil des Gesamtindex.
        </p>
        <div className="toolbar" style={{ marginTop: 6 }}>
          <div className="field" style={{ marginBottom: 0 }}>
            <label>Medienart</label>
            <div className="chip-group">
              {MEDIA_TYPE_OPTIONS.map((opt) => (
                <label key={opt.value} style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
                  <input
                    type="checkbox"
                    checked={mediaTypes.includes(opt.value)}
                    onChange={() => toggleMediaType(opt.value)}
                  />
                  {opt.label}
                </label>
              ))}
            </div>
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="job-extensions">Dateiendungen (Komma-getrennt)</label>
            <input
              id="job-extensions"
              placeholder="z. B. mkv, mp4"
              value={extensions}
              onChange={(e) => setExtensions(e.target.value)}
            />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="job-minsize">Mindestgröße (MiB)</label>
            <input
              id="job-minsize"
              type="number"
              min={0}
              value={minSizeMib}
              onChange={(e) => setMinSizeMib(e.target.value)}
            />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="job-name-threshold">Namens-Mindestähnlichkeit (0–100)</label>
            <input
              id="job-name-threshold"
              type="number"
              min={0}
              max={100}
              value={nameThreshold}
              onChange={(e) => setNameThreshold(e.target.value)}
            />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="job-candidate-limit">Kandidaten je Datei (1–50)</label>
            <input
              id="job-candidate-limit"
              type="number"
              min={1}
              max={50}
              value={candidateLimit}
              onChange={(e) => setCandidateLimit(e.target.value)}
            />
          </div>
        </div>
      </details>
      <button className="btn" onClick={() => void start()} disabled={busy}>
        {busy ? "Wird gestartet…" : "Scan starten"}
      </button>
    </div>
  );
}

function JobErrorsPanel({ jobId }: { jobId: string }) {
  const { data } = useQuery({
    queryKey: ["job-errors", jobId],
    queryFn: () => api.get<ScanErrorEntry[]>(`/jobs/${jobId}/errors`),
  });
  if (!data || data.length === 0) return <p className="faint">Keine Fehler protokolliert.</p>;
  return (
    <ul style={{ margin: 0, paddingLeft: 18 }}>
      {data.map((e) => (
        <li key={e.id} className="faint">
          [{e.stage}/{e.code}] {e.relative_path ?? "(Root)"}: {e.message}
        </li>
      ))}
    </ul>
  );
}

const STAGE_LABELS: Record<string, string> = {
  discover: "Inventar (Dateien erfassen)",
  hash: "Hashing (Duplikat-Erkennung)",
  match: "Gruppierung",
  metadata: "Technische Metadaten",
  name_match: "Namensabgleich",
  fingerprint: "Perzeptuelle Fingerprints",
  fingerprint_match: "Ähnlichkeitsabgleich",
  report: "Abschluss",
};

/** Stufenreihenfolge je Profil (siehe backend/app/scanner.py run_job_sync), nur für
 * die "danach folgen noch…"-Anzeige unten — rein informativ, keine Steuerlogik. */
const PROFILE_STAGE_ORDER: Record<string, string[]> = {
  exact: ["discover", "hash", "match", "metadata", "name_match", "report"],
  name_only: ["discover", "metadata", "name_match", "report"],
  fingerprint: ["discover", "metadata", "fingerprint", "fingerprint_match", "report"],
  inventory: ["discover", "report"],
};

/** Welche Stufen nach der aktuellen noch folgen (ohne den abschließenden "report"-
 * Eintrag, der keine eigene Arbeit darstellt) — damit die Restzeit einer einzelnen
 * Stufe nicht als Restzeit des gesamten Scans missverstanden wird (Nutzerrückmeldung
 * 29.12.2026: "die angabe kommt nicht hin", "wird immer länger" bei mehrstufigen
 * Scans mit vielen Dateien). */
function upcomingStageLabels(profile: string, currentStage: string): string[] {
  const order = PROFILE_STAGE_ORDER[profile];
  if (!order) return [];
  const idx = order.indexOf(currentStage);
  if (idx === -1) return [];
  return order
    .slice(idx + 1)
    .filter((s) => s !== "report")
    .map((s) => STAGE_LABELS[s] ?? s);
}

function formatDurationApprox(totalSeconds: number): string {
  if (totalSeconds < 60) return "< 1 Min.";
  const totalMinutes = Math.round(totalSeconds / 60);
  if (totalMinutes < 60) return `ca. ${totalMinutes} Min.`;
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return minutes > 0 ? `ca. ${hours} Std. ${minutes} Min.` : `ca. ${hours} Std.`;
}

interface StageProgress {
  percent: number;
  processed: number;
  total: number;
  etaLabel: string | null;
  detail: string | null;
}

/** Nur innerhalb einzelner Stufen (hash/metadata) ist die Gesamtzahl vorab
 * bekannt (siehe app/scanner.py ProgressState) — bei discover/match/report
 * gibt es bewusst keinen erfundenen Balken/ETA, sondern gar keinen. */
function stageProgress(progress: JobProgress): StageProgress | null {
  const total = progress.stage_total;
  const processed = progress.stage_processed;
  if (typeof total !== "number" || total <= 0 || typeof processed !== "number") return null;
  const percent = Math.max(0, Math.min(100, Math.round((processed / total) * 100)));
  let etaLabel: string | null = null;
  const startedAtRaw = progress.stage_started_at;
  if (typeof startedAtRaw === "string" && processed > 0 && processed < total) {
    const elapsedSec = (Date.now() - new Date(startedAtRaw).getTime()) / 1000;
    if (elapsedSec > 3) {
      const rate = processed / elapsedSec;
      if (rate > 0) etaLabel = formatDurationApprox((total - processed) / rate);
    }
  }
  const detail = typeof progress.stage_detail === "string" ? progress.stage_detail : null;
  return { percent, processed, total, etaLabel, detail };
}

/** Gesamtstatus eines Jobs über alle Stufen seines Profils hinweg — im Unterschied
 * zu `stageProgress` oben (nur die aktuelle Teilstufe) zeigt dies, wie weit der Job
 * durch die *gesamte* Stufenfolge seines Profils gekommen ist. Keine erfundene
 * Gesamt-Prozentzahl (dazu müsste man Stufen sehr unterschiedlicher, vorab
 * unbekannter Kosten gegeneinander gewichten — genau das will AGENTS.md
 * "keine Vortäuschung" verhindern): stattdessen eine Kachel pro echter Stufe,
 * ehrlich befüllt. */
function OverallStageBar({ profile, stage, sp }: { profile: string; stage: string; sp: StageProgress | null }) {
  const order = PROFILE_STAGE_ORDER[profile]?.filter((s) => s !== "report");
  if (!order || order.length === 0) return null;
  const currentIdx = order.indexOf(stage);
  return (
    <div className="stage-track" title={order.map((s) => STAGE_LABELS[s] ?? s).join(" → ")}>
      {order.map((s, idx) => {
        const isDone = currentIdx !== -1 && idx < currentIdx;
        const isCurrent = idx === currentIdx;
        const label = STAGE_LABELS[s] ?? s;
        if (isDone) {
          return <div key={s} className="stage-segment is-done" title={`${label} – abgeschlossen`} />;
        }
        if (isCurrent) {
          const known = sp !== null;
          return (
            <div
              key={s}
              className={`stage-segment is-current${known ? "" : " is-indeterminate"}`}
              title={known ? `${label} – ${sp!.percent}%` : `${label} – läuft, Fortschritt innerhalb dieser Stufe nicht messbar`}
            >
              {known && <div style={{ width: `${sp!.percent}%` }} />}
            </div>
          );
        }
        return <div key={s} className="stage-segment" title={`${label} – noch nicht begonnen`} />;
      })}
    </div>
  );
}

function heartbeatAgeLabel(heartbeatAt: string | null): string | null {
  if (!heartbeatAt) return null;
  const ageSec = Math.max(0, Math.round((Date.now() - new Date(heartbeatAt).getTime()) / 1000));
  if (ageSec < 60) return `vor ${ageSec}s`;
  const ageMin = Math.round(ageSec / 60);
  return `vor ${ageMin} Min.`;
}

const RESTARTABLE_STATES = ["interrupted", "failed", "completed_with_errors", "canceled"];

function JobsList({ jobs, canManage, onChanged }: { jobs: Job[]; canManage: boolean; onChanged: () => void }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [restartError, setRestartError] = useState<string | null>(null);

  async function act(job: Job, action: "pause" | "resume" | "cancel") {
    setBusyId(job.id);
    try {
      await api.post(`/jobs/${job.id}/${action}`);
      onChanged();
    } finally {
      setBusyId(null);
    }
  }

  async function restart(job: Job) {
    setRestartError(null);
    if (job.roots.length === 0) {
      setRestartError("Keine der ursprünglichen Wurzeln existiert noch — Scan kann nicht mit denselben Parametern neu gestartet werden.");
      return;
    }
    setBusyId(job.id);
    try {
      await api.post("/jobs", { root_ids: job.roots.map((r) => r.root_id), profile: job.profile, ...job.filters });
      onChanged();
    } catch (err) {
      setRestartError(
        err instanceof ApiError
          ? String(err.detail)
          : "Neuer Scan konnte nicht gestartet werden.",
      );
    } finally {
      setBusyId(null);
    }
  }

  if (jobs.length === 0) return <p className="muted">Noch keine Scan-Jobs ausgeführt.</p>;

  return (
    <div className="table-scroll">
      {restartError && <div className="error-banner">{restartError}</div>}
      <table className="data-table">
        <thead>
          <tr>
            <th>Erstellt</th>
            <th>Start</th>
            <th>Profil</th>
            <th>Status</th>
            <th>Stufe</th>
            <th className="num">Entdeckt</th>
            <th className="num">Verarbeitet</th>
            <th className="num">Fehler</th>
            {canManage && <th>Aktionen</th>}
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => {
            const isRunning = job.state === "running";
            const sp = isRunning ? stageProgress(job.progress) : null;
            const heartbeat = isRunning ? heartbeatAgeLabel(job.heartbeat_at) : null;
            return (
            <Fragment key={job.id}>
              <tr className="group-row" onClick={() => setExpanded(expanded === job.id ? null : job.id)}>
                <td>{formatDateTime(job.created_at)}</td>
                <td className="faint">
                  {job.triggered_by_schedule_label ? `Zeitplan: ${job.triggered_by_schedule_label}` : "Manuell"}
                </td>
                <td>{job.profile}</td>
                <td>
                  <StatusBadge status={job.state} />
                </td>
                <td>{STAGE_LABELS[job.stage] ?? job.stage}</td>
                <td className="num">{job.progress.discovered ?? 0}</td>
                <td className="num">{job.progress.processed ?? 0}</td>
                <td className="num">{job.progress.errors ?? 0}</td>
                {canManage && (
                  <td onClick={(e) => e.stopPropagation()}>
                    <div className="chip-group">
                      {job.state === "running" && (
                        <button className="btn btn-secondary btn-small" disabled={busyId === job.id} onClick={() => void act(job, "pause")}>
                          Pausieren
                        </button>
                      )}
                      {job.state === "paused" && (
                        <button className="btn btn-secondary btn-small" disabled={busyId === job.id} onClick={() => void act(job, "resume")}>
                          Fortsetzen
                        </button>
                      )}
                      {["queued", "running", "pausing"].includes(job.state) && (
                        <button className="btn btn-danger btn-small" disabled={busyId === job.id} onClick={() => void act(job, "cancel")}>
                          Abbrechen
                        </button>
                      )}
                      {RESTARTABLE_STATES.includes(job.state) && (
                        <button
                          className="btn btn-secondary btn-small"
                          disabled={busyId === job.id}
                          title="Startet einen neuen Scan mit denselben Wurzeln, demselben Profil und denselben Filtern. Die Dateiliste wird dabei komplett neu erfasst (dauert wie beim ersten Mal) — erst danach werden Hashing, Metadaten und Namensabgleich für bereits unverändert erfasste Dateien übersprungen."
                          onClick={() => void restart(job)}
                        >
                          {busyId === job.id ? "Startet…" : "Erneut starten"}
                        </button>
                      )}
                    </div>
                  </td>
                )}
              </tr>
              {isRunning && (
                <tr onClick={(e) => e.stopPropagation()}>
                  <td colSpan={canManage ? 9 : 8} style={{ paddingTop: 0, paddingBottom: 10 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                      <span className="faint" style={{ minWidth: 110 }}>Gesamtstatus</span>
                      <OverallStageBar profile={job.profile} stage={job.stage} sp={sp} />
                      <span className="faint">
                        Stufe {Math.max(1, (PROFILE_STAGE_ORDER[job.profile]?.indexOf(job.stage) ?? 0) + 1)} von{" "}
                        {(PROFILE_STAGE_ORDER[job.profile]?.length ?? 1) - 1}
                      </span>
                      {heartbeat && (
                        <span className="faint" title="Letzte Rückmeldung des Jobs — bei sehr großen Einzeldateien (Vollhash liest die ganze Datei) kann das länger ohne neue Meldung dauern, ohne dass der Job hängt.">
                          · zuletzt aktiv {heartbeat}
                        </span>
                      )}
                    </div>
                    {sp && (
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", marginTop: 6 }}>
                        <span className="faint" style={{ minWidth: 110 }}>Teilstufe</span>
                        <span className="faint" style={{ minWidth: 200 }}>
                          {STAGE_LABELS[job.stage] ?? job.stage}
                          {sp.detail ? ` – ${sp.detail}` : ""}
                        </span>
                        <div className="progress-bar" style={{ flex: "1 1 160px", maxWidth: 240 }}>
                          <div style={{ width: `${sp.percent}%` }} />
                        </div>
                        <span className="faint" style={{ minWidth: 40, textAlign: "right" }}>
                          {sp.percent}%
                        </span>
                        <span className="faint">
                          {sp.processed}/{sp.total}
                        </span>
                        {sp.etaLabel && (
                          <span className="faint">· {sp.etaLabel} für diese Teilstufe</span>
                        )}
                      </div>
                    )}
                    {(() => {
                      const upcoming = upcomingStageLabels(job.profile, job.stage);
                      return upcoming.length > 0 ? (
                        <div className="faint" style={{ marginTop: 4 }}>
                          Danach folgen noch: {upcoming.join(", ")}.
                        </div>
                      ) : null;
                    })()}
                  </td>
                </tr>
              )}
              {expanded === job.id && (
                <tr className="member-row">
                  <td colSpan={canManage ? 9 : 8}>
                    {job.message && <p className="faint">{job.message}</p>}
                    <p className="faint">
                      Bytes verarbeitet: {formatBytes(job.progress.bytes_processed ?? 0)} · Aktuelle Root:{" "}
                      {job.progress.current_root ?? "—"}
                    </p>
                    {Object.keys(job.filters).length > 0 && (
                      <p className="faint">
                        Filter: {Object.entries(job.filters)
                          .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join("/") : v}`)
                          .join(" · ")}
                      </p>
                    )}
                    <p className="section-title">Root-Fortschritt</p>
                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                      {job.roots.map((r) => (
                        <li key={r.root_id} className="faint">
                          {r.label}: {r.stage}, entdeckt {r.discovered_count}, Vollständigkeit {r.completeness}
                        </li>
                      ))}
                    </ul>
                    <p className="section-title" style={{ marginTop: 10 }}>
                      Fehler
                    </p>
                    <JobErrorsPanel jobId={job.id} />
                  </td>
                </tr>
              )}
            </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const WEEKDAY_LABELS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];

function weekdaysSummary(weekdays: number[]): string {
  if (weekdays.length === 0) return "täglich";
  return [...weekdays].sort((a, b) => a - b).map((d) => WEEKDAY_LABELS[d]).join(", ");
}

function ScheduleForm({ roots, onCreated }: { roots: RootInfo[]; onCreated: () => void }) {
  const enabledRoots = roots.filter((r) => r.enabled);
  const [rootId, setRootId] = useState(enabledRoots[0]?.id ?? "");
  const [profile, setProfile] = useState<"inventory" | "exact" | "name_only" | "fingerprint">("exact");
  const [timeOfDay, setTimeOfDay] = useState("02:00");
  const [weekdays, setWeekdays] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (rootId && enabledRoots.some((r) => r.id === rootId)) return;
    setRootId(enabledRoots[0]?.id ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabledRoots.map((r) => r.id).join(",")]);

  function toggleWeekday(d: number) {
    setWeekdays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]));
  }

  async function create() {
    if (!rootId) {
      setError("Bitte eine aktivierte Root auswählen.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await api.post("/schedules", { root_id: rootId, profile, time_of_day: timeOfDay, weekdays });
      setWeekdays([]);
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Zeitplan konnte nicht angelegt werden.");
    } finally {
      setBusy(false);
    }
  }

  if (enabledRoots.length === 0) {
    return <p className="muted">Keine aktivierte Root vorhanden. Erst oben eine Root anlegen und aktivieren.</p>;
  }

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="toolbar">
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="schedule-root">Root</label>
          <select id="schedule-root" value={rootId} onChange={(e) => setRootId(e.target.value)}>
            {enabledRoots.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="schedule-profile">Profil</label>
          <select
            id="schedule-profile"
            value={profile}
            onChange={(e) => setProfile(e.target.value as "inventory" | "exact" | "name_only" | "fingerprint")}
          >
            <option value="exact">Exakte Duplikate</option>
            <option value="name_only">Nur Namen</option>
            <option value="inventory">Nur Inventar</option>
            <option value="fingerprint">Ähnlichkeitssuche</option>
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="schedule-time">Uhrzeit</label>
          <input id="schedule-time" type="time" value={timeOfDay} onChange={(e) => setTimeOfDay(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label>Wochentage (leer = täglich)</label>
        <div className="chip-group">
          {WEEKDAY_LABELS.map((label, d) => (
            <label key={d} style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input type="checkbox" checked={weekdays.includes(d)} onChange={() => toggleWeekday(d)} />
              {label}
            </label>
          ))}
        </div>
      </div>
      <button className="btn" onClick={() => void create()} disabled={busy}>
        {busy ? "Wird angelegt…" : "Zeitplan anlegen"}
      </button>
    </div>
  );
}

function SchedulesTable({ schedules, onChanged }: { schedules: Schedule[]; onChanged: () => void }) {
  const [busyId, setBusyId] = useState<string | null>(null);

  async function toggleEnabled(schedule: Schedule) {
    setBusyId(schedule.id);
    try {
      await api.patch(`/schedules/${schedule.id}`, { enabled: !schedule.enabled });
      onChanged();
    } finally {
      setBusyId(null);
    }
  }

  async function remove(schedule: Schedule) {
    setBusyId(schedule.id);
    try {
      await api.delete(`/schedules/${schedule.id}`);
      onChanged();
    } finally {
      setBusyId(null);
    }
  }

  if (schedules.length === 0) return <p className="muted">Noch keine Zeitpläne angelegt.</p>;

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th>Root</th>
            <th>Profil</th>
            <th>Uhrzeit</th>
            <th>Wochentage</th>
            <th>Status</th>
            <th>Zuletzt ausgelöst</th>
            <th>Aktionen</th>
          </tr>
        </thead>
        <tbody>
          {schedules.map((s) => (
            <tr key={s.id}>
              <td>{s.root_label}</td>
              <td>{s.profile}</td>
              <td>{s.time_of_day}</td>
              <td>{weekdaysSummary(s.weekdays)}</td>
              <td>
                <StatusBadge status={s.enabled ? "aktiv" : "deaktiviert"} />
                {s.last_error && (
                  <p className="faint" style={{ margin: "4px 0 0", color: "var(--color-danger, #c0392b)" }}>
                    {s.last_error}
                  </p>
                )}
              </td>
              <td className="faint">{s.last_triggered_at ? formatDateTime(s.last_triggered_at) : "—"}</td>
              <td>
                <div className="chip-group">
                  <button
                    className="btn btn-secondary btn-small"
                    disabled={busyId === s.id}
                    onClick={() => void toggleEnabled(s)}
                  >
                    {s.enabled ? "Deaktivieren" : "Aktivieren"}
                  </button>
                  <button className="btn btn-danger btn-small" disabled={busyId === s.id} onClick={() => void remove(s)}>
                    Löschen
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ScansPage() {
  const { user } = useAuth();
  const canManage = user?.role === "admin";
  const queryClient = useQueryClient();

  const rootsQuery = useQuery({ queryKey: ["roots"], queryFn: () => api.get<RootInfo[]>("/roots") });
  const cleanupStatusQuery = useQuery({
    queryKey: ["cleanup-status"],
    queryFn: () => api.get<CleanupStatus>("/cleanup/status"),
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api.get<Job[]>("/jobs", { limit: 20 }),
    refetchInterval: 3000,
  });
  const schedulesQuery = useQuery({
    queryKey: ["schedules"],
    queryFn: () => api.get<Schedule[]>("/schedules"),
    enabled: canManage,
  });

  function invalidateAll() {
    void queryClient.invalidateQueries({ queryKey: ["roots"] });
    void queryClient.invalidateQueries({ queryKey: ["cleanup-status"] });
    void queryClient.invalidateQueries({ queryKey: ["roots-discover"] });
    void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    void queryClient.invalidateQueries({ queryKey: ["schedules"] });
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Scans</h1>
          <p>Wurzeln verwalten, Profil wählen und Scans mit Pause/Fortsetzen/Abbrechen steuern.</p>
        </div>
      </div>

      {rootsQuery.error && <ErrorBanner error={rootsQuery.error} />}

      <div className="card">
        <p className="section-title">Scan-Wurzeln</p>
        {rootsQuery.isLoading ? (
          <LoadingState />
        ) : (
          <RootsTable
            roots={rootsQuery.data ?? []}
            canManage={canManage}
            onChanged={invalidateAll}
            cleanupStatus={cleanupStatusQuery.data}
          />
        )}
      </div>

      {canManage && (
        <div className="card">
          <p className="section-title">Erkannte Verzeichnisse</p>
          <DiscoveredRootsCard onCreated={invalidateAll} />
        </div>
      )}

      {canManage && (
        <div className="card">
          <p className="section-title">Manuell eintragen (optional, z. B. Unterordner)</p>
          <NewRootForm onCreated={invalidateAll} />
        </div>
      )}

      {canManage && (
        <div className="card">
          <p className="section-title">Scan starten</p>
          <JobCreator roots={rootsQuery.data ?? []} onStarted={invalidateAll} />
        </div>
      )}

      {canManage && (
        <div className="card">
          <p className="section-title">Geplante Scans</p>
          <p className="faint" style={{ marginTop: -6, marginBottom: 12 }}>
            Startet das gewählte Profil auf der gewählten Root automatisch zur angegebenen Uhrzeit (Europe/Berlin).
            Eine deaktivierte Root wird an diesem Tag übersprungen und als Fehler am Zeitplan vermerkt, statt den Scan
            fehlschlagen zu lassen.
          </p>
          <ScheduleForm roots={rootsQuery.data ?? []} onCreated={invalidateAll} />
          <div style={{ marginTop: 16 }}>
            {schedulesQuery.error && <ErrorBanner error={schedulesQuery.error} />}
            {schedulesQuery.isLoading ? (
              <LoadingState />
            ) : (
              <SchedulesTable schedules={schedulesQuery.data ?? []} onChanged={invalidateAll} />
            )}
          </div>
        </div>
      )}

      <div className="card">
        <p className="section-title">Jobverlauf</p>
        {jobsQuery.error && <ErrorBanner error={jobsQuery.error} />}
        {jobsQuery.isLoading ? <LoadingState /> : <JobsList jobs={jobsQuery.data ?? []} canManage={canManage} onChanged={invalidateAll} />}
      </div>
    </div>
  );
}
