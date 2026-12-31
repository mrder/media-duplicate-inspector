import { Fragment, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, exportUrl } from "../api/client";
import type {
  CleanupStatus,
  GroupDetail,
  GroupEntry,
  GroupsPage,
  MatchEntry,
  MatchesPageData,
  QuarantinePlan,
  QuarantineResult,
} from "../api/types";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "../components/Feedback";
import CompareMatrix from "../components/CompareMatrix";
import { formatBytes, formatDateTime } from "../utils/format";
import { CATEGORY_LABELS, EVIDENCE_LABELS } from "../utils/evidenceLabels";

const PAGE_SIZE = 20;

function PairReviewForm({ match, onSaved }: { match: MatchEntry; onSaved: () => void }) {
  const [status, setStatus] = useState("open");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.put(`/reviews/pair/${match.id}`, { status, note, chosen_keep_file_ids: [] });
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Review konnte nicht gespeichert werden.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      {error && <span className="error-banner">{error}</span>}
      <select value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="open">Offen</option>
        <option value="reviewed">Geprüft</option>
        <option value="intentional_variant">Absichtliche Variante</option>
        <option value="not_duplicate">Kein Duplikat</option>
      </select>
      <input
        placeholder="Notiz (optional)"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        style={{ flex: 1, minWidth: 160 }}
      />
      <button className="btn btn-secondary btn-small" disabled={busy} onClick={() => void save()}>
        {busy ? "Speichert…" : "Review speichern"}
      </button>
    </div>
  );
}

function NameCandidatesCard() {
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState<"evaluated_at" | "name_score">("evaluated_at");
  const [offset, setOffset] = useState(0);
  const [compareIds, setCompareIds] = useState<string[] | null>(null);
  const queryClient = useQueryClient();

  const matchesQuery = useQuery({
    queryKey: ["name-matches", category, sort, offset],
    queryFn: () =>
      api.get<MatchesPageData>("/matches", {
        method: "name_fuzzy",
        category: category || undefined,
        sort,
        sort_direction: "desc",
        limit: PAGE_SIZE,
        offset,
      }),
  });

  const page = matchesQuery.data?.page;
  const items = matchesQuery.data?.items ?? [];

  return (
    <div className="card" style={{ marginTop: 20 }}>
      <p className="section-title">Kandidaten (Namensähnlichkeit)</p>
      <p className="faint" style={{ marginTop: -6, marginBottom: 10 }}>
        Keine exakten Duplikate — nur ähnliche Namen (und, wo vorhanden, Jahr/Dauer) als Hinweis. Die
        Namensähnlichkeit wird als eigener Prozentwert angezeigt, bleibt aber ein Hinweis unter mehreren: Jahr und
        Dauer werden separat ausgewiesen, nie zu einer einzigen Gesamtwertung verrechnet, und nie automatisch als
        Beweis oder zur automatischen Gruppierung/Löschung verwendet — das entscheidest du pro Paar selbst.
        Gruppen werden hier bewusst nicht gebildet, jedes Paar ist ein eigener Beleg.
      </p>
      <div className="toolbar" style={{ marginBottom: 10 }}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="cand-category">Kategorie</label>
          <select
            id="cand-category"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Alle</option>
            <option value="name_strong">Starker Namenshinweis</option>
            <option value="name_candidate">Kandidat</option>
            <option value="name_hint">Nur Namenshinweis</option>
            <option value="name_conflict">Konflikt</option>
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="cand-sort">Sortierung</label>
          <select
            id="cand-sort"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as "evaluated_at" | "name_score");
              setOffset(0);
            }}
          >
            <option value="evaluated_at">Zuletzt bewertet</option>
            <option value="name_score">Namensähnlichkeit (% absteigend)</option>
          </select>
        </div>
        <a
          className="btn btn-secondary"
          style={{ alignSelf: "flex-end" }}
          href={exportUrl("/exports/matches", { method: "name_fuzzy", category: category || undefined })}
        >
          CSV-Export (gefiltert)
        </a>
      </div>

      {matchesQuery.error && <ErrorBanner error={matchesQuery.error} />}
      {matchesQuery.isLoading && <LoadingState />}
      {matchesQuery.data && items.length === 0 && (
        <EmptyState>Keine Namens-Kandidaten gefunden (oder noch kein Scan mit Metadatenstufe gelaufen).</EmptyState>
      )}

      {items.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Datei A</th>
                <th>Datei B</th>
                <th>Kategorie</th>
                <th title="Nur ein Hinweis unter mehreren, kein Beweis und keine Gesamtwertung">
                  Namensähnlichkeit
                </th>
                <th>Weitere Belege</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {items.map((m) => (
                <Fragment key={m.id}>
                  <tr>
                    <td className="path" title={m.left_relative_path}>
                      {m.left_root_label}/{m.left_relative_path}
                    </td>
                    <td className="path" title={m.right_relative_path}>
                      {m.right_root_label}/{m.right_relative_path}
                    </td>
                    <td>
                      <span className={`badge ${m.category === "name_conflict" ? "warn" : m.category === "name_strong" ? "ok" : ""}`}>
                        {CATEGORY_LABELS[m.category] ?? m.category}
                      </span>
                    </td>
                    <td>{m.name_score !== null ? `${m.name_score} %` : "–"}</td>
                    <td className="faint">
                      {m.evidence
                        .filter((e) => e.type !== "name_score")
                        .map((e) => `${EVIDENCE_LABELS[e.type] ?? e.type}: ${e.value}`)
                        .join(" · ")}
                      {m.conflicts.length > 0 && (
                        <span style={{ marginLeft: 6 }}>
                          {m.conflicts.map((c) => `⚠ ${c.type}`).join(", ")}
                        </span>
                      )}
                    </td>
                    <td>
                      <button
                        className="btn btn-secondary btn-small"
                        onClick={() => setCompareIds([m.left_file_id, m.right_file_id])}
                      >
                        Vergleichen
                      </button>
                    </td>
                  </tr>
                  <tr>
                    <td colSpan={6} style={{ paddingTop: 0 }}>
                      <PairReviewForm
                        match={m}
                        onSaved={() => void queryClient.invalidateQueries({ queryKey: ["name-matches"] })}
                      />
                    </td>
                  </tr>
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
          <button
            className="btn btn-secondary"
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Weiter
          </button>
        </div>
      )}

      {compareIds && <CompareMatrix fileIds={compareIds} onClose={() => setCompareIds(null)} />}
    </div>
  );
}

