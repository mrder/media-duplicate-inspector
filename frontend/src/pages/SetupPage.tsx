import { useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

export default function SetupPage() {
  const { completeSetup } = useAuth();
  const [token, setToken] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [password2, setPassword2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== password2) {
      setError("Die Passwörter stimmen nicht überein.");
      return;
    }
    if (password.length < 10) {
      setError("Das Passwort muss mindestens 10 Zeichen haben.");
      return;
    }
    setBusy(true);
    try {
      await completeSetup(token.trim(), username.trim(), password);
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail) : "Setup fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-shell">
      <div className="card login-card">
        <h1>Ersteinrichtung</h1>
        <p className="hint">
          Es ist noch kein Administrator eingerichtet. Lege den Erstadmin mit dem einmaligen
          Setup-Token an, den die Anwendung beim ersten Start unter{" "}
          <code>/config/secrets/bootstrap_token</code> abgelegt hat.
        </p>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={onSubmit}>
          <div className="field">
            <label htmlFor="token">Setup-Token</label>
            <input
              id="token"
              type="text"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              required
              autoFocus
              style={{ width: "100%" }}
            />
          </div>
          <div className="field">
            <label htmlFor="username">Benutzername</label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              minLength={3}
              style={{ width: "100%" }}
            />
          </div>
          <div className="field">
            <label htmlFor="password">Passwort</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={10}
              style={{ width: "100%" }}
            />
          </div>
          <div className="field">
            <label htmlFor="password2">Passwort wiederholen</label>
            <input
              id="password2"
              type="password"
              value={password2}
              onChange={(e) => setPassword2(e.target.value)}
              required
              minLength={10}
              style={{ width: "100%" }}
            />
          </div>
          <button className="btn" type="submit" disabled={busy} style={{ width: "100%" }}>
            {busy ? "Wird eingerichtet…" : "Administrator anlegen"}
          </button>
        </form>
      </div>
    </div>
  );
}
