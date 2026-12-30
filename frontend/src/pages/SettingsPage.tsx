import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { AppSettings, CleanupStatus, GpuStatus, MaintenanceRunResult, MaintenanceStatus, TmdbSettings, User } from "../api/types";
import { ErrorBanner, LoadingState } from "../components/Feedback";
import { NOTIFY_STORAGE_KEY } from "../components/JobNotificationWatcher";
import { useAuth } from "../context/AuthContext";

function NotificationSettings() {
  const supported = typeof window !== "undefined" && "Notification" in window;
  const [permission, setPermission] = useState<NotificationPermission>(supported ? Notification.permission : "denied");
  const [enabled, setEnabled] = useState(() => localStorage.getItem(NOTIFY_STORAGE_KEY) === "1");

  async function enable() {
    const result = await Notification.requestPermission();
    setPermission(result);
    if (result === "granted") {
      localStorage.setItem(NOTIFY_STORAGE_KEY, "1");
      setEnabled(true);
    }
  }

  function disable() {
    localStorage.setItem(NOTIFY_STORAGE_KEY, "0");
    setEnabled(false);
  }

  const active = supported && enabled && permission === "granted";

  return (
    <div className="card">
      <p className="section-title">Benachrichtigungen</p>
      <p className="faint">
        Browser-Benachrichtigung, sobald ein Scan abgeschlossen ist (erfolgreich, mit Fehlern, fehlgeschlagen oder
        abgebrochen). Der Scan läuft dafür serverseitig unabhängig weiter — auch wenn diese Seite nicht geöffnet ist.
        Die Benachrichtigung selbst erscheint aber nur, solange dieser Browser-Tab noch geöffnet ist.
      </p>
      {!supported ? (
        <p className="muted">Dieser Browser unterstützt keine Benachrichtigungen.</p>
      ) : active ? (
        <>
          <p className="muted">Aktiv.</p>
          <button className="btn btn-secondary btn-small" onClick={disable}>
            Deaktivieren
          </button>
        </>
      ) : (
        <>
          {permission === "denied" && (
            <p className="muted">
              Im Browser blockiert — Berechtigung muss in den Browser-Einstellungen für diese Seite erlaubt werden.
            </p>
          )}
          <button className="btn btn-small" onClick={() => void enable()} disabled={permission === "denied"}>
            Aktivieren
          </button>
        </>
      )}
    </div>
  );
}

