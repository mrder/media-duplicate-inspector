import { Fragment, useEffect, useState, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, exportUrl } from "../api/client";
import type { ComparisonResult, FileEntry, MediaInfo, QualityProfile } from "../api/types";
import { ErrorBanner, LoadingState } from "./Feedback";
import { formatBytes, formatDateTime } from "../utils/format";
import { CATEGORY_LABELS, EVIDENCE_LABELS, VERDICT_LABELS, VERDICT_MARKERS } from "../utils/evidenceLabels";

interface Props {
  fileIds: string[];
  onClose: () => void;
}

type ComparisonFileEntry = ComparisonResult["files"][number];

type Row = {
  label: string;
  render: (f: FileEntry, cf: ComparisonFileEntry) => ReactNode;
  alwaysShow?: boolean;
};

const FAINT = (text: string) => <span className="faint">{text}</span>;

function mediaCell(
  f: FileEntry,
  kinds: Array<MediaInfo["kind"]>,
  extract: (m: MediaInfo) => ReactNode,
): ReactNode {
  const m = f.media;
  if (!m) return FAINT("Nicht analysiert");
  if (m.status === "error") return FAINT(`Fehler: ${m.error_message ?? "unbekannt"}`);
  if (m.status === "unsupported") return FAINT("Nicht auswertbar");
  if (!kinds.includes(m.kind)) return FAINT("nicht zutreffend");
  const value = extract(m);
  return value === null || value === undefined || value === "" ? FAINT("—") : value;
}

function ThumbnailCell({ file, onOpen }: { file: FileEntry; onOpen: (file: FileEntry) => void }) {
  const [failed, setFailed] = useState(false);
  if (file.media_type !== "image" && file.media_type !== "video") {
    return FAINT("keine Vorschau für diesen Medientyp");
  }
  if (failed) return FAINT("keine Vorschau verfügbar");
  return (
    <img
      src={exportUrl(`/files/${file.id}/thumbnail`)}
      alt=""
      style={{
        maxWidth: 220,
        maxHeight: 220,
        display: "block",
        borderRadius: 4,
        objectFit: "contain",
        cursor: "zoom-in",
      }}
      onError={() => setFailed(true)}
      onClick={() => onOpen(file)}
      title="Klicken für Großansicht"
    />
  );
}

