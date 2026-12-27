import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { User } from "../api/types";
import { ErrorBanner, LoadingState } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";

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

export default function SettingsPage() {
  const { user } = useAuth();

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
        </p>
      </div>

      {user?.role === "admin" ? (
        <UserManagement />
      ) : (
        <div className="card">
          <p className="muted">Die Benutzerverwaltung ist Administratoren vorbehalten.</p>
        </div>
      )}
    </div>
  );
}
