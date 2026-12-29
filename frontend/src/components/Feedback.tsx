import type { ReactNode } from "react";
import { ApiError } from "../api/client";

export function LoadingState({ label = "Lädt…" }: { label?: string }) {
  return <div className="empty-state">{label}</div>;
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className="empty-state">{children}</div>;
}

export function ErrorBanner({ error }: { error: unknown }) {
  const message =
    error instanceof ApiError
      ? typeof error.detail === "string"
        ? error.detail
        : JSON.stringify(error.detail)
      : error instanceof Error
        ? error.message
        : "Unbekannter Fehler";
  return <div className="error-banner">Fehler: {message}</div>;
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { cls: string; label: string }> = {
    ok: { cls: "ok", label: "OK" },
    unconfirmed_ro: { cls: "warn", label: "RO unbestätigt" },
    error: { cls: "danger", label: "Fehler" },
    unvalidated: { cls: "", label: "Nicht geprüft" },
    queued: { cls: "", label: "Wartet" },
    running: { cls: "accent", label: "Läuft" },
    pausing: { cls: "warn", label: "Pausiert bald" },
    paused: { cls: "warn", label: "Pausiert" },
    canceling: { cls: "warn", label: "Wird abgebrochen" },
    canceled: { cls: "", label: "Abgebrochen" },
    completed: { cls: "ok", label: "Abgeschlossen" },
    completed_with_errors: { cls: "warn", label: "Mit Fehlern" },
    failed: { cls: "danger", label: "Fehlgeschlagen" },
    interrupted: { cls: "warn", label: "Unterbrochen" },
    active: { cls: "ok", label: "Aktiv" },
    missing: { cls: "warn", label: "Fehlt" },
    quarantined: { cls: "accent", label: "In Quarantäne" },
    open: { cls: "", label: "Offen" },
    reviewed: { cls: "ok", label: "Geprüft" },
    intentional_variant: { cls: "accent", label: "Absichtliche Variante" },
    not_duplicate: { cls: "", label: "Kein Duplikat" },
  };
  const entry = map[status] ?? { cls: "", label: status };
  return <span className={`badge ${entry.cls}`}>{entry.label}</span>;
}
