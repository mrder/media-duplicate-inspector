// Gemeinsame Beschriftungen für Treffer-Kategorien/Belege und
// Qualitätskriterien-Verdikte, von der Treffer-Seite und der
// Vergleichsmatrix genutzt (ein Ort, keine abweichenden Übersetzungen).

export const CATEGORY_LABELS: Record<string, string> = {
  exact_duplicate: "Exaktes Duplikat",
  name_strong: "Starker Namenshinweis",
  name_candidate: "Kandidat",
  name_hint: "Nur Namenshinweis",
  name_conflict: "Konflikt",
  image_similar_strong: "Bild: starke Ähnlichkeit",
  image_similar: "Bild: ähnlich",
  video_similar_strong: "Video: starke Ähnlichkeit",
  video_similar: "Video: ähnlich",
  audio_similar_strong: "Audio: starke Ähnlichkeit",
  audio_similar: "Audio: ähnlich",
};

export const EVIDENCE_LABELS: Record<string, string> = {
  sha256: "SHA-256",
  name_score: "Namensähnlichkeit",
  year_match: "Jahr-Abgleich",
  duration_match: "Dauer-Abgleich",
  evidence_coverage: "Belegabdeckung",
  phash_similarity: "Perceptual-Hash-Ähnlichkeit",
  matched_frames: "Übereinstimmende Frames",
  sampled_frames: "Abgetastete Frames",
  chromaprint_similarity: "Chromaprint-Ähnlichkeit",
  analyzed_seconds_left: "Analysierte Länge (A)",
  analyzed_seconds_right: "Analysierte Länge (B)",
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
