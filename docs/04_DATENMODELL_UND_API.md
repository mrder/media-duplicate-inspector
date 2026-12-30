# 04 — Datenmodell und API-Vertrag (Soll, versionierbar)

## Modell
Alle IDs intern stabil (UUID oder DB-Integer), Zeitstempel UTC, Größen in Bytes. Foreign Keys und Indizes verpflichtend; Typen in Migrationen konkretisieren. Kein geheimer Schlüssel als Klartext in API-Response oder Report.

| Tabelle | Felder (Auszug) |
|---|---|
| roots | id, label, container_path, host_display_hint, view_mode, alias_domain, enabled, config_json, expected_identity, state |
| files | id, root_id, relative_path, size_bytes, allocated_bytes nullable, mtime_ns, ctime_ns nullable, dev/inode/nlink nullable, type, extension, normalized_title, state, last_seen_scan_id, stat_signature, last_indexed_at |
| analyses | file_id, type, algorithm_version, input_signature, calculated_at, state, result_json, error_code (unique file/type/version/signature) |
| media | file_id, kind, title_guess, year_guess, duration_ms, width, height, fps rational, codec, container, bitrate_bps, bit_depth, edition, episode fields, availability flags |
| media_streams | file_id, stream_idx, kind, codec, channels, channel_layout, sample_rate_hz, language, title, disposition, extra_json |
| metadata_assertions | id, file_id, field, value_json, source, source_entity, provider_namespace, entity_type, asserted_at, status, confidence_reason |
| provider_links | file_id, provider, entity_type, provider_id, source, verified_status; namespace/entity/id index |
| fingerprints | file_id, method, version, parameters_json, result (digest/blob/structured), sample_range, input_signature, status |
| matches | id, left_file_id, right_file_id, method, algorithm_version, score nullable, evidence_coverage nullable, evidence_json, conflicts_json, category, input_signatures, evaluated_at, state |
| groups | id, type, stable_key, representative_file_id, rule_version, state |
| group_members | group_id, file_id, match_id nullable, role |
| reviews | id, target_type (pair/group), target_id, input_signatures, status, note, chosen_keep_file_ids, reviewed_by, updated_at |
| jobs | id, profile, options_json, state, stage, triggered_by, start/end, cursor, progress_json, heartbeat, cancel/pause flags, lease |
| job_roots | job_id, root_id, stage, completeness, discovered/processed/error counters |
| scan_errors | id, job_id, root_id, relative_path nullable, stage, code, message_redacted, time |
| settings | key, value_json; secrets via getrennte sichere Ablage |
| users/sessions/audit | native sichere Auth-Daten; Passwort-Hashes, Session-Lifetime, Audit für Settings und Reviews |

Constraints: relative_path unique innerhalb Root; matches canonical left<right und unique pro Methode/Version/Inputs; manuelle Reviews werden nicht still überschrieben. Bei geänderten Dateien evidence und Review als stale kennzeichnen, erneut bewerten. Vollständigkeit des einzelnen Roots bei Discovery belegen, erst dann nicht gesehene Dateien als missing markieren; auch nach erfolgreichem Lauf fehlenden Root/ungewöhnlich leeren Bestand gesondert prüfen. Kein physisches Entfernen. Löschungen der eigenen DB-Indexhistorie optional beschränken; nie auf Dateisystem auswirken. Evidence-Clustering ohne gefährliche implizite Transitivität. Indizes: files root/state/size/name/type, media duration/year, provider links, matches category/score/status, jobs state.

## API (Version /api/v1)
Alle Responses JSON, außer Export. Auth/Role Checks pro Route. Request-Limits und Schema-Validierung; Root-ID statt abs. Clientpfad. Konkreten OpenAPI-Vertrag in der Implementierung erzeugen; keine Wege zum Ändern der Mediendateien.

