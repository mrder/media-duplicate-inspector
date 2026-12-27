import { useEffect, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ComparisonResult, FileEntry } from "../api/types";
import { ErrorBanner, LoadingState } from "./Feedback";
import { formatBytes, formatDateTime } from "../utils/format";

interface Props {
  fileIds: string[];
  onClose: () => void;
}

export default function CompareMatrix({ fileIds, onClose }: Props) {
  const [referenceId, setReferenceId] = useState<string>(fileIds[0]);
  const [hideIdentical, setHideIdentical] = useState(false);
  const [keepIds, setKeepIds] = useState<string[]>([]);

  const mutation = useMutation({
    mutationFn: () =>
      api.post<ComparisonResult>("/comparisons", {
        file_ids: fileIds,
        reference_file_id: referenceId,
        chosen_keep_file_ids: keepIds,
      }),
  });

  useEffect(() => {
    mutation.mutate();
    // Nur beim ersten Rendern dieser festen Dateiauswahl ausführen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function recompute(nextReference = referenceId, nextKeep = keepIds) {
    setReferenceId(nextReference);
    setKeepIds(nextKeep);
    mutation.mutate();
  }

  function toggleKeep(id: string) {
    const next = keepIds.includes(id) ? keepIds.filter((x) => x !== id) : [...keepIds, id];
    recompute(referenceId, next);
  }

  const result = mutation.data;

  const rows: { label: string; render: (f: FileEntry, isRef: boolean, idx: number) => ReactNode }[] = [
    { label: "Pfad", render: (f) => <span className="path">{f.relative_path}</span> },
    { label: "Root", render: (f) => f.root_label },
    { label: "Größe", render: (f) => formatBytes(f.size_bytes) },
    { label: "Medienart", render: (f) => f.media_type },
    { label: "Vollhash", render: (f) => <span className="path">{f.full_hash ?? "—"}</span> },
    { label: "Zustand", render: (f) => f.state },
    { label: "Zuletzt gesehen", render: (f) => formatDateTime(f.last_seen_at) },
    {
      label: "Behalten (hypothetisch)",
      render: (f) => (
        <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
          <input type="checkbox" checked={keepIds.includes(f.id)} onChange={() => toggleKeep(f.id)} />
          Behalten
        </label>
      ),
    },
  ];

  function rowIsIdentical(renderFn: (f: FileEntry, isRef: boolean, idx: number) => ReactNode): boolean {
    if (!result) return false;
    const values = result.files.map((cf, idx) => renderFn(cf.file, cf.is_reference, idx));
    return values.every((v) => JSON.stringify(v) === JSON.stringify(values[0]));
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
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
        <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <input type="checkbox" checked={hideIdentical} onChange={(e) => setHideIdentical(e.target.checked)} />
          Nur Unterschiede
        </label>
      </div>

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
              {rows.map((row) => {
                const identical = rowIsIdentical(row.render);
                if (hideIdentical && identical) return null;
                return (
                  <tr key={row.label}>
                    <th className="row-label">{row.label}</th>
                    {result.files.map((cf, idx) => (
                      <td key={cf.file.id} className={!identical ? "diff" : undefined}>
                        {row.render(cf.file, cf.is_reference, idx)}
                      </td>
                    ))}
                  </tr>
                );
              })}
              <tr>
                <th className="row-label">Belege zur Referenz</th>
                {result.files.map((cf) => (
                  <td key={cf.file.id}>
                    {cf.is_reference ? (
                      <span className="faint">Referenz</span>
                    ) : cf.evidence_vs_reference.length === 0 ? (
                      <span className="faint">Kein direkter Treffer indiziert</span>
                    ) : (
                      cf.evidence_vs_reference.map((ev, i) => (
                        <div key={i} className="faint">
                          {ev.type}: {ev.relation}
                        </div>
                      ))
                    )}
                  </td>
                ))}
              </tr>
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
  );
}
