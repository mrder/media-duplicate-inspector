# 06 — Implementierungsroadmap und Abnahme

Alle Phasen sind geplant. Funktionsumfang stufenweise liefern, jeder Meilenstein deploybar und getestete Zustände klar ausweisen. Keine automatische Löschung in irgendeiner Phase.

## Phase A — Dateiinventar und exakte Duplikate
- Repo-Grundstruktur: backend/, frontend/, migrations/, tests/, docker/, docs/. Build/Lockfiles und CI.
- Auth/Admin-Setup, Root-Allowlist, read-only Mount-Validator, SQLite/Alembic, Jobqueue, Worker, Inventory.
- Größe → Teilhash → Vollhash, Bytevergleich als gezielte Option; reguläre Dateien, Hardlinks/Overlaps, fehlende Roots. Inkrementelle Wiederholung.
- UI Dashboard, Root-Einstellungen, Jobsteuerung, gruppierte Dateitabelle als Primäransicht, exakte Treffergruppen und Vergleichsmatrix für 2+ Dateien gemäß docs/08. Such-/Größenfilter, sortierbare Spalten und Spaltenauswahl, Review/Notiz, CSV-Export. Technische Spalten zunächst nur soweit verfügbare Daten.
- Docker-Build, read-only Testmount, synthetische Fixtures; kein Zugriff auf echten Unraid.

**Abnahme:** Zwei Kopien verschiedenen Namens werden per Hash erkannt, andere Dateien gleicher Größe nicht. Nicht-lesbarer oder wechselnder Root wird nicht als leer gewertet. UI startet mit Setup, echte Jobs und Fehler, Exporte korrekt. Neustart des Containers führt nicht zu inkonsistenten Jobs. Hash- und Abbruchtests bestanden.

## Phase B — Fuzzy-Namen und technische Metadaten
- Titelparser, Jahr/Edition/Serie/Episode, Kandidatenindex, RapidFuzz, transparente Scorelogik.
- ffprobe / Pillow und Tags, lokale NFOs, Metadatenprovenienz. Video/Bild/Audio-Vergleich samt Qualitätsregeln, Variante/Review.
- Filter, typspezifische technische/Metadaten-Spalten, Unterschiede-Ansicht und gezielte Nachanalyse gemäß docs/08. Keine Voll-Reads im Namensprofil. Technische Defaults konservativ.
- HTML/JSON-Export und erweiterte Gruppen.

**Abnahme:** Gleicher Film mit abweichenden Release-Tokens wird als Kandidat angezeigt, Fortsetzung/andere Episode nicht als starkes Duplikat. Reencode, Sprache, Edition, fehlende Daten, falsche Tags sichtbar. Keine 100%-Identität aus Namen/Tags. Vergleichsansicht mit echten technischen Werten.

## Phase C — Bibliotheksintegration
- Jellyfin read-only Adapter, Pagination, Pfad-Mapping, mehrere MediaSources, ID-Konflikte, Credential-Sicherheit, Verbindungs-/Sync-Job.
- Gute Identifikation auch bei verschiedenen deutschen/englischen Titeln, solange gemeinsame belegte Provider-ID existiert.
- Optional Radarr/Sonarr im gleichen Muster, externe TMDb/MusicBrainz nur danach und explizit aktiviert.
- Caches, Rate-Limits, API-Fehlermeldungen, Mapping-Preview.

**Abnahme:** Gemockte Jellyfin-Versionen/Antworten, mehrere Seiten und Mediensources korrekt; 401/429/5xx erzeugen sichtbare Fehler, lokale Ergebnisse bleiben; Token nicht im Log, keine Mutation des Servers. Bei abweichenden IDs oder falschen Zuordnungen Konflikt/Review.

## Phase D — Perzeptuelle Analyse und technische Qualitätsindikatoren
- Bild-pHash/Different-Resize, Video-Framevergleich (lokal, Stichprobe), Audio-Chromaprint, Index für erweiterte Inhaltssuche.
- Opt-in tiefes Profil, einzelne Kandidaten anstoßen, sicheres Decoding, Ressourcenbudget/Timeout/Cache.
- Ergänzende Bild-/Audioqualitätsindikatoren, pro Verfahren Unsicherheit und Messumfang; keine Behauptung absoluter Qualität.
- Bildvorschau optional nach sicheren Limits und Auth.

**Abnahme:** Synthetisches Testbild in JPEG/PNG/Resize und generierte Video-/Audio-Reencodes ergeben ähnliche Inhaltsbelege bei nicht-identischen Hashes; unterschiedliche Inhalte nicht als 100 %; gemeinsamer Intro-Clip nicht als Volltreffer. Decoderfehler, riesiges Bild, bösartige Datei, Timeout bleiben kontrolliert.

