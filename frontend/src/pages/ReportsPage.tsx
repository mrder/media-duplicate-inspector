import { Fragment, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, exportUrl } from "../api/client";
import type { Job, MatchesPageData, ScanErrorEntry } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import { formatDateTime } from "../utils/format";
import { CATEGORY_LABELS } from "../utils/evidenceLabels";

const RECENT_LIMIT = 10;

function JobErrorsInline({ jobId }: { jobId: string }) {
  const { data } = useQuery({
    queryKey: ["job-errors", jobId],
    queryFn: () => api.get<ScanErrorEntry[]>(`/jobs/${jobId}/errors`),
  });
  if (!data || data.length === 0) return null;
  return (
    <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
      {data.map((e) => (
        <li key={e.id} className="faint">
          [{e.stage}/{e.code}] {e.relative_path ?? "(Root)"}: {e.message}
        </li>
      ))}
    </ul>
  );
}

function RecentScansSection() {
  const [expanded, setExpanded] = useState<string | null>(null);
  const jobsQuery = useQuery({
    queryKey: ["reports-recent-jobs"],
    queryFn: () => api.get<Job[]>("/jobs", { limit: RECENT_LIMIT }),
  });

  if (jobsQuery.isLoading) return <LoadingState />;
  if (jobsQuery.error) return <ErrorBanner error={jobsQuery.error} />;
  const jobs = jobsQuery.data ?? [];
  if (jobs.length === 0) return <EmptyState>Noch keine Scans gelaufen.</EmptyState>;

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th>Gestartet</th>
            <th>Profil</th>
            <th>Status</th>
            <th>Analyse abgeschlossen?</th>
            <th className="num">Entdeckt</th>
            <th className="num">Verarbeitet</th>
            <th className="num">Fehler</th>
            <th>Filter</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => {
            const done = ["completed", "completed_with_errors", "failed", "canceled"].includes(job.state);
            const hasErrors = (job.progress.errors ?? 0) > 0;
            return (
              <Fragment key={job.id}>
                <tr
                  className={hasErrors ? "group-row" : undefined}
                  onClick={hasErrors ? () => setExpanded(expanded === job.id ? null : job.id) : undefined}
                  style={hasErrors ? { cursor: "pointer" } : undefined}
                >
                  <td>{formatDateTime(job.created_at)}</td>
                  <td>{job.profile}</td>
                  <td>
                    <StatusBadge status={job.state} />
                  </td>
                  <td>{done ? "Ja" : "Noch laufend"}</td>
                  <td className="num">{job.progress.discovered ?? 0}</td>
                  <td className="num">{job.progress.processed ?? 0}</td>
                  <td className="num">{job.progress.errors ?? 0}</td>
                  <td className="faint">
                    {Object.keys(job.filters).length > 0
                      ? Object.entries(job.filters)
                          .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join("/") : v}`)
                          .join(" · ")
                      : "Keine"}
                  </td>
                </tr>
                {hasErrors && expanded === job.id && (
                  <tr className="member-row">
                    <td colSpan={8}>
                      <p className="section-title" style={{ marginBottom: 0 }}>
                        Fehler
                      </p>
                      <JobErrorsInline jobId={job.id} />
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

function RecentMatchChangesSection() {
  const matchesQuery = useQuery({
    queryKey: ["reports-recent-matches"],
    queryFn: () =>
      api.get<MatchesPageData>("/matches", {
        sort: "evaluated_at",
        sort_direction: "desc",
        limit: RECENT_LIMIT,
      }),
  });

  if (matchesQuery.isLoading) return <LoadingState />;
  if (matchesQuery.error) return <ErrorBanner error={matchesQuery.error} />;
  const items = matchesQuery.data?.items ?? [];
  if (items.length === 0) return <EmptyState>Noch keine Treffer bewertet.</EmptyState>;

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th>Bewertet am</th>
            <th>Methode</th>
            <th>Kategorie</th>
            <th>Datei A</th>
            <th>Datei B</th>
            <th>Veraltet?</th>
          </tr>
        </thead>
        <tbody>
          {items.map((m) => (
            <tr key={m.id}>
              <td>{formatDateTime(m.evaluated_at)}</td>
              <td>{m.method === "name_fuzzy" ? "Namensähnlichkeit" : "Exakter Hash"}</td>
              <td>
                <span className={`badge ${m.category === "name_conflict" ? "warn" : m.category === "name_strong" ? "ok" : ""}`}>
                  {CATEGORY_LABELS[m.category] ?? m.category}
                </span>
              </td>
              <td className="path" title={m.left_relative_path}>
                {m.left_root_label}/{m.left_relative_path}
              </td>
              <td className="path" title={m.right_relative_path}>
                {m.right_root_label}/{m.right_relative_path}
              </td>
              <td>{m.stale ? "Ja — neu prüfen" : "Nein"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ReportsPage() {
  return (
    <div>
      <h1>Berichte</h1>
      <p className="faint" style={{ marginTop: -6 }}>
        Letzte Scans, Fehler und Trefferänderungen im Überblick. Die Exporte berücksichtigen den jeweils aktiven
        Filter, nicht nur die aktuelle Seite, und enthalten keine sensiblen GPS-EXIF- oder Schlüsselwerte.
      </p>

      <div className="card">
        <p className="section-title">Letzte Scans</p>
        <RecentScansSection />
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <p className="section-title">Zuletzt geänderte Treffer</p>
        <RecentMatchChangesSection />
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <p className="section-title">Exporte</p>
        <p className="faint" style={{ marginTop: -6 }}>
          Vollständiger CSV-Export mit Datum, Root, Analyse-/Algorithmusversion, Abschlussstatus, Evidenz, Konflikten
          und Review-Status. Vorschau im Editor/Excel empfohlen; Datei wird lokal heruntergeladen, nichts wird an
          Dritte gesendet.
        </p>
        <div className="chip-group">
          <a className="btn btn-secondary" href={exportUrl("/exports/matches")}>
            Export: Exakte Duplikate (Gruppen)
          </a>
          <a className="btn btn-secondary" href={exportUrl("/exports/matches", { method: "name_fuzzy" })}>
            Export: Namens-Kandidaten
          </a>
        </div>
      </div>
    </div>
  );
}
