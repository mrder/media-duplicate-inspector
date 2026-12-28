import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { DashboardInfo } from "../api/types";
import { ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import { formatBytes, formatDateTime } from "../utils/format";

export default function DashboardPage() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<DashboardInfo>("/dashboard"),
    refetchInterval: 5000,
  });

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Übersicht</h1>
          <p>Aktueller Indexstand, Trefferlage und Root-Status aus den echten Scandaten.</p>
        </div>
      </div>

      {error && <ErrorBanner error={error} />}
      {isLoading && <LoadingState />}

      {data && !data.setup_complete && (
        <div className="card">
          <p>Setup ist noch nicht abgeschlossen.</p>
        </div>
      )}

      {data && data.setup_complete && (
        <>
          {data.indexed_files === 0 && !data.active_job ? (
            <div className="card empty-state">
              <p>Noch keine Dateien indexiert. Richte zuerst eine Scan-Wurzel ein und starte einen Scan.</p>
              <Link className="btn" to="/scans">
                Zur Scan-Seite
              </Link>
            </div>
          ) : (
            <div className="grid grid-stats">
              <div className="stat-tile">
                <div className="label">Indexierte Dateien</div>
                <div className="value">{data.indexed_files.toLocaleString("de-DE")}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Logische Datenmenge</div>
                <div className="value">{formatBytes(data.logical_bytes)}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Exakte Duplikatgruppen</div>
                <div className="value">{data.exact_duplicate_groups.toLocaleString("de-DE")}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Geschätztes Einsparpotenzial</div>
                <div className="value">{formatBytes(data.estimated_saving_bytes)}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Offene Reviews</div>
                <div className="value">{data.open_reviews.toLocaleString("de-DE")}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Leere Dateien</div>
                <div className="value">{data.empty_files.toLocaleString("de-DE")}</div>
              </div>
              <div className="stat-tile">
                <div className="label">Letzter abgeschlossener Scan</div>
                <div className="value" style={{ fontSize: 15 }}>
                  {formatDateTime(data.last_completed_job_at)}
                </div>
              </div>
            </div>
          )}

          {data.indexed_files > 0 && (
            <p className="faint" style={{ marginTop: -4 }}>
              Geschätztes Einsparpotenzial: Summe über alle noch offenen (nicht geprüften) exakten
              Duplikatgruppen, ein Exemplar je Gruppe hypothetisch behalten. Rein hypothetische Berechnung im
              App-Index, keine echte Speicherplatzmessung und keine Dateiänderung.
            </p>
          )}

          {data.active_job && (
            <div className="card">
              <p className="section-title">Aktiver Job</p>
              <p>
                <StatusBadge status={data.active_job.state} /> · Stufe {data.active_job.stage} ·{" "}
                {data.active_job.progress.processed ?? 0} verarbeitet,{" "}
                {data.active_job.progress.errors ?? 0} Fehler
              </p>
              <Link to="/scans">Zur Jobübersicht →</Link>
            </div>
          )}

          <div className="card">
            <p className="section-title">Root-Status</p>
            {data.root_status.length === 0 ? (
              <p className="muted">Noch keine Scan-Wurzel konfiguriert.</p>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Label</th>
                      <th>Container-Pfad</th>
                      <th>Status</th>
                      <th>Aktiviert</th>
                      <th>Zuletzt geprüft</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.root_status.map((r) => (
                      <tr key={r.id}>
                        <td>{r.label}</td>
                        <td className="path">{r.container_path}</td>
                        <td>
                          <StatusBadge status={r.validation_status} />
                        </td>
                        <td>{r.enabled ? "Ja" : "Nein"}</td>
                        <td>{formatDateTime(r.last_validated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div style={{ marginTop: 10 }}>
              <Link to="/scans">Wurzeln verwalten →</Link>
            </div>
          </div>
          <div style={{ marginTop: 10 }}>
            <button className="btn-secondary btn" onClick={() => void refetch()}>
              Aktualisieren
            </button>
          </div>
        </>
      )}
    </div>
  );
}