const FINGERPRINT_METHODS = [
  { value: "image_phash", label: "Bilder (pHash)" },
  { value: "video_phash", label: "Videos (Frame-pHash)" },
  { value: "audio_chromaprint", label: "Audio (Chromaprint)" },
] as const;

function FingerprintCandidatesCard() {
  const [method, setMethod] = useState<string>("image_phash");
  const [offset, setOffset] = useState(0);
  const [compareIds, setCompareIds] = useState<string[] | null>(null);
  const queryClient = useQueryClient();

  const matchesQuery = useQuery({
    queryKey: ["fingerprint-matches", method, offset],
    queryFn: () =>
      api.get<MatchesPageData>("/matches", {
        method,
        sort: "evaluated_at",
        sort_direction: "desc",
        limit: PAGE_SIZE,
        offset,
      }),
  });

  const page = matchesQuery.data?.page;
  const items = matchesQuery.data?.items ?? [];

  return (
    <div className="card" style={{ marginTop: 20 }}>
      <p className="section-title">Ähnlichkeitstreffer (Fingerprints)</p>
      <p className="faint" style={{ marginTop: -6, marginBottom: 10 }}>
        Kein Namenshinweis nötig — gefunden über Perceptual Hashing auf dem tatsächlichen Bild-/Video-/Audioinhalt
        (Profil "Ähnlichkeitssuche"). Score ist immer nur ein Hinweis, nie ein Beweis für Werkidentität; bei Video
        zeigt die Anzahl übereinstimmender Frames, wie belastbar der Treffer ist, bei Audio warnt ein Konflikt vor
        abweichender Länge trotz ähnlichem Fingerprint.
      </p>
      <div className="toolbar" style={{ marginBottom: 10 }}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="fp-method">Art</label>
          <select
            id="fp-method"
            value={method}
            onChange={(e) => {
              setMethod(e.target.value);
              setOffset(0);
            }}
          >
            {FINGERPRINT_METHODS.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </div>
        <a
          className="btn btn-secondary"
          style={{ alignSelf: "flex-end" }}
          href={exportUrl("/exports/matches", { method })}
        >
          CSV-Export (gefiltert)
        </a>
      </div>

      {matchesQuery.error && <ErrorBanner error={matchesQuery.error} />}
      {matchesQuery.isLoading && <LoadingState />}
      {matchesQuery.data && items.length === 0 && (
        <EmptyState>
          Keine Ähnlichkeitstreffer dieser Art gefunden (oder noch kein Scan mit Profil "Ähnlichkeitssuche" gelaufen).
        </EmptyState>
      )}

      {items.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Datei A</th>
                <th>Datei B</th>
                <th>Kategorie</th>
                <th>Ähnlichkeit</th>
                <th>Belege</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {items.map((m) => (
                <Fragment key={m.id}>
                  <tr>
                    <td className="path" title={m.left_relative_path}>
                      {m.left_root_label}/{m.left_relative_path}
                    </td>
                    <td className="path" title={m.right_relative_path}>
                      {m.right_root_label}/{m.right_relative_path}
                    </td>
                    <td>
                      <span className={`badge ${m.category.endsWith("_strong") ? "ok" : ""}`}>
                        {CATEGORY_LABELS[m.category] ?? m.category}
                      </span>
                    </td>
                    <td>
                      {(() => {
                        const sim = m.evidence.find((e) => e.type.endsWith("_similarity"));
                        return typeof sim?.value === "number" ? `${sim.value} %` : "–";
                      })()}
                    </td>
                    <td className="faint">
                      {m.evidence
                        .filter((e) => !e.type.endsWith("_similarity"))
                        .map((e) => `${EVIDENCE_LABELS[e.type] ?? e.type}: ${String(e.value ?? "")}`)
                        .join(" · ")}
                      {m.conflicts.length > 0 && (
                        <span style={{ marginLeft: 6 }}>
                          {m.conflicts.map((c) => `⚠ ${c.type}`).join(", ")}
                        </span>
                      )}
                    </td>
                    <td>
                      <button
                        className="btn btn-secondary btn-small"
                        onClick={() => setCompareIds([m.left_file_id, m.right_file_id])}
                      >
                        Vergleichen
                      </button>
                    </td>
                  </tr>
                  <tr>
                    <td colSpan={6} style={{ paddingTop: 0 }}>
                      <PairReviewForm
                        match={m}
                        onSaved={() => void queryClient.invalidateQueries({ queryKey: ["fingerprint-matches"] })}
                      />
                    </td>
                  </tr>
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
          <button
            className="btn btn-secondary"
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Weiter
          </button>
        </div>
      )}

      {compareIds && <CompareMatrix fileIds={compareIds} onClose={() => setCompareIds(null)} />}
    </div>
  );
}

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
        Das Review selbst verschiebt oder löscht nichts. Mit aktivierter, separat freigegebener
        Aufräumfunktion (siehe Scans-Seite) kann daraus unten gezielt eine Quarantäne-Verschiebung
        ausgelöst werden.
      </p>
    </div>
  );
}

function QuarantineAction({ group, onDone }: { group: GroupDetail; onDone: () => void }) {
  const [plan, setPlan] = useState<QuarantinePlan | null>(null);
  const [result, setResult] = useState<QuarantineResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cleanupStatusQuery = useQuery({
    queryKey: ["cleanup-status"],
    queryFn: () => api.get<CleanupStatus>("/cleanup/status"),
  });

  // Review kann sich ändern, während eine Vorschau/ein Ergebnis noch angezeigt
  // wird (z. B. Nutzer speichert eine neue Behaltensauswahl, ohne vorher
  // "Abbrechen" zu klicken) — eine stehen gebliebene Vorschau könnte dann eine
  // andere Dateiauswahl zeigen als das, was ein Klick auf "Verschieben"
  // tatsächlich träfe (der Server wertet beim Ausführen ohnehin den aktuellen
  // Stand aus, aber die Anzeige darf nicht so tun, als sei sie es noch).
  useEffect(() => {
    setPlan(null);
    setResult(null);
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [group.review?.updated_at]);

  if (group.type !== "exact_duplicate") return null;
  if (!cleanupStatusQuery.data) return null;

  if (!cleanupStatusQuery.data.enabled) {
    return (
      <p className="faint" style={{ marginTop: 10 }}>
        Aufräumen (Quarantäne) ist deaktiviert — auf dem Server muss zuerst <code>MDI_QUARANTINE_DIR</code>{" "}
        gesetzt und die betroffene Root auf der Scans-Seite dafür freigegeben werden.
      </p>
    );
  }

  const keepIds = group.review?.chosen_keep_file_ids ?? [];
  const eligible = group.review?.status === "reviewed" && keepIds.length > 0;
  if (!eligible) {
    return (
      <p className="faint" style={{ marginTop: 10 }}>
        Aufräumen erst möglich, nachdem das Review oben mit Status "Geprüft" und mindestens einer
        behaltenen Datei gespeichert wurde.
      </p>
    );
  }

  async function loadPlan() {
    setError(null);
    setResult(null);
    setBusy(true);
    try {
      setPlan(await api.get<QuarantinePlan>(`/groups/${group.id}/quarantine-plan`));
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Vorschau konnte nicht geladen werden.");
    } finally {
      setBusy(false);
    }
  }

  async function execute() {
    if (!plan || plan.items.length === 0) return;
    const summary = plan.items.map((i) => `${i.relative_path}\n  → ${i.quarantine_path}`).join("\n\n");
    if (
      !window.confirm(
        `${plan.items.length} Datei(en) jetzt in Quarantäne verschieben (nicht löschen, jederzeit manuell wiederherstellbar)?\n\n${summary}`,
      )
    ) {
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const res = await api.post<QuarantineResult>(`/groups/${group.id}/quarantine`);
      setResult(res);
      setPlan(null);
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Verschieben fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 10 }}>
      {error && <div className="error-banner">{error}</div>}
      {!plan && !result && (
        <button className="btn btn-secondary" disabled={busy} onClick={() => void loadPlan()}>
          {busy ? "Lädt…" : "Aufräumen vorbereiten (Vorschau)"}
        </button>
      )}
      {plan && (
        <div className="card" style={{ marginTop: 8 }}>
          <p className="section-title">Vorschau: {plan.items.length} Datei(en) würden verschoben</p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {plan.items.map((i) => (
              <li key={i.file_id} className="faint">
                {i.relative_path} → <span className="path">{i.quarantine_path}</span>
              </li>
            ))}
          </ul>
          <div className="chip-group" style={{ marginTop: 10 }}>
            <button className="btn btn-danger" disabled={busy || plan.items.length === 0} onClick={() => void execute()}>
              {busy ? "Verschiebt…" : "Jetzt in Quarantäne verschieben"}
            </button>
            <button className="btn btn-secondary" onClick={() => setPlan(null)}>
              Abbrechen
            </button>
          </div>
        </div>
      )}
      {result && (
        <div className="card" style={{ marginTop: 8 }}>
          <p className="section-title">Ergebnis</p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {result.items.map((i) => (
              <li key={i.file_id} className={i.status === "error" ? "faint" : undefined}>
                <StatusBadge status={i.status === "moved" ? "ok" : "error"} /> {i.relative_path}
                {i.detail && <span className="faint"> — {i.detail}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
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
              <th>Geändert am</th>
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
                <td title="Letzte Änderung der Datei selbst (Dateisystem-mtime), nicht wann sie zuletzt gescannt wurde.">
                  {formatDateTime(m.file.modified_at)}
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
        <QuarantineAction
          group={data}
          onDone={() => {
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

      <NameCandidatesCard />
      <FingerprintCandidatesCard />
    </div>
  );
}