function ImageFocusOverlay({
  file,
  allFiles,
  onClose,
}: {
  file: FileEntry;
  allFiles: FileEntry[];
  onClose: () => void;
}) {
  const [sideBySide, setSideBySide] = useState(false);
  const canSideBySide = allFiles.length === 2;
  const files = sideBySide && canSideBySide ? allFiles : [file];

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 1100,
        background: "rgba(0, 0, 0, 0.85)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
        {canSideBySide && (
          <button className="btn btn-secondary btn-small" onClick={() => setSideBySide((v) => !v)}>
            {sideBySide ? "Einzeln" : "Nebeneinander"}
          </button>
        )}
        <button className="btn btn-secondary btn-small" onClick={onClose}>
          Schließen
        </button>
      </div>
      <div style={{ display: "flex", gap: 16, maxWidth: "95vw", maxHeight: "85vh", overflow: "auto" }}>
        {files.map((f) => (
          <div key={f.id} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
            <img
              src={exportUrl(`/files/${f.id}/thumbnail`, { size: "large" })}
              alt=""
              style={{ maxWidth: "90vw", maxHeight: "75vh", objectFit: "contain", borderRadius: 4 }}
            />
            <span className="faint" style={{ color: "#ddd" }} title={f.relative_path}>
              {f.relative_path}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function CompareMatrix({ fileIds, onClose }: Props) {
  const [referenceId, setReferenceId] = useState<string>(fileIds[0]);
  const [hideIdentical, setHideIdentical] = useState(false);
  const [keepIds, setKeepIds] = useState<string[]>([]);
  const [qualityProfile, setQualityProfile] = useState("default");
  const [focusFile, setFocusFile] = useState<FileEntry | null>(null);

  const profilesQuery = useQuery({
    queryKey: ["quality-profiles"],
    queryFn: () => api.get<QualityProfile[]>("/comparisons/quality-profiles"),
  });

  const mutation = useMutation({
    mutationFn: () =>
      api.post<ComparisonResult>("/comparisons", {
        file_ids: fileIds,
        reference_file_id: referenceId,
        chosen_keep_file_ids: keepIds,
        quality_profile: qualityProfile,
      }),
  });

  useEffect(() => {
    mutation.mutate();
    // Nur beim ersten Rendern dieser festen Dateiauswahl ausführen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  // Ohne das scrollt ein Mausrad über dem Overlay (sobald dessen eigener
  // Inhalt an seinem Rand ankommt) die dahinterliegende Hauptseite statt
  // des Dialogs selbst — der Dialog liegt zwar visuell darüber, bleibt aber
  // ohne diese Sperre nicht der einzige scrollbare Bereich der Seite.
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);

  function recompute(nextReference = referenceId, nextKeep = keepIds, nextProfile = qualityProfile) {
    setReferenceId(nextReference);
    setKeepIds(nextKeep);
    setQualityProfile(nextProfile);
    mutation.mutate();
  }

  function toggleKeep(id: string) {
    const next = keepIds.includes(id) ? keepIds.filter((x) => x !== id) : [...keepIds, id];
    recompute(referenceId, next);
  }

  const result = mutation.data;

  const sections: { title: string; rows: Row[] }[] = [
    {
      title: "Vorschau",
      rows: [
        {
          label: "Bild/Frame",
          alwaysShow: true,
          render: (f) => <ThumbnailCell file={f} onOpen={setFocusFile} />,
        },
      ],
    },
    {
      title: "Identität",
      rows: [
        {
          label: "Titel (erkannt)",
          render: (f) =>
            f.media?.title_guess
              ? `${f.media.title_guess}${f.media.year_guess ? ` (${f.media.year_guess})` : ""} — unbestätigt`
              : FAINT("—"),
        },
        {
          label: "Edition (Hinweis)",
          render: (f) => f.media?.edition_raw ?? FAINT("—"),
        },
        {
          label: "Staffel/Episode",
          render: (f) =>
            f.media?.season !== null && f.media?.season !== undefined && f.media?.episode !== null && f.media?.episode !== undefined
              ? `S${String(f.media.season).padStart(2, "0")}E${String(f.media.episode).padStart(2, "0")}${f.media.is_special ? " (Special)" : ""}`
              : FAINT("—"),
        },
        { label: "Provider-ID", render: () => FAINT("noch nicht verfügbar (Phase C)") },
      ],
    },
    {
      title: "Speicher",
      rows: [
        { label: "Pfad", render: (f) => <span className="path">{f.relative_path}</span> },
        { label: "Root", render: (f) => f.root_label },
        { label: "Größe", render: (f) => formatBytes(f.size_bytes) },
        { label: "Belegte Bytes", render: () => FAINT("nicht verfügbar (abhängig vom Dateisystem)") },
        { label: "Vollhash", render: (f) => <span className="path">{f.full_hash ?? "—"}</span> },
        { label: "Zustand", render: (f) => f.state },
        { label: "Geändert am", render: (f) => formatDateTime(f.modified_at) },
        { label: "Zuletzt gesehen", render: (f) => formatDateTime(f.last_seen_at) },
      ],
    },
    {
      title: "Technische Eigenschaften",
      rows: [
        { label: "Medienart", render: (f) => f.media_type },
        { label: "Auflösung", render: (f) => mediaCell(f, ["video", "image"], (m) => (m.width && m.height ? `${m.width}×${m.height}` : null)) },
        { label: "Bildrate", render: (f) => mediaCell(f, ["video"], (m) => (m.fps_num && m.fps_den ? `${(m.fps_num / m.fps_den).toFixed(2)} fps` : null)) },
        { label: "Video-Codec", render: (f) => mediaCell(f, ["video"], (m) => m.video_codec) },
        { label: "Container", render: (f) => mediaCell(f, ["video"], (m) => m.container) },
        { label: "Bitrate", render: (f) => mediaCell(f, ["video", "audio"], (m) => (m.bitrate_bps ? `${(m.bitrate_bps / 1000).toFixed(0)} kbps` : null)) },
        { label: "HDR", render: (f) => mediaCell(f, ["video"], (m) => m.hdr_hint ?? "sdr") },
        { label: "Bittiefe", render: (f) => mediaCell(f, ["video", "audio"], (m) => (m.bit_depth ? `${m.bit_depth} bit` : null)) },
        { label: "Audio-Codec", render: (f) => mediaCell(f, ["video", "audio"], (m) => m.audio_codec) },
        { label: "Audio-Kanäle", render: (f) => mediaCell(f, ["video", "audio"], (m) => m.audio_channels?.toString() ?? null) },
        { label: "Tonsprachen", render: (f) => mediaCell(f, ["video"], (m) => (m.audio_languages.length ? m.audio_languages.join(", ") : "keine erkannt")) },
        { label: "Untertitel", render: (f) => mediaCell(f, ["video"], (m) => (m.subtitle_languages.length ? m.subtitle_languages.join(", ") : "keine")) },
        { label: "Dauer", render: (f) => mediaCell(f, ["video", "audio"], (m) => (m.duration_ms ? `${(m.duration_ms / 60000).toFixed(1)} min` : null)) },
        { label: "Bildformat", render: (f) => mediaCell(f, ["image"], (m) => m.image_format) },
        { label: "Transparenz", render: (f) => mediaCell(f, ["image"], (m) => (m.has_alpha === null ? null : m.has_alpha ? "ja" : "nein")) },
        { label: "Animiert", render: (f) => mediaCell(f, ["image"], (m) => (m.is_animated === null ? null : m.is_animated ? "ja" : "nein")) },
        { label: "EXIF-Aufnahmedatum", render: (f) => mediaCell(f, ["image"], (m) => (m.exif_taken_at ? formatDateTime(m.exif_taken_at) : null)) },
        { label: "Abtastrate", render: (f) => mediaCell(f, ["audio"], (m) => (m.sample_rate_hz ? `${m.sample_rate_hz} Hz` : null)) },
        { label: "Verlustfrei", render: (f) => mediaCell(f, ["audio"], (m) => (m.lossless === null ? null : m.lossless ? "ja" : "nein")) },
      ],
    },
    {
      title: "Metadatenquellen",
      rows: [
        { label: "Quelle (technische Metadaten)", render: (f) => (f.media ? (f.media.source === "ffprobe" ? "ffprobe" : "Pillow (Bild)") : FAINT("—")) },
        {
          label: "Quelle (Titel-/Jahreserkennung)",
          render: (f) =>
            f.media?.title_guess_source === "parent_folder"
              ? "Ordnername"
              : f.media?.title_guess_source === "filename"
                ? "Dateiname"
                : FAINT("—"),
        },
        { label: "Jellyfin/externe Anbieter", render: () => FAINT("noch nicht verfügbar (Phase C)") },
      ],
    },
    {
      title: "Evidenz",
      rows: [
        {
          label: "Kategorie",
          alwaysShow: true,
          render: (_f, cf) =>
            cf.is_reference ? (
              FAINT("Referenz")
            ) : cf.match_category ? (
              <span className={`badge ${cf.match_category === "name_conflict" ? "warn" : ""}`}>
                {CATEGORY_LABELS[cf.match_category] ?? cf.match_category}
              </span>
            ) : (
              FAINT("Kein direkter Treffer indiziert")
            ),
        },
        {
          label: "Einzelbelege",
          alwaysShow: true,
          render: (_f, cf) =>
            cf.is_reference
              ? FAINT("Referenz")
              : cf.evidence_vs_reference.length === 0
                ? FAINT("—")
                : cf.evidence_vs_reference.map((e, i) => (
                    <div key={i} className="faint">
                      {EVIDENCE_LABELS[e.type] ?? e.type}: {String(e.value ?? e.relation ?? "")}
                    </div>
                  )),
        },
        {
          label: "Konflikte",
          alwaysShow: true,
          render: (_f, cf) =>
            cf.match_conflicts.length === 0
              ? FAINT("keine")
              : cf.match_conflicts.map((c, i) => (
                  <div key={i} className="badge warn" style={{ marginBottom: 2 }}>
                    ⚠ {c.type}
                  </div>
                )),
        },
        {
          label: "Zuletzt bewertet",
          render: (_f, cf) => (
            <>
              {cf.match_evaluated_at ? formatDateTime(cf.match_evaluated_at) : FAINT("—")}
              {cf.match_stale && <span className="badge warn" style={{ marginLeft: 6 }}>veraltet</span>}
            </>
          ),
        },
      ],
    },
    {
      title: "Bewertung",
      rows: [
        {
          label: "Qualitätsbewertung",
          alwaysShow: true,
          render: (_f, cf) => {
            if (cf.quality_results.length === 0) return FAINT("Keine gemeinsamen technischen Kriterien");
            const counts = cf.quality_results.reduce<Record<string, number>>((acc, r) => {
              acc[r.verdict] = (acc[r.verdict] ?? 0) + 1;
              return acc;
            }, {});
            return (
              <>
                <div className="faint" style={{ marginBottom: 4 }}>
                  {counts.vorteil ?? 0} Vorteile · {counts.nachteil ?? 0} Nachteile · {counts.hinweis ?? 0} Hinweise ·{" "}
                  {counts.nicht_vergleichbar ?? 0} nicht vergleichbar
                </div>
                {cf.quality_results.map((r) => (
                  <div key={r.criterion_key}>
                    {VERDICT_MARKERS[r.verdict] ?? "•"} {r.label}: {r.value_display}{" "}
                    <span className="faint">({VERDICT_LABELS[r.verdict] ?? r.verdict})</span>
                  </div>
                ))}
              </>
            );
          },
        },
        {
          label: "Behalten (hypothetisch)",
          alwaysShow: true,
          render: (f) => (
            <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input type="checkbox" checked={keepIds.includes(f.id)} onChange={() => toggleKeep(f.id)} />
              Behalten
            </label>
          ),
        },
      ],
    },
  ];

  function rowIsIdentical(row: Row): boolean {
    if (!result) return false;
    const values = result.files.map((cf) => row.render(cf.file, cf));
    try {
      const first = JSON.stringify(values[0]);
      return values.every((v) => JSON.stringify(v) === first);
    } catch {
      // Manche Zellen rendern React-Elemente, die sich nicht sicher in JSON
      // umwandeln lassen (z. B. Eingabefelder mit Event-Handlern). In dem
      // Fall lieber konservativ als "unterschiedlich" werten (Zeile bleibt
      // sichtbar/markiert) statt die ganze Vergleichsmatrix abstürzen zu lassen.
      return false;
    }
  }

  return (
    <>
    <div
      role="dialog"
      aria-modal="true"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 1000,
        background: "rgba(0, 0, 0, 0.65)",
        display: "flex",
        justifyContent: "center",
        alignItems: "flex-start",
        padding: "32px 16px",
        overflowY: "auto",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
    <div className="card" style={{ maxWidth: 1100, width: "100%", margin: 0 }}>
      <div className="page-header" style={{ marginBottom: 10 }}>
        <div>
          <p className="section-title" style={{ margin: 0 }}>
            Vergleichsmatrix ({fileIds.length} Dateien)
          </p>
          {result?.stale && <span className="badge warn">Daten ggf. veraltet — erneut analysieren</span>}
        </div>
        <button className="btn btn-secondary btn-small" onClick={onClose}>
          Schließen
        </button>
      </div>

      <div className="toolbar">
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="ref-select">Referenzdatei</label>
          <select id="ref-select" value={referenceId} onChange={(e) => recompute(e.target.value)}>
            {fileIds.map((id) => (
              <option key={id} value={id}>
                {id}
              </option>
            ))}
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="quality-profile-select">Behaltensprofil</label>
          <select
            id="quality-profile-select"
            value={qualityProfile}
            onChange={(e) => recompute(referenceId, keepIds, e.target.value)}
          >
            {(profilesQuery.data ?? []).map((p) => (
              <option key={p.id} value={p.id} title={p.description}>
                {p.label}
              </option>
            ))}
          </select>
        </div>
        <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <input type="checkbox" checked={hideIdentical} onChange={(e) => setHideIdentical(e.target.checked)} />
          Nur Unterschiede
        </label>
      </div>
      {profilesQuery.data && (
        <p className="faint" style={{ marginTop: -4 }}>
          {profilesQuery.data.find((p) => p.id === qualityProfile)?.description}
        </p>
      )}

      {mutation.isPending && <LoadingState label="Vergleich wird berechnet…" />}
      {mutation.isError && <ErrorBanner error={mutation.error} />}

      {result && (
        <div className="compare-matrix">
          <table>
            <thead>
              <tr>
                <th className="row-label">Merkmal</th>
                {result.files.map((cf) => (
                  <th key={cf.file.id}>
                    {cf.file.relative_path.split("/").pop()}
                    {cf.is_reference && <span className="badge accent" style={{ marginLeft: 6 }}>Referenz</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sections.map((section) => {
                const visibleRows = section.rows.filter((row) => row.alwaysShow || !hideIdentical || !rowIsIdentical(row));
                if (visibleRows.length === 0) return null;
                return (
                  <Fragment key={section.title}>
                    <tr>
                      <th className="row-label" colSpan={result.files.length + 1} style={{ textAlign: "left" }}>
                        {section.title}
                      </th>
                    </tr>
                    {visibleRows.map((row) => {
                      const identical = rowIsIdentical(row);
                      return (
                        <tr key={row.label}>
                          <th className="row-label">{row.label}</th>
                          {result.files.map((cf) => (
                            <td key={cf.file.id} className={!identical ? "diff" : undefined}>
                              {row.render(cf.file, cf)}
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {result && (
        <div className="card" style={{ marginTop: 12 }}>
          <p>
            Logische Gesamtgröße: <strong>{formatBytes(result.logical_total_bytes)}</strong>
          </p>
          <p>
            Hypothetisches Sparpotenzial:{" "}
            <strong>
              {result.hypothetical_saving_bytes === null
                ? "Erst nach Behaltensauswahl"
                : formatBytes(result.hypothetical_saving_bytes)}
            </strong>
          </p>
          <p className="faint">Rein hypothetische Berechnung im App-Index. Es wird keine Mediendatei verändert.</p>
        </div>
      )}
    </div>
    </div>
    {focusFile && result && (
      <ImageFocusOverlay
        file={focusFile}
        allFiles={result.files.map((cf) => cf.file)}
        onClose={() => setFocusFile(null)}
      />
    )}
    </>
  );
}