| Methode | Pfad | Zweck |
|---|---|---|
| POST | /auth/setup | Erstadmin, nur wenn kein Admin existiert, sicherer einmaliger Setup-Token |
| POST | /auth/login | Session starten |
| POST | /auth/logout | Session beenden |
| GET | /auth/me | Aktuelle Rolle |
| GET | /health | Reduzierter Healthcheck ohne Pfade/Secrets, Details authentifiziert |
| GET | /dashboard | Indexmetriken, aktuelle Treffer/Jobs, Root-Fehler |
| GET/POST | /roots | Liste, Root konfigurieren (nur Admin, erlaubter Mount) |
| PATCH | /roots/{id} | Root-Einstellungen ändern, deaktivieren ohne Mediendateien anzufassen |
| POST | /roots/{id}/validate | Erreichbarkeit, Scope, RO und Mapping prüfen |
| GET | /roots/{id}/directories | Validierter Unterordnerbrowser, paginiert, keine Symlinks |
| POST | /jobs | Scan einplanen, liefert 202 + job_id |
| GET | /jobs | Jobhistorie paginiert |
| GET | /jobs/{id} | Status und Counters |
| POST | /jobs/{id}/pause | Pause anfordern |
| POST | /jobs/{id}/resume | Fortsetzen |
| POST | /jobs/{id}/cancel | Abbruch anfordern |
| GET | /jobs/{id}/errors | Redigierte Fehlerliste |
| GET | /files | Suchbarer Index, Cursor/Pagination und Sortierung |
| GET | /files/{id} | File-Details/Metadaten/Analysewerte |
| POST | /files/{id}/analyses | gezielte, budgetierte Leseanalyse einplanen |
| GET | /matches | Trefferpaare mit Evidenzlogik und Filtern |
| GET | /groups | Treffergruppen mit Speicher- und Statusangaben |
| GET | /groups/{id} | Dateivergleich, direkte Belege und Konflikte |
| PUT | /reviews/{target_type}/{target_id} | Bewertung, Notiz, hypothetische Behaltensauswahl |
| GET/PATCH | /settings | Profile/Limits/Connector-Einstellungen (Admin schreibt) |
| POST | /integrations/{name}/test | Verbindung zu bereits konfiguriertem Endpoint testen |
| POST | /integrations/{name}/sync | Lesenden Metadaten-Abgleich als Job starten |
| GET | /exports/matches | Gefilterte CSV/HTML/JSON-Reports |

Pfadbrowser erhält root_id + relative_path, serverseitig kanonisch auflösen und begrenzen. Kein Endpoint wie /download?path=...; wenn später Preview gewünscht, nur generiertes, begrenztes Vorschaubild über file_id, kein Rohfilm-Download und keine Medien-Veröffentlichung.

**Nachtrag 29.12.2026 — eng gefasste Ausnahme zu "keine Wege zum Ändern der
Mediendateien":** siehe AGENTS.md Abschnitt 2 und PROJEKTSTATUS.md
("Aufräumfunktion (Quarantäne)"). Env-/pro-Root-gesteuert, standardmäßig
aus, wirkt ausschließlich auf bestätigte Exakt-Duplikate, verschiebt statt
löscht. Neue, admin-only Routen: `POST /roots/{id}/cleanup-enable|disable`,
`GET /cleanup/status`, `GET /groups/{id}/quarantine-plan`,
`POST /groups/{id}/quarantine`.

**Nachtrag 30.12.2026 — zwei rein lesende Endpunkte (Nutzerwunsch, siehe
PROJEKTSTATUS.md):** `GET /roots/{id}/content-type-hint` (für alle
angemeldeten Rollen) liefert eine reine Aggregations-Anzeige, welcher
Medientyp unter einem Root laut bereits gescannter Dateien überwiegt —
Hinweis, keine Automatik, kein Einfluss auf Scan-/Review-Logik.
`GET /settings/gpu-status` (ebenfalls für alle Rollen) liefert den ehrlichen
Erkennungsstatus der optionalen GPU-Beschleunigung fürs Video-Fingerprinting
(siehe `app/gpu_accel.py`). Beide ohne Mutation, beide konsistent mit dem
bestehenden Auth-Modell (analog zu `GET /cleanup/status`).

### Scan-Request (Beispieldaten)
```json
{
  "root_ids": ["root-filme", "root-serien"],
  "profile": "metadata",
  "recursive": true,
  "media_types": ["video"],
  "extensions": ["mkv", "mp4"],
  "min_size_bytes": 10485760,
  "exclude_globs": ["**/extras/**", "**/sample/**"],
  "name_threshold": 70,
  "candidate_limit_per_file": 100,
  "include_exact": true,
  "perceptual": false
}
```
Antwort: 202 + id, state=queued. Server-Zwangslimits bleiben gültig, auch wenn Client höhere Werte sendet. Profil bestimmt Analysephasen; "perceptual": true nur bei konfiguriertem entsprechenden Profil und bestätigtem Budget.

