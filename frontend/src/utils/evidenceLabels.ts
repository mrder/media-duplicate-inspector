// Gemeinsame Beschriftungen für Treffer-Kategorien/Belege und
// Qualitätskriterien-Verdikte, von der Treffer-Seite und der
// Vergleichsmatrix genutzt (ein Ort, keine abweichenden Übersetzungen).

export const CATEGORY_LABELS: Record<string, string> = {
  exact_duplicate: "Exaktes Duplikat",
  name_strong: "Starker Namenshinweis",
  name_candidate: "Kandidat",
  name_hint: "Nur Namenshinweis",
  name_conflict: "Konflikt",
};

export const EVIDENCE_LABELS: Record<string, string> = {
  sha256: "SHA-256",
  name_score: "Namensähnlichkeit",
  year_match: "Jahr-Abgleich",
  duration_match: "Dauer-Abgleich",
  evidence_coverage: "Belegabdeckung",
};

export const VERDICT_LABELS: Record<string, string> = {
  vorteil: "Vorteil",
  nachteil: "Nachteil",
  hinweis: "Hinweis",
  nicht_vergleichbar: "nicht vergleichbar",
  gleich: "gleich",
};

export const VERDICT_MARKERS: Record<string, string> = {
  vorteil: "▲",
  nachteil: "▽",
  hinweis: "•",
  nicht_vergleichbar: "—",
  gleich: "=",
};
