import { useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Job } from "../api/types";

export const NOTIFY_STORAGE_KEY = "mdi_notify_on_job_finish";

const TERMINAL_STATES = new Set(["completed", "completed_with_errors", "failed", "canceled"]);

const STATE_LABELS: Record<string, string> = {
  completed: "Scan abgeschlossen",
  completed_with_errors: "Scan abgeschlossen (mit Fehlern)",
  failed: "Scan fehlgeschlagen",
  canceled: "Scan abgebrochen",
};

export function isNotifyEnabled(): boolean {
  return (
    typeof window !== "undefined" &&
    "Notification" in window &&
    Notification.permission === "granted" &&
    localStorage.getItem(NOTIFY_STORAGE_KEY) === "1"
  );
}

/**
 * Überwacht laufende Scan-Jobs seitenübergreifend (in Layout eingehängt, nicht
 * nur auf der Scans-Seite) und zeigt bei Abschluss eine Browser-Notification.
 * Der Scan selbst läuft serverseitig unabhängig weiter (siehe PROJEKTSTATUS.md)
 * — diese Komponente liefert nur das zusätzliche Signal. Die Benachrichtigung
 * erscheint nur, solange dieser Tab geöffnet ist; ein geschlossener Tab
 * bekommt keine (kein Service-Worker-Push in V1).
 */
export default function JobNotificationWatcher() {
  const knownTerminalIds = useRef<Set<string> | null>(null);

  const { data } = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api.get<Job[]>("/jobs", { limit: 20 }),
    refetchInterval: 5000,
  });

  useEffect(() => {
    if (!data) return;

    if (knownTerminalIds.current === null) {
      // Erster Lauf nach dem Laden der App: nur den Ist-Stand merken, keine
      // Benachrichtigung für Jobs, die schon vorher fertig waren.
      knownTerminalIds.current = new Set(data.filter((j) => TERMINAL_STATES.has(j.state)).map((j) => j.id));
      return;
    }

    const notify = isNotifyEnabled();
    for (const job of data) {
      if (!TERMINAL_STATES.has(job.state) || knownTerminalIds.current.has(job.id)) continue;
      knownTerminalIds.current.add(job.id);
      if (!notify) continue;
      const title = STATE_LABELS[job.state] ?? "Scan beendet";
      const body = `Profil: ${job.profile} · ${job.progress.processed ?? 0} verarbeitet, ${job.progress.errors ?? 0} Fehler`;
      try {
        new Notification(title, { body, tag: job.id });
      } catch {
        // Benachrichtigung konnte nicht angezeigt werden (z. B. Berechtigung
        // zwischenzeitlich entzogen) — Scan-Status bleibt über die Jobliste
        // und das Dashboard trotzdem einsehbar.
      }
    }
  }, [data]);

  return null;
}