### Treffer-DTO (illustrativ)
```json
{
  "id": "match-42",
  "classification": "same_work",
  "identity_status": "metadata_supported",
  "name_score": 96,
  "name_algorithm": "rapidfuzz-title-v1",
  "evidence_coverage": 100,
  "evidence": [
    {"type":"provider_id","namespace":"tmdb:movie","relation":"equal","source":"jellyfin"},
    {"type":"duration","relation":"compatible"},
    {"type":"sha256","relation":"different"}
  ],
  "conflicts": [],
  "variant_status": "different_encoding",
  "left": {"id":"file-a","relative_path":"Interstellar (2014)/1080p.mkv","size_bytes":9019431322,"height":1080},
  "right": {"id":"file-b","relative_path":"Interstellar (2014)/2160p.mkv","size_bytes":23192823398,"height":2160},
  "quality_preference": {"preferred_file_id":null,"reasons":["Beide geprüft; Auflösung allein genügt nicht"]},
  "logical_total_bytes": 32212254720,
  "hypothetical_saving_bytes": null,
  "review_status":"open",
  "stale":false
}
```
Unter anderem unterstützt API Filter nach root_id, type, classification, evidence, name_score_min, score method/version, year, size bounds, resolution bounds, codec, duration, language, intentional_variant, review_status, stale, origin und Fehlerstatus. Kombinationen AND standardmäßig; explizite OR-Facetten. Pagination darf bei stabiler Sortierung keine Doppelzählung erzeugen. Totals auf Filterbereich beziehen.

### Jobstatus
queued, running, pausing, paused, canceling, canceled, completed, completed_with_errors, failed, interrupted. Stage (discover/stat/hash/metadata/candidate/match/perceptual/report) und processed/discovered, bytes_processed/bytes_planned soweit bekannt, elapsed_ms, errors, message, current_root, ETA nullable. Keine irreführenden 100 % wenn Analyse abgeschnitten wurde; Fortschritt je Phase. Recovery nach Restart mit Lease-Expiry; unterbrochene Arbeit idempotent fortsetzbar. Weder Pause noch Abbruch darf eine laufende Kernel-Leseoperation garantiert sofort beenden.

### Tabellen- und Vergleichs-API (Ergänzung V1.1)

Erweitere die bestehenden Endpunkte serverseitig um erlaubte Spalten-/Sortierschlüssel, paginierte Gruppenmitglieder und gemeinsame Filter. GET /groups/{id}/members: Cursor, limit, Filter, sort, sort_direction. POST /comparisons: reine Berechnung/Abfrage für ausgewählte file_ids (2–6), optional reference_file_id, profile; Response enthält aktuelle Dateiwerte, Quellen, paarweise Belege zur Referenz, Konflikte, stale und hypothetisches Potenzial bei expliziter Behaltensauswahl. Kein Quellschreibzugriff. Optionale benutzerspezifische Einstellungen für Spalten, Ansicht und Dichte (nur eigene Settings). Exporte berücksichtigen vollständigen serverseitigen Filter oder explizit ausgewählte IDs, nicht allein die aktuelle Seite. Unbekannte Werte sind null plus Status/Grund und keine `0`; numerisch sortieren, stabile sekundäre IDs. Siehe docs/08.

### Exporte
UTF-8 CSV (Excel-kompatibles BOM optional, Semikolon für deutsch), HTML statisch escaped, JSON strukturiert. Timestamp, Filter, Analyseversion, Root-Status, Evidenz, Konflikte, Pfade, Bytes, Qualitätsfelder und Review-Status. CSV-Formelinjection verhindern, auch bei führenden Tabs/CR/spaces und = + - @; Nutzwerte nicht unbesehen als Formeln interpretieren lassen. HTML XSS-Escaping. Keine Keys, Tokens, private EXIF-GPS-Daten standardmäßig. Streamen oder als Exportjob mit eigener Größen-/Lebensdauergrenze. Nur Nutzerzugriff unter eigener Rolle.