**Umgesetzt 28.12.2026 (siehe PROJEKTSTATUS.md):** Eigenes Opt-in-Profil "fingerprint" mit Mehrband-Index für Bild/Video (pHash) und Sliding-Window für Audio (Chromaprint), Mindest-Score und Kandidatenbegrenzung je Verfahren, Ergebnis immer als Hinweis mit Score/Sampling-Parametern, nie als Beweis — per Browser-E2E bestätigt. Noch offen/bewusst nicht Teil dieser Umsetzung: Zeitversatzsuche bei Video, Crop-/Rotationstoleranz bei Bildern, persistenter Index, sowie die ergänzenden Bild-/Audioqualitätsindikatoren (Schärfe/Belichtung/LUFS) aus diesem Abschnitt.

**Umgesetzt 30.12.2026 (siehe PROJEKTSTATUS.md, Nutzerwunsch):** Optionale
Hardware-Beschleunigung (NVDEC/Nvidia, VAAPI/Intel-AMD) für die
Video-Frame-Extraktion der Fingerprint-Stufe (`app/gpu_accel.py`), generisch
erkannt (kein hartcodiertes Modell), nie Pflicht, mit echtem Testdecode statt
reiner Gerätedatei-Prüfung und automatischem Software-Fallback pro Datei bei
Fehlschlag. Erfordert dafür einen vom bisherigen Debian-`apt`-Paket
abweichenden, gepinnten ffmpeg-Static-Build (GPL+nonfree statt des bisher
schlanken Pakets, siehe `docker/Dockerfile`-Kommentar) — bewusste,
dokumentierte Abweichung, kein stillschweigender Lizenzwechsel. Host-seitige
Docker-GPU-Konfiguration (NVIDIA Container Toolkit bzw. `/dev/dri`) bleibt
Aufgabe des Betreibers, nicht der App. Echter Geschwindigkeitsvergleich mit
laufender Hardware steht noch aus (hier kein Entwicklungsrechner mit GPU).

## Phase E — Produktisierung und Langzeitbetrieb
- Zeitplanung/Ausschlussfenster, Indexwartung, Cache-/Joblog-Limits, Benachrichtigung nur optional.
- E2E-Test Browser, Performance-/Memory-Tests und Benchmarks mit Dateianzahlen 10k/100k; 1 Mio. synthetische Inventarzeilen optional. Metriken und Limits dokumentieren statt unbelegte Performanceversprechen.
- Dokumentiertes Upgrade/Backup/Rollback, Docker-Image/Compose, Unraid-Template (Community Applications Layout nur falls später veröffentlicht), klare Installationsanleitung und Root-Mapping-Assistent.
- Mehrsprachigkeit und weitergehende Qualitätsprofile, optional PostgreSQL-Migrationsoption, falls tatsächlich nötig.

**Umgesetzt 28.12.2026 (siehe PROJEKTSTATUS.md):** Joblog-Grenze
(`job_retention_days`) + automatische SQLite-Indexwartung (VACUUM) als
Hintergrundtask; konsolidierte Betriebsanleitung für Backup/Upgrade/
Rollback (`docs/09_BETRIEB_UPGRADE_BACKUP.md`), inkl. Referenztabelle der
vollständigen Migrationskette; Root-Mapping-Assistent (Host-Pfad-Hinweis
in der Scans-UI sicht-/editierbar, Namenskonvention-Vorschlag beim
Pfad-Picker); Performance-Benchmark 10k/100k synthetische Dateien
(`backend/scripts/benchmark_scan.py`, wiederverwendbar auch auf echter
Zielhardware): 53,2 bzw. 40,4 Dateien/s (Profil `exact`), Discover+Hash
dominieren vollständig, Durchsatz sinkt mit wachsender Bibliothek (Hinweis
auf Pro-Datei-DB-Commits als begrenzenden Faktor, nicht auf CPU-Arbeit) —
1 Mio. Dateien bewusst nicht gemessen (laut dieser Roadmap "optional").
Noch offen aus dieser Phase: Ausschlussfenster für Scan-Startzeiten,
Mehrsprachigkeit, PostgreSQL-Option.

## Phase F — Aufräumfunktion (Quarantäne), gesonderte Nutzerfreigabe
War in keiner vorherigen Phase geplant — `AGENTS.md` Abschnitt 2 schloss
Lösch-/Verschiebeoperationen an Quellmedien ursprünglich als
"unverhandelbare Sicherheitsregel" aus und sah das ausdrücklich nur als
"eigenes, späteres Projektfeature mit gesonderter Benutzerfreigabe" vor.
Diese Freigabe ist am 29.12.2026 erteilt worden.

**Umgesetzt 29.12.2026 (siehe PROJEKTSTATUS.md):** Env-gesteuertes
(`MDI_QUARANTINE_DIR`, Default aus) + pro Root freizuschaltendes
(`cleanup_enabled`, nur bei bestätigt beschreibbarem Mount) Verschieben
bestätigter Exakt-Duplikate in ein konfigurierbares Quarantäneverzeichnis.
Kein Löschen. `AGENTS.md` entsprechend um eine eng gefasste, dokumentierte
Ausnahme ergänzt.