function UserManagement() {
  const queryClient = useQueryClient();
  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => api.get<User[]>("/users") });
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"admin" | "viewer">("viewer");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function createUser(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.post("/users", { username, password, role });
      setUsername("");
      setPassword("");
      void queryClient.invalidateQueries({ queryKey: ["users"] });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Benutzer konnte nicht angelegt werden.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleDisabled(u: User, disabled: boolean) {
    await api.patch(`/users/${u.id}`, { disabled });
    void queryClient.invalidateQueries({ queryKey: ["users"] });
  }

  return (
    <div className="card">
      <p className="section-title">Benutzer</p>
      {usersQuery.error && <ErrorBanner error={usersQuery.error} />}
      {usersQuery.isLoading ? (
        <LoadingState />
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Benutzername</th>
              <th>Rolle</th>
              <th>Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {usersQuery.data?.map((u) => (
              <tr key={u.id}>
                <td>{u.username}</td>
                <td>{u.role === "admin" ? "Admin" : "Viewer"}</td>
                <td>
                  <button className="btn btn-secondary btn-small" onClick={() => void toggleDisabled(u, true)}>
                    Sperren
                  </button>{" "}
                  <button className="btn btn-secondary btn-small" onClick={() => void toggleDisabled(u, false)}>
                    Entsperren
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p className="section-title" style={{ marginTop: 16 }}>
        Neuen Benutzer anlegen
      </p>
      {error && <div className="error-banner">{error}</div>}
      <form onSubmit={createUser}>
        <div className="toolbar">
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="new-username">Benutzername</label>
            <input id="new-username" value={username} onChange={(e) => setUsername(e.target.value)} required minLength={3} />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="new-password">Passwort</label>
            <input
              id="new-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={10}
            />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="new-role">Rolle</label>
            <select id="new-role" value={role} onChange={(e) => setRole(e.target.value as "admin" | "viewer")}>
              <option value="viewer">Viewer (nur lesen, Reviews)</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? "Wird angelegt…" : "Anlegen"}
          </button>
        </div>
      </form>
    </div>
  );
}

function FuzzyThresholdSettings() {
  const queryClient = useQueryClient();
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: () => api.get<AppSettings>("/settings") });
  const [candidate, setCandidate] = useState(70);
  const [strong, setStrong] = useState(90);
  const [topK, setTopK] = useState(5);
  const [maxPairs, setMaxPairs] = useState(20_000);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!settingsQuery.data) return;
    setCandidate(settingsQuery.data.name_candidate_min_score);
    setStrong(settingsQuery.data.name_strong_min_score);
    setTopK(settingsQuery.data.name_match_top_k);
    setMaxPairs(settingsQuery.data.name_match_max_pairs);
  }, [settingsQuery.data]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const updated = await api.patch<AppSettings>("/settings", {
        values: {
          name_candidate_min_score: candidate,
          name_strong_min_score: strong,
          name_match_top_k: topK,
          name_match_max_pairs: maxPairs,
        },
      });
      queryClient.setQueryData(["settings"], updated);
      setSavedAt(Date.now());
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Einstellungen konnten nicht gespeichert werden.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <p className="section-title">Namensabgleich — Schwellenwerte</p>
      <p className="faint">
        Steuert, ab welcher Ähnlichkeit zwei Dateinamen als Kandidat ("ähnlich") bzw. als starker Hinweis gelten
        (siehe docs/02). Wirkt erst auf den <strong>nächsten</strong> Scan — bereits gefundene Kandidatenpaare
        werden dadurch nicht rückwirkend neu bewertet.
      </p>
      {settingsQuery.error && <ErrorBanner error={settingsQuery.error} />}
      {settingsQuery.isLoading ? (
        <LoadingState />
      ) : (
        <form onSubmit={save}>
          {error && <div className="error-banner">{error}</div>}
          <div className="toolbar">
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="th-candidate">Mindest-Ähnlichkeit Kandidat (0–100)</label>
              <input
                id="th-candidate"
                type="number"
                min={0}
                max={100}
                value={candidate}
                onChange={(e) => setCandidate(Number(e.target.value))}
                required
              />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="th-strong">Mindest-Ähnlichkeit "starker Hinweis" (0–100)</label>
              <input
                id="th-strong"
                type="number"
                min={0}
                max={100}
                value={strong}
                onChange={(e) => setStrong(Number(e.target.value))}
                required
              />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="th-topk">Kandidaten je Datei (1–50)</label>
              <input
                id="th-topk"
                type="number"
                min={1}
                max={50}
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                required
              />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label htmlFor="th-maxpairs">Paare je Scan insgesamt (100–200000)</label>
              <input
                id="th-maxpairs"
                type="number"
                min={100}
                max={200_000}
                value={maxPairs}
                onChange={(e) => setMaxPairs(Number(e.target.value))}
                required
              />
            </div>
            <button className="btn" type="submit" disabled={busy}>
              {busy ? "Wird gespeichert…" : "Speichern"}
            </button>
          </div>
          {savedAt && !busy && <p className="muted">Gespeichert.</p>}
        </form>
      )}
    </div>
  );
}

