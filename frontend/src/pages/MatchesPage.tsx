import { Fragment, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, exportUrl } from "../api/client";
import type { GroupDetail, GroupEntry, GroupsPage } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import CompareMatrix from "../components/CompareMatrix";
import { formatBytes } from "../utils/format";

const PAGE_SIZE = 20;

function ReviewForm({ group, onSaved }: { group: GroupDetail; onSaved: () => void }) {
  const [status, setStatus] = useState(group.review?.status ?? "open");
  const [note, setNote] = useState(group.review?.note ?? "");
  const [keepIds, setKeepIds] = useState<string[]>(group.review?.chosen_keep_file_ids ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleKeep(id: string) {
    setKeepIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.put(`/reviews/group/${group.id}`, { status, note, chosen_keep_file_ids: keepIds });
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Review konnte nicht gespeichert werden.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <p className="section-title">Review</p>
      {error && <div className="error-banner">{error}</div>}
      <div className="field">
        <label htmlFor="review-status">Status</label>
        <select id="review-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="open">Offen</option>
          <option value="reviewed">Geprüft</option>
          <option value="intentional_variant">Absichtliche Variante</option>
          <option value="not_duplicate">Kein Duplikat</option>
        </select>
      </div>
      <div className="field">
        <label>Hypothetisch behalten</label>
        <div className="chip-group">
          {group.members.map((m) => (
            <label key={m.file.id} style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input type="checkbox" checked={keepIds.includes(m.file.id)} onChange={() => toggleKeep(m.file.id)} />
              {m.file.relative_path.split("/").pop()}
            </label>
          ))}
        </div>
      </div>
      <div className="field">
        <label htmlFor="review-note">Notiz</label>
        <textarea id="review-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} style={{ width: "100%" }} />
      </div>
      <button className="btn" disabled={busy} onClick={() => void save()}>
        {busy ? "Speichert…" : "Review speichern"}
      </button>
      <p className="faint" style={{ marginTop: 8 }}>
        Rein informativ im App-Index. Es wird keine Mediendatei gelöscht, verschoben oder umbenannt.
      </p>
    </div>
  );
}

function GroupDetailPanel({
  groupId,
  selected,
  onToggleSelect,
}: {
  groupId: string;
  selected: Set<string>;
  onToggleSelect: (id: string) => void;
}) {
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["group-detail", groupId],
    queryFn: () => api.get<GroupDetail>(`/groups/${groupId}`),
  });

  if (isLoading) return <LoadingState />;
  if (error) return <ErrorBanner error={error} />;
  if (!data) return null;

  return (
    <div>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th></th>
              <th>Pfad</th>
              <th>Root</th>
              <th className="num">Größe</th>
              <th>Hash</th>
              <th>Zustand</th>
            </tr>
          </thead>
          <tbody>
            {data.members.map((m) => (
              <tr key={m.file.id}>
                <td>
                  <input type="checkbox" checked={selected.has(m.file.id)} onChange={() => onToggleSelect(m.file.id)} />
                </td>
                <td className="path">{m.file.relative_path}</td>
                <td>{m.file.root_label}</td>
                <td className="num">{formatBytes(m.file.size_bytes)}</td>
                <td className="path">{m.file.full_hash?.slice(0, 16) ?? "—"}…</td>
                <td>
                  <StatusBadge status={m.file.state} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card" style={{ marginTop: 10 }}>
        <p className="section-title">Belege</p>
        {data.matches.length === 0 ? (
          <p className="faint">Keine Paarbelege.</p>
        ) : (
          data.matches.map((m) => (
            <div key={m.id} className="faint" style={{ marginBottom: 4 }}>
              {m.evidence.map((e) => `${e.type}: ${e.relation}`).join(" · ")}
              {m.stale && <span className="badge warn" style={{ marginLeft: 6 }}>veraltet</span>}
            </div>
          ))
        )}
      </div>

      <div style={{ marginTop: 10 }}>
        <ReviewForm
          group={data}
          onSaved={() => {
            void refetch();
            void queryClient.invalidateQueries({ queryKey: ["groups"] });
          }}
        />
      </div>
    </div>
  );
}

export default function MatchesPage() {
  const [reviewStatus, setReviewStatus] = useState("");
  const [sort, setSort] = useState<"total_bytes" | "member_count" | "updated_at">("total_bytes");
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [compareOpen, setCompareOpen] = useState(false);

  const groupsQuery = useQuery({
    queryKey: ["groups", reviewStatus, sort, offset],
    queryFn: () =>
      api.get<GroupsPage>("/groups", {
        group_type: "exact_duplicate",
        review_status: reviewStatus || undefined,
        sort,
        sort_direction: "desc",
        limit: PAGE_SIZE,
        offset,
      }),
  });

  function toggleSelect(id: string) {
    setSelected((cur) => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else if (next.size < 6) next.add(id);
      return next;
    });
  }

  const page = groupsQuery.data?.page;
  const groups: GroupEntry[] = groupsQuery.data?.items ?? [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Treffer</h1>
          <p>
            Exakte Duplikatgruppen aus Vollhash-Vergleich. Wähle 2–6 Dateien aus, um eine Vergleichsmatrix zu öffnen.
          </p>
        </div>
        <a className="btn btn-secondary" href={exportUrl("/exports/matches", { review_status: reviewStatus || undefined })}>
          CSV-Export (gefiltert)
        </a>
      </div>

      <div className="toolbar">
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="m-review">Review-Status</label>
          <select
            id="m-review"
            value={reviewStatus}
            onChange={(e) => {
              setReviewStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Alle</option>
            <option value="open">Offen</option>
            <option value="reviewed">Geprüft</option>
            <option value="intentional_variant">Absichtliche Variante</option>
            <option value="not_duplicate">Kein Duplikat</option>
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="m-sort">Sortierung</label>
          <select id="m-sort" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
            <option value="total_bytes">Logisches Potenzial</option>
            <option value="member_count">Anzahl Dateien</option>
            <option value="updated_at">Zuletzt aktualisiert</option>
          </select>
        </div>
        <button className="btn" disabled={selected.size < 2} onClick={() => setCompareOpen(true)}>
          Vergleichsmatrix öffnen ({selected.size})
        </button>
        {selected.size > 0 && (
          <button className="btn btn-secondary" onClick={() => setSelected(new Set())}>
            Auswahl leeren
          </button>
        )}
      </div>

      {groupsQuery.error && <ErrorBanner error={groupsQuery.error} />}
      {groupsQuery.isLoading && <LoadingState />}

      {groupsQuery.data && groups.length === 0 && (
        <EmptyState>
          Keine Treffergruppen gefunden. Entweder wurde noch kein Scan abgeschlossen, oder es wurden noch keine
          exakten Duplikate gefunden.
        </EmptyState>
      )}

      {groups.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Gruppe</th>
                <th>Trefferart</th>
                <th className="num">Dateien</th>
                <th className="num">Summe</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((g) => (
                <Fragment key={g.id}>
                  <tr className="group-row" onClick={() => setExpanded(expanded === g.id ? null : g.id)}>
                    <td>Gruppe {g.stable_key.slice(0, 14)}…</td>
                    <td>Gleicher Inhalt (Vollhash)</td>
                    <td className="num">{g.member_count}</td>
                    <td className="num">{formatBytes(g.logical_total_bytes)}</td>
                    <td>
                      <StatusBadge status={g.review_status} />
                    </td>
                  </tr>
                  {expanded === g.id && (
                    <tr className="member-row">
                      <td colSpan={5}>
                        <GroupDetailPanel groupId={g.id} selected={selected} onToggleSelect={toggleSelect} />
                      </td>
                    </tr>
                  )}
                </Fragment>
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

      {compareOpen && selected.size >= 2 && (
        <CompareMatrix fileIds={Array.from(selected)} onClose={() => setCompareOpen(false)} />
      )}
    </div>
  );
}