## Pflicht-Testmatrix
| Test | Erwartung |
|---|---|
| exakte Kopien mit anderem Namen/Extension | Vollhash gleich; Bytevergleich optional bestätigt, Type-Mismatch erklärt |
| gleiche Dateigröße, unterschiedlicher Inhalt | keine exakte Gruppe |
| identischer Teilhash, unterschiedliche Mitte | Vollhash unterscheidet |
| leere Dateien | eigene Klasse, 0 Byte Platz |
| Hardlink mit zwei Namen | Alias bzw. Hardlink, kein doppeltes Platzpotenzial, wenn zuverlässig erkannt |
| Alice/Unicode/Umlaute/Spaces/Quotes/Newlines/führender Bindestrich | Scan stabil, sichere Anzeige/Export, keine Shell-Injection |
| Symlink zu /etc oder QR-/Path-Traversal-Eingabe | kein Zugriff außerhalb Root |
| parallele Dateiänderung während Hash | stale/retry, keine falsche Gleichheit |
| Root verschwindet, I/O-Error, Disk RO, leerer Root nach Mountverlust | Fehler/unvollständig; keine falsche Missing-Massenmarkierung |
| Scanner auf :ro Volume | vollständiger lesender Scan, alle Mutationsversuche technisch verhindert |
| überlappende logische Wurzeln | blockiert/entdoppelt, Warnung |
| /mnt/user und /mnt/disk1 derselben Medien | nicht gemeinsam aggregieren/konfigurationsseitig trennen |
| Neustart und Abbruch während Scan | Recovery, kein unvollständiges Resultat als vollständig |
| Film + Release-Tags | Kandidat auch bei ungleichen Namen |
| Titel mit Jahreszahl 1917 / 2001 | Zahl als plausibler Titel bewahrt |
| Original und Remake | unterschiedliche IDs/Jahre als Konflikt |
| Film, Film 2, Director's Cut | getrennte Werk-/Variantenlogik |
| S01E01 vs S01E02, Mehrfachepisode | nicht unbelegt gleich klassifiziert |
| gleiche Provider-ID, unterschiedliche Sprache/Qualität/Edition | Werkgleich, Varianten sichtbar |
| unterschiedliche Provider-IDs trotz identischem Titel | Konflikt; keine automatische Zusammenführung |
| falsche/fehlende lokale NFO, ungültiges XML/XXE | kein Netz-/Datei-Zugriff durch Parser, Herkunft/Fehler sichtbar |
| gleiche IDs aus zwei Quelle, unterschiedliche Werte | beide Behauptungen erhalten, Entscheidung erklärbar |
| JPEG verkleinert/rotiert/Crop, GIF Frames | geeignete Ähnlichkeit, Grenzen und unbekannte Animation korrekt |
| Video Reencode/längeres Intro/Trailer | perzeptueller Voll- oder Teiltreffer, nie Byteidentität aus Stichprobe |
| MP3 und FLAC gleicher synthetischer Aufnahme, anderes Master | technische Unterschiede, Fingerprintbefund separat |
| fehlende Bitrate, HDR, Tonspur; upscaled Video | unbekannt, keine unbegründete Gewinnerwahl |
| Audio laut/leise bei gleichem Inhalt | Lautheit ist kein Qualitätsgewinner |
| A≈B≈C, A nicht ähnlich C | keine unbegründete transitive Gruppe |
| Überlappende Matchgruppen/Review keep | Platzpotenzial nur einmal zählen |
| unvollständiger/ändernder Metadatenindex | stale, kein falscher Fortschritt |
| Jellyfin mehrere Seiten, MediaSources, Pfadgrenzen | vollständige Pagination und eindeutiges Mapping |
| API 401/429/5xx, Timeout, unerwartete Redirects | sichtbar, Backoff, keine Secrets, offline weiter |
| CSV Zellen beginnen mit = + - @, HTML-Tags im Tag | sichere Exporte und UI, keine Ausführung |
| Admin/Viewer, CSRF, fehlende Auth | Zugriff gesperrt, kein Secret-Leak, Setup nur einmal |
| aktive Jobs bei mehreren UI-Clients | kein doppelter Runner; Gruppenergebnisse konsistent |
| Cache voll, DB busy, Worker-Timeout | kontrollierter Fehler, begrenzte Ressourcen, keine Quelldateiänderung |

Zusätzlich gelten die verbindlichen UX-Akzeptanztests in docs/08_TABELLENVERGLEICH_UND_UX.md.

## Release-Check je Phase
- pytest, Lint, Typecheck, Frontend Unit/E2E relevanter Flows; Build und Docker-Smoke-Test. Nachweise und nicht getestete Umgebung offen dokumentieren.
- Neues Schema migrierbar, echte Daten bleiben erhalten; Testbackup/Recovery für Appdata.
- Temporäre synthetische Dateien löschen nur im kontrollierten Testverzeichnis.
- README, API-Schema, Dokumentspezifikation und PROJEKTSTATUS aktuell.
- Security-Review auf Medien-Schreibzugriff, Secrets, Path-Traversal, XSS, Prozessausführung und Root-Isolation.
- Keine Phase gilt als fertig, wenn nur statische UI oder Mockdaten existieren.