function TmdbSettingsCard() {
  const queryClient = useQueryClient();
  const settingsQuery = useQuery({ queryKey: ["tmdb-settings"], queryFn: () => api.get<TmdbSettings>("/tmdb/settings") });
  const [enabled, setEnabled] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (settingsQuery.data) setEnabled(settingsQuery.data.enabled);
  }, [settingsQuery.data]);

  async function save() {
    setError(null);
    setSuccess(null);
    setBusy(true);
    try {
      await api.put("/tmdb/settings", { enabled, api_key: apiKey === "" ? undefined : apiKey });
      setApiKey("");
      setSuccess("Gespeichert.");
      void queryClient.invalidateQueries({ queryKey: ["tmdb-settings"] });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Speichern fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <p className="section-title">TMDb-Anbindung (optional)</p>
      <p className="faint" style={{ marginBottom: 12 }}>
        Rein lesende Suche bei The Movie Database, um erkannte Filmtitel manuell einem TMDb-Eintrag zuzuordnen (Titel
        + Jahr, keine Poster/Bilder). Standardmäßig deaktiviert; der API-Schlüssel wird ausschließlich serverseitig
        verwendet und nach dem Speichern nie wieder im Klartext angezeigt. Ohne Aktivierung funktioniert die lokale
        Suche unverändert weiter.
      </p>
      {error && <div className="error-banner">{error}</div>}
      {success && <p className="faint">{success}</p>}
      {settingsQuery.isLoading ? (
        <LoadingState />
      ) : (
        <>
          <div className="field">
            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
              TMDb-Suche aktivieren
            </label>
          </div>
          <div className="field">
            <label htmlFor="tmdb-api-key">
              API-Schlüssel {settingsQuery.data?.has_api_key ? "(gesetzt — leer lassen, um ihn zu behalten)" : "(nicht gesetzt)"}
            </label>
            <input
              id="tmdb-api-key"
              type="password"
              placeholder={settingsQuery.data?.has_api_key ? "••••••••" : "TMDb-API-Lesezugriffstoken"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>
          <button className="btn" onClick={() => void save()} disabled={busy}>
            {busy ? "Wird gespeichert…" : "Speichern"}
          </button>
        </>
      )}
    </div>
  );
}

function MaintenanceSettingsCard() {
  const queryClient = useQueryClient();
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: () => api.get<AppSettings>("/settings") });
  const statusQuery = useQuery({
    queryKey: ["maintenance-status"],
    queryFn: () => api.get<MaintenanceStatus>("/maintenance/status"),
  });
  const [retentionDays, setRetentionDays] = useState(90);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [runResult, setRunResult] = useState<MaintenanceRunResult | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (settingsQuery.data) setRetentionDays(settingsQuery.data.job_retention_days);
  }, [settingsQuery.data]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const updated = await api.patch<AppSettings>("/settings", { values: { job_retention_days: retentionDays } });
      queryClient.setQueryData(["settings"], updated);
      setSavedAt(Date.now());
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Einstellung konnte nicht gespeichert werden.");
    } finally {
      setBusy(false);
    }
  }

  async function runNow() {
    setError(null);
    setRunResult(null);
    setBusy(true);
    try {
      const result = await api.post<MaintenanceRunResult>("/maintenance/run");
      setRunResult(result);
      void queryClient.invalidateQueries({ queryKey: ["maintenance-status"] });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Wartungslauf fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <p className="section-title">Wartung — Joblog-Grenze</p>
      <p className="faint" style={{ marginBottom: 12 }}>
        Abgeschlossene Jobs (fertig, mit Fehlern, abgebrochen oder fehlgeschlagen) werden nach dieser Frist gelöscht —
        laufende/wartende Jobs sind davon nie betroffen. Treffer, Reviews und Dateien bleiben unberührt, das betrifft
        nur das Job-Protokoll selbst. 0 Tage deaktiviert das Aufräumen (Jobs bleiben für immer stehen). Läuft
        automatisch im Hintergrund; der Button unten stößt es sofort an, z.B. direkt nach einer Änderung hier.
      </p>
      {(settingsQuery.error || statusQuery.error) && <ErrorBanner error={settingsQuery.error ?? statusQuery.error} />}
      {error && <div className="error-banner">{error}</div>}
      {settingsQuery.isLoading ? (
        <LoadingState />
      ) : (
        <>
          <form onSubmit={save}>
            <div className="toolbar">
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor="job-retention-days">Aufbewahrungsfrist in Tagen (0–3650)</label>
                <input
                  id="job-retention-days"
                  type="number"
                  min={0}
                  max={3650}
                  value={retentionDays}
                  onChange={(e) => setRetentionDays(Number(e.target.value))}
                  required
                />
              </div>
              <button className="btn" type="submit" disabled={busy}>
                {busy ? "Wird gespeichert…" : "Speichern"}
              </button>
              <button className="btn btn-secondary" type="button" onClick={() => void runNow()} disabled={busy}>
                Jetzt aufräumen
              </button>
            </div>
            {savedAt && !busy && <p className="muted">Gespeichert.</p>}
          </form>
          {runResult && (
            <p className="muted">
              {runResult.pruned_jobs} Job(s) gelöscht{runResult.vacuumed ? ", Datenbank-Index gewartet (VACUUM)." : "."}
            </p>
          )}
          {statusQuery.data?.last_vacuum_at && (
            <p className="faint">
              Letzte Indexwartung (VACUUM): {new Date(statusQuery.data.last_vacuum_at).toLocaleString("de-DE")}
            </p>
          )}
        </>
      )}
    </div>
  );
}

const GPU_METHOD_LABELS: Record<string, string> = { nvdec: "NVDEC (Nvidia)", vaapi: "VAAPI (Intel/AMD)" };

function GpuStatusCard() {
  const query = useQuery({
    queryKey: ["gpu-status"],
    queryFn: () => api.get<GpuStatus>("/settings/gpu-status"),
  });
  const gpu = query.data;

  return (
    <div className="card">
      <p className="section-title">
        GPU-Beschleunigung (Video-Fingerprinting)
        <span
          className="faint"
          style={{ marginLeft: 4, cursor: "help" }}
          title="Rein optionale Beschleunigung der perzeptuellen Video-Analyse (Profil 'fingerprint') per NVDEC/Nvidia oder VAAPI/Intel-AMD. Muss host-seitig per Docker durchgereicht werden (siehe examples/compose.example.yml) — die App kann das nicht selbst anfordern. Schlägt die Nutzung für eine Datei fehl, läuft die Analyse automatisch per Software weiter, nie als Fehler gezählt."
        >
          ⓘ
        </span>
      </p>
      {query.isLoading && <p className="muted">Lädt…</p>}
      {gpu && (
        <>
          <p>
            <span className={`badge ${gpu.available ? "ok" : ""}`}>{gpu.available ? "Aktiv" : "Inaktiv"}</span>{" "}
            {gpu.available && gpu.method
              ? `${GPU_METHOD_LABELS[gpu.method] ?? gpu.method} erkannt und aktiv`
              : "Keine GPU-Beschleunigung erkannt — reine Software-Verarbeitung"}
          </p>
          <p className="faint">
            Modus: {gpu.accel_mode} · {gpu.detail}
          </p>
        </>
      )}
    </div>
  );
}

export default function SettingsPage() {
  const { user } = useAuth();
  const cleanupStatusQuery = useQuery({
    queryKey: ["cleanup-status"],
    queryFn: () => api.get<CleanupStatus>("/cleanup/status"),
  });

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Einstellungen</h1>
          <p>Benutzerverwaltung und Instanz-Informationen. Scan-Wurzeln und Limits werden auf der Scan-Seite verwaltet.</p>
        </div>
      </div>

      <div className="card">
        <p className="section-title">Instanz</p>
        <p className="muted">Media Duplicate Inspector · Phase A (Grundgerüst, exakte Duplikate)</p>
        <p className="faint">
          Analyse- und Berichtswerkzeug ohne Schreibzugriff auf Quellmedien. Keine automatische Löschung, Umbenennung
          oder Verschiebung — alle Bewertungen sind rein informativ im App-Index.
          {cleanupStatusQuery.data?.enabled && (
            <>
              {" "}Ausnahme auf diesem Server aktiviert: Admins können bestätigte Exakt-Duplikate einzeln, nie
              automatisch, in ein konfiguriertes Quarantäneverzeichnis <strong>verschieben</strong> (siehe
              Treffer-Seite) — gelöscht wird dabei nie etwas.
            </>
          )}
        </p>
      </div>

      <GpuStatusCard />

      <NotificationSettings />

      {user?.role === "admin" ? (
        <>
          <FuzzyThresholdSettings />
          <TmdbSettingsCard />
          <MaintenanceSettingsCard />
          <UserManagement />
        </>
      ) : (
        <div className="card">
          <p className="muted">Die Benutzerverwaltung ist Administratoren vorbehalten.</p>
        </div>
      )}
    </div>
  );
}
