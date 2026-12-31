# Projektstatus

Stand: 27.12.2026 · initialer Entwicklungsauftrag

## Phasen
- [x] A — Grundgerüst, Auth, Root-Scan, exakte Treffer, UI, CSV (implementiert, automatisiert und manuell getestet; Docker-Build + Unraid-Installation erfolgreich auf echtem Host durchgeführt, siehe unten)
- [x] B — Fuzzy-Namen, Metadaten, technische Qualitätsmerkmale (Slices 1–4 umgesetzt, siehe unten)
- [ ] C — Jellyfin und weitere optionale Metadaten-Connectoren
- [x] D — Bild-, Video- und Audio-Fingerprints (perzeptuelle Ähnlichkeitssuche ohne Namenshinweis umgesetzt, siehe unten; zusätzliche Bild-/Audioqualitätsindikatoren wie Schärfe/Belichtung/LUFS bewusst noch nicht Teil davon)
- [ ] E — Produktisierung, Planung, Benchmarks, Unraid-Deployment

## Noch zu klären (erst zur Installation)
- Tatsächliche Medienfreigaben, welche Pools/Downloads separat scanbar sein sollen.
- Jellyfin-Version und interne Pfadmappings, API-Key (niemals im Repo/Chat-Log).
- Gewünschte Qualitätsprofile, bevorzugte Audio-/Untertitelsprachen.
- Scan-Zeitfenster und CPU-/RAM-Budget.
- Ob lokale Vorschauen oder weitere Connectoren gewünscht sind.

## Bekannte Einschränkung
Kandidatenscores/Beispielwerte aus der ursprünglichen Spezifikation sind weiterhin nicht kalibrierte Startwerte. Der **Docker-Build/-Start selbst wurde in dieser Entwicklungsumgebung nicht ausgeführt** (keine Docker-CLI verfügbar, `docker --version` → command not found). Dockerfile/Compose wurden sorgfältig erstellt und ein Teil der Startlogik (Alembic-Migration + Uvicorn + statisches Frontend) außerhalb von Docker gegen eine identisch aufgebaute Verzeichnisstruktur erfolgreich nachgestellt (siehe Protokoll unten und `docker/README.md`), ein echter `docker build`/`docker compose up` auf einem Docker-fähigen Host steht aber noch aus und sollte vor einem Release nachgeholt werden.

## Phase A — Umsetzung (28.12.2026)

### Implementierte Komponenten
- **Backend** (`backend/`, Python 3.13, FastAPI 0.115/SQLAlchemy 2.0/Alembic 1.14/SQLite WAL): Auth (Cookie-Session + CSRF, bcrypt, Admin/Viewer-Rollen, Einmal-Bootstrap-Token), Pfad-/Mount-Sicherheit (`app/path_safety.py`: Root-Allowlist unter `scan_base`, keine Verzeichnissymlinks, keine Dateisymlinks, `/proc/self/mountinfo`-RO-Prüfung mit Fail-Closed, `MDI_ALLOW_UNVERIFIED_RO` nur für Entwicklung), Scanner/Job-Worker (`app/scanner.py`, `app/worker.py`: Inventar → Teilhash → Vollhash → Gruppierung, kooperatives Pause/Abbruch, Crash-Recovery, Idempotenz), REST-API (`app/routers/`: auth, health, roots, jobs, files, groups, matches, reviews, comparisons, exports, settings, dashboard, users), Alembic-Migration `b421925849ff` (initiales Schema).
- **Frontend** (`frontend/`, React 18/TypeScript strict/Vite 6/React Query 5/React Router 7): Setup/Login, Dashboard, Scans (Root-Verwaltung, Jobsteuerung mit Pause/Fortsetzen/Abbrechen), Dateien (serverseitig paginierte/filterbare Tabelle), Treffer (gruppierte Duplikat-Tabelle, Vergleichsmatrix für 2–6 Dateien, Review mit Notiz und hypothetischem Sparpotenzial, CSV-Export), Einstellungen (Benutzerverwaltung, Theme). Dunkelmodus als Default gemäß docs/05.
- **Docker** (`docker/`): Mehrstufiges Image (Node-Build für Frontend, Python-Slim-Laufzeit), nicht-root User, Entrypoint führt `alembic upgrade head` vor Prozessstart aus. `docker-compose.yml` (Repo-Root) für lokale Tests mit synthetischen Fixtures (`docker/dev/generate_fixtures.sh`); `examples/compose.example.yml` bleibt die Unraid-Produktionsvorlage.

### Testnachweise
- `cd backend && .venv/Scripts/pytest -q` → **39 passed, 4 skipped** (Skips sind Windows-Plattformgrenzen: Symlink-Erstellung ohne erhöhte Rechte, Hardlink-Dev/Inode außerhalb SQLites 64-Bit-Bereich auf diesem Rechner — auf dem Ziel-Linux/Docker-Host erwartbar lauffähig).
- `.venv/Scripts/ruff check app tests` → "All checks passed!".
- `cd frontend && npm run build` (`tsc --noEmit && vite build`) → 97 Module, 0 Fehler. `npm audit` → 0 Vulnerabilities (react-router-dom auf `^7.18.8` angehoben, siehe Abweichungen/Fehler unten).
- **Manueller Browser-Durchlauf** (echte laufende App, kein Mock): Setup → Login → Dashboard (leer) → Scan-Wurzel anlegen → Scan starten (Profil "exact") → Job "Abgeschlossen" (3 entdeckt, 0 Fehler) → Treffer-Seite zeigt genau 1 exakte Duplikatgruppe (2 Dateien, Vollhash identisch, eindeutige Datei korrekt ausgeschlossen) → Vergleichsmatrix geöffnet, Belege und hypothetisches Sparpotenzial korrekt berechnet (136,72 KiB bei einer markierten Behalten-Datei) → Review gespeichert (Status "Geprüft" + Notiz), nach Reload persistent → CSV-Export per curl verifiziert (BOM, JSON-Metadatenkopfzeile, Formel-Injection-Escaping, Review-Status enthalten) → Dateien-Seite zeigt alle 3 Dateien korrekt, darunter die größenbedingt nie gehashte eindeutige Datei ("Nicht analysiert") → Browser-Konsole/Netzwerk ohne unerwartete Fehler.
- Docker-Entrypoint-Logik (Alembic-Migration, danach Uvicorn-Start, statisches Frontend-Ausliefern) außerhalb von Docker gegen eine 1:1 nachgebaute `/app`-Verzeichnisstruktur erfolgreich nachvollzogen (siehe `docker/README.md`); der eigentliche `docker build`/`docker compose up` ist **ungetestet** (keine Docker-CLI in dieser Umgebung).

### Während der Umsetzung gefundene und behobene Fehler
- SQLite-`INTEGER`-Überlauf bei `st_ino`/`st_dev` auf diesem Windows-Testrechner (Werte außerhalb des signierten 64-Bit-Bereichs) → `_safe_bigint()` klemmt auf `None` statt abzustürzen.
- `pathlib.Path("/etc").is_absolute()` ist unter Windows `False` (kein Laufwerksbuchstabe) — echtes, plattformübergreifendes Traversal-Risiko, nicht nur Windows-Artefakt: `validate_relative_browse_path()` und `resolve_root_path()` (Root-Anlage per API) zusätzlich auf führenden `/`/`\` geprüft, sonst hätte eine Pfadangabe wie `/etc` fälschlich als "nicht absolut" statt als Sicherheitsverstoß behandelt werden können. **Der zweite Fall (`resolve_root_path`) wurde erst beim manuellen Browser-Test am 28.12. entdeckt**, als das Anlegen einer Scan-Wurzel mit einem korrekten `/scan/...`-Pfad fälschlich abgelehnt wurde.
- `POST /roots` akzeptierte anfangs einen Pfad außerhalb von `scan_base` (sollte hart ablehnen): `validate_root_is_usable()` fängt `PathSafetyError` ab und wandelt sie in einen weichen Status um (richtig für Re-Validierung/Deaktivieren, falsch für die Erstanlage) — `create_root` ruft jetzt zusätzlich `resolve_root_path()` direkt auf, die bei einer Sicherheitsverletzung hart ablehnt, bevor irgendetwas in die DB geschrieben wird.
- Mehrere `DetachedInstanceError` in Scanner-Tests durch `expire_on_commit=True` nach Sessionende behoben (ID vor Session-Schluss als Plain-String sichern).
- CSV-Formel-Injection-Test und Review-Status-Filter-Test hatten falsche Assertions (BOM vor der Metadatenzeile, Escape-Zeichen-Position) — korrigiert.
- `react-router-dom` (alle Versionen `6.0.0–7.18.2`) mit mehreren Sicherheitsadvisories (offene Redirects, ReDoS) → Upgrade auf `^7.18.8`.

### Abweichungen zur vorgeschlagenen Architektur (docs/03, docs/04)
- YAML-Konfiguration (`examples/config.example.yml`) wird **nicht** automatisch als Root-Liste übernommen, sondern nur für weiche Limits/Defaults gelesen; Scan-Wurzeln werden ausschließlich über Admin-API/DB verwaltet (bewusste Entscheidung für Phase A, siehe `app/config.py`-Kommentar).
- Pagination ist einfaches Offset/Limit mit deterministischem `ORDER BY ..., id ASC`-Tiebreaker statt echtem Keyset/Cursor — bei Phase-A-Größenordnung akzeptabel, für spätere Skalierung (100k–1M Einträge laut docs/03) als Verbesserung vorzumerken.
- `GET /groups` lädt aktuell alle Gruppen und filtert/sortiert nach berechneten Aggregatfeldern in Python statt vollständig in SQL — dokumentierte Skalierungsgrenze, nicht für sehr große Bestände geeignet.
- Zusätzliche, nicht in docs/04 tabellierte **Benutzerverwaltungs-API** (`GET/POST /api/v1/users`, `PATCH /api/v1/users/{id}`, nur Admin) ergänzt — ohne sie wäre das Admin/Viewer-Rollensystem nicht nutzbar gewesen (kein Weg, einen zweiten Account anzulegen).
- Zusätzliches Feld `setup_complete` im öffentlichen (nicht authentifizierten) `GET /api/v1/health` ergänzt, damit das Frontend vor dem Login zwischen Setup- und Login-Seite unterscheiden kann (nicht sicherheitsrelevant, keine geheimen Daten).

### Docker-Build auf echtem Host verifiziert (28.12.2026)
Der Nutzer hat `docker build -f docker/Dockerfile -t media-duplicate-inspector:local .` erfolgreich auf seinem eigenen Unraid-Server ausgeführt (`Successfully built ... Successfully tagged media-duplicate-inspector:local`) — damit ist der zuvor als offen markierte Punkt "echter Docker-Build auf Docker-fähigem Host" erledigt. Beim anschließenden Einrichten über Unraids Docker-WebUI zeigte sich, dass das "Quelle"/Repository-Feld versehentlich die GitHub-URL statt des Image-Namens enthielt (`docker: invalid reference format`) — behoben durch Eintragen von `media-duplicate-inspector:local`. Auch aufgefallen: Unraids vereinfachte "Add Container"-Oberfläche (neuere Version, dockerMan-basiert) bietet kein freies "Extra Parameters"-Textfeld wie die klassische UI — die Sicherheits-Flags (`--user`, `--read-only`, `--cap-drop=ALL` usw.) lassen sich dort nicht direkt eintragen, sondern nur über eine Docker-Vorlagen-XML (`<ExtraParams>`), siehe nächster Abschnitt.

### Ein-Klick-Installation vorbereitet (28.12.2026, auf expliziten Nutzerwunsch)
Nutzerwunsch: alles in GitHub vorbereiten, damit die Installation/Aktualisierung auf dem Server ohne manuellen `docker build` und ohne Abtippen einzelner Felder funktioniert. Umgesetzt (bewusst vor Phase E vorgezogen, da explizit angefordert, aber keine offizielle Unraid-Community-Applications-Listung):
- `.github/workflows/docker-publish.yml`: baut bei jedem Push auf `main` automatisch und veröffentlicht nach `ghcr.io/mrder/media-duplicate-inspector:latest` (+ `sha-<kurz>`-Tag). Nutzt den automatischen `GITHUB_TOKEN`, keine zusätzlichen Secrets nötig. Einmalig manuell nötig: Package-Sichtbarkeit nach dem ersten Lauf auf "Public" stellen (GitHub erlaubt das nicht automatisiert ohne zusätzliche Berechtigungen).
- `unraid-templates/media-duplicate-inspector.xml`: fertige Unraid-Docker-Vorlage mit allen Feldern inkl. `<ExtraParams>` für die Sicherheits-Flags, die im vereinfachten Add-Container-Formular fehlen. Zwei Einrichtungswege dokumentiert in `unraid-templates/README.md`: direkt nach `/boot/config/plugins/dockerMan/templates-user/` kopieren (funktioniert ohne Zusatz-Plugin, passend zum beim Nutzer beobachteten dockerMan-Setup) oder über das Community-Applications-Plugin "Template Repositories".
- XML lokal gegen `xml.dom.minidom` auf Wohlgeformtheit geprüft (kein Unraid-Host hier verfügbar für einen echten Vorlagen-Import-Test).

**Verifiziert (28.12.2026):** GitHub-Actions-Lauf war grün (`gh run watch`, 39s). Package-Sichtbarkeit vom Nutzer auf Public gestellt, `docker pull ghcr.io/mrder/media-duplicate-inspector:latest` auf Tower erfolgreich. Beim ersten Vorlagen-Import stimmte der Dateiname nicht mit Unraids Konvention überein: eigene Vorlagen müssen `my-<Name>.xml` heißen (nicht nur `<Name>.xml`), sonst liest dockerMan weiter die alte, beim ersten fehlgeschlagenen manuellen Versuch automatisch erzeugte Kurz-Vorlage. Nach Umbenennen in `my-media-duplicate-inspector.xml` hat Unraid die Vorlage korrekt übernommen (Repository/ExtraParams bestätigt per `cat`/`grep`), Container gestartet, Setup-Seite der echten App im Browser erreichbar und funktionsfähig (Screenshot: „Ersteinrichtung"-Formular mit Token/Benutzername/Passwort). `unraid-templates/README.md` sollte um den `my-`-Präfix-Hinweis ergänzt werden (TODO, siehe Entwicklungsprotokoll).

**Entscheidung zum Erstanmeldungs-Setup:** Nutzer explizit gefragt, ob der einmalige Token-basierte Admin-Anlage-Schritt durch optionale ENV-Variablen (z. B. `MDI_BOOTSTRAP_USERNAME`/`MDI_BOOTSTRAP_PASSWORD`) ersetzbar sein soll. Entscheidung: **beim Token-Verfahren bleiben** — Passwort soll nicht in `docker inspect`/Unraid-Container-Konfiguration/Backups sichtbar landen, passend zu AGENTS.md ("kein Default-Passwort", Secrets nicht in Logs/Exporten). Keine Code-Änderung nötig; der Schritt läuft ohnehin nur einmalig pro Installation (kein Trigger bei jedem Container-Neustart, solange schon ein Admin existiert).

Auf Nutzerwunsch zusätzlich umgesetzt: `ensure_bootstrap_token()` loggt den Tokenwert jetzt zusätzlich im Klartext (zuvor nur Dateipfad referenziert), damit er über Unraids WebUI-Logs ohne SSH/Konsole abrufbar ist. Sicherheitsabwägung: `POST /api/v1/auth/setup` lehnt jeden Versuch ab, sobald irgendein User existiert (unabhängig vom Tokenwert), die Datei wird nach erfolgreichem Setup gelöscht — der Token ist nur bis zur ersten Admin-Anlage gültig, und wer die Container-Logs lesen kann, hat ohnehin schon volle Hostkontrolle.

### Zwei Bugs aus dem Live-Test auf Unraid behoben (28.12.2026)
1. **Login nach Setup schlug mit „Nicht angemeldet" fehl:** Ursache war `MDI_COOKIE_SECURE=1` (Image-Default) bei Zugriff über reines `http://` ohne TLS-Proxy — der Browser verwarf den Session-Cookie stillschweigend. Der Admin-Account wurde dabei korrekt angelegt, nur das automatische Einloggen scheiterte; ein zweiter Versuch zeigte dann irreführend „Token ungültig" (weil der Token nach erfolgreicher Anlage schon gelöscht war). Fix: `unraid-templates/media-duplicate-inspector.xml` und `examples/compose.example.yml` setzen jetzt explizit `MDI_COOKIE_SECURE=0` als Default für direkten LAN-Zugriff, mit Hinweis, bei vorgeschaltetem TLS-Reverse-Proxy auf `1` zu stellen.
2. **`/setup`, `/scans`, `/treffer` usw. gaben beim Direktaufruf/Neuladen einen harten 404 zurück:** Die `StaticFiles`-Mount kennt keine SPA-Fallback-Logik. Fix: eigene `_SPAStaticFiles`-Klasse in `app/main.py` liefert für alle Nicht-API-GET-404s `index.html` aus, damit React Router die Route im Browser übernehmen kann; echte falsche `/api/v1/...`-Pfade bleiben ein normaler 404. Manuell gegen die echte App verifiziert (siehe Entwicklungsprotokoll).

### Erkannte Verzeichnisse statt manueller Pfad-Eingabe (28.12.2026, auf Nutzerwunsch)
Nutzer bemängelte, Scan-Pfade doppelt angeben zu müssen: einmal als Docker-Mount (ENV/Volume), dann nochmal als Freitext im "Root anlegen"-Formular. Neu: `GET /api/v1/roots/discover` (admin-only, rein lesend) listet Verzeichnisse direkt unterhalb von `scan_base`, die noch keine Root sind, inkl. RO-Validierungsstatus. Frontend zeigt sie in `ScansPage.tsx` als Karte "Erkannte Verzeichnisse" mit Ein-Klick-"Aktivieren" (POST `/roots` mit Verzeichnisname als Label). Das manuelle Formular bleibt als "Manuell eintragen (optional, z. B. Unterordner)" für Sonderfälle erhalten. Sicherheitsinvariante aus AGENTS.md bleibt gewahrt: nichts wird automatisch angelegt oder aktiviert, jede Freigabe bleibt ein expliziter Admin-Klick ("explizite Allowlist"), der Discover-Endpoint schlägt nur vor. Getestet: 2 neue Backend-Tests (`test_discover_lists_unconfigured_subdirs_and_excludes_configured`, `test_viewer_cannot_discover_roots`, 41 passed/4 skipped gesamt, ruff clean), Frontend `tsc --noEmit` + Build sauber, End-to-End manuell im Browser verifiziert (Setup → Login → Scans-Seite → Verzeichnis per Klick aktiviert, erscheint sofort in der Root-Tabelle und verschwindet aus der Erkannt-Liste).

### Label-Umbenennen ergänzt + Vorlagen-Beispielpfad entschärft (28.12.2026)
Nutzer hatte in Unraid den einzigen vorgesehenen Beispiel-Pfad ("Scan-Wurzel 1 (Beispiel: Filme)", Target `/scan/filme`) mit seinem kompletten, mehrere Kategorien enthaltenden Media-Ordner belegt — die App zeigte das Verzeichnis dadurch irreführend als "filme" an, obwohl das weder der echte Ordnername noch der Inhalt war, und es gab keine Möglichkeit, das Label nachträglich zu ändern. Zwei Fixes: (1) `RootsTable` in `ScansPage.tsx` bekommt einen "Umbenennen"-Button mit Inline-Eingabefeld (nutzt das bereits vorhandene `PATCH /roots/{id}` mit `label`, keine Backend-Änderung nötig). (2) Die Unraid-Vorlage benennt das Beispielfeld in das neutrale "Scan-Wurzel 1" / Target `/scan/wurzel1` um und erklärt in der Beschreibung, dass Unterordner automatisch mitgescannt werden und das App-Label frei umbenennbar ist, unabhängig vom technischen Pfad. Frontend `tsc --noEmit` + Build sauber, Rename-Flow end-to-end im Browser verifiziert (Label "filme" → "Media" geändert, Pfad unverändert).

## Phase B, Slice 1 — Technische Metadaten (28.12.2026, auf expliziten Nutzerwunsch)

Nutzer hat klargestellt, dass das eigentliche Gesamtziel über Phase A (reine Inventur + exakte Byte-Duplikate) hinausgeht: Bilder/Musik/Videos tracken, Duplikate *und ähnliche* Dateien finden, mit Prozent-Übereinstimmung, Qualitätsangabe, echten Metadaten und Erstellungsdatum ("ich will ja das gesammte tool haben"). Das entspricht Phase B aus docs/06. Phase B ist selbst zu groß für einen Schritt (Fuzzy-Namensabgleich, technische Metadaten, Qualitätsregeln, volle Tabellen-UX/Export) — deshalb in Slices aufgeteilt, mit explizitem Plan (Plan-Mode, vom Nutzer bestätigt).

**Slice 1 (dieser Abschnitt): echte technische Metadaten aus den Dateien selbst extrahieren.**
- Neue Tabelle `media` (1:1 zu `files`, Migration `c1f32bd4486d`): Auflösung, Dauer, Framerate, Video-/Audio-Codec, Container, Bitrate, Bittiefe, Audio-Kanäle/-Sprachen, Untertitel-Sprachen, HDR-Hinweis (Video); Abmessungen, Format, Transparenz, Animation, EXIF-Aufnahmedatum (Bild); Codec, Abtastrate, Kanäle, Bitrate, verlustfrei/-behaftet (Audio); dazu Herkunft/Status/Fehlertext für Nachvollziehbarkeit.
- Neues Modul `backend/app/metadata_extractor.py`: `extract_video_audio()` ruft `ffprobe` ausschließlich als Argumentliste auf (keine Shell-Interpolation), mit Timeout und Ausgabegrößenlimit, JSON-Parsing als untrusted Input; `extract_image()` nutzt Pillow mit `ImageOps.exif_transpose` (EXIF-Orientierung), explizitem `Image.MAX_IMAGE_PIXELS` (Decompression-Bomb-Schutz) und sauberer Fehlerbehandlung (`DecompressionBombError`, `UnidentifiedImageError`, `OSError`). Coverbild-Streams in Audiodateien werden korrekt nicht als primäres Video interpretiert. Kein erfundenes Aufnahmedatum — nur wenn EXIF-Tag vorhanden und plausibel parsbar.
- Neue Scanner-Stufe `_extract_metadata` (`app/scanner.py`), analog zum bestehenden Hash-Stufen-Muster: läuft nach `hash`/`match` im Profil "exact", idempotent (überspringt Dateien mit unverändertem `stat_signature` + Analyseversion), Fehler pro Datei werden geloggt, brechen den Job nie ab.
- API: `MediaOut`-Schema, `FileOut.media`, `GET /files` um `min_duration_ms`/`max_duration_ms` und einen neuen sortierbaren Feld `duration` erweitert (Listenendpunkt lädt `Media`-Zeilen gebündelt, kein N+1).
- Frontend: neue Tabellenspalte "Auflösung/Dauer" (sortierbar), Dateidetailpanel zeigt echte technische Metadaten typabhängig (Video/Bild/Audio), unterscheidet klar "Nicht analysiert" / "Fehler: ..." / "Nicht auswertbar" vom bisherigen Platzhaltertext.
- Docker: `ffmpeg` (liefert `ffprobe`) in der Runtime-Stage ergänzt; `Pillow==11.1.0` in `requirements.txt`.

**Ausdrücklich noch nicht Teil von Slice 1 (AGENTS.md: kein Feature als fertig verkaufen, das nur Teilschritt ist):**
- Slice 2: Fuzzy-Namensabgleich (Titel/Jahr/Edition/Episode-Parser, RapidFuzz-Score), Prozent-/Ähnlichkeits-Anzeige, "Kandidat"-Gruppen neben exakten Treffern.
- Slice 3: Qualitätsregeln/Behaltensprofile, erweiterte Vergleichsmatrix mit Qualitätskriterien.
- Slice 4: Volle Tabellen-UX (Spaltenpresets, gespeicherte Ansichten), HTML/JSON-Export-Erweiterung um Metadatenfelder.
- Phase C (Jellyfin/Radarr/Sonarr) und Phase D (perzeptuelle Fingerprints) bleiben eigene, spätere Phasen.

**Testnachweise:**
- `pytest -q` → **54 passed, 4 skipped** (vorher 41; 13 neue Tests: 10 für `metadata_extractor.py` inkl. ffprobe-JSON-Parsing über gemockte Subprozesse — echtes `ffmpeg`/`ffprobe` ist in dieser Entwicklungsumgebung nicht installiert, daher über Mocks abgedeckt statt übersprungen —, 3 Scanner-Integrationstests inkl. eines mit echtem Pillow-generiertem JPEG samt EXIF-Datum und eines mit absichtlich kaputtem `.mkv`, der den fehlertoleranten Pfad ohne ffprobe-Binary verifiziert).
- `ruff check app tests` → "All checks passed!".
- `npx tsc --noEmit` + `npm run build` → 0 Fehler.
- **Manueller Browser-E2E-Durchlauf** (lokaler Scratch-Server, frischer Frontend-Build, echte Migration `alembic upgrade head`): Setup → Login → Scans-Seite → synthetisches Pillow-JPEG (640×480, EXIF-Datum 15.06.2019) über "Erkannte Verzeichnisse" aktiviert → Scan "exact" gestartet → Job "Abgeschlossen" (0 Fehler) → Dateien-Seite zeigt neue Spalte "640×480" statt leer → Detailpanel zeigt "Abmessungen: 640×480", "Format: JPEG", "Aufnahmedatum (EXIF): 15.06.2019, 10:00" — alles aus echter Extraktion, kein Mock.
- Docker-Build mit dem neuen `ffmpeg`-Paket **ungetestet** (keine Docker-CLI in dieser Umgebung, wie bei Phase A) — vor dem nächsten Deployment auf dem echten Server die GitHub-Actions-Logs bzw. den ersten Containerstart prüfen (`docker/README.md` entsprechend ergänzt).

### Entwicklungsprotokoll
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 27.12.2026 | Projektauftrag, Agentenregeln, Spezifikationen erstellt | Dokument-/Paketprüfung; keine App-Tests | Umsetzung Phase A |
| 27.12.2026 | V1.1: tabellarische Primäransicht, Vergleichsmatrix, Filter, Spalten, UX-Prototyp | JS-Syntax und Filter-/Vergleichslogik mit DOM-Teststub geprüft; echtes Browser-Rendering in dieser Umgebung nicht möglich, keine Server-/App-Tests | Umsetzung Phase A |
| 28.12.2026 | Phase A vollständig implementiert: Backend, Frontend, Docker/Compose | pytest 39/4 skipped, ruff clean, npm run build + audit clean, manueller Browser-E2E-Durchlauf (Setup/Login/Scan/Treffer/Vergleich/Review/CSV-Export), Docker-Entrypoint-Logik außerhalb von Docker nachvollzogen | Echter `docker build`/`docker compose up` auf Docker-fähigem Host; danach Phase B |
| 28.12.2026 | Erstes GitHub-Repo (öffentlich, mrder/media-duplicate-inspector) erstellt und gepusht; Docker-Build vom Nutzer auf eigenem Unraid-Server erfolgreich durchgeführt | `Successfully built`/`Successfully tagged` auf echtem Host (Nutzer-Protokoll) | Unraid-WebUI-Einrichtung, Sichtbarkeit Extra-Parameter-Feld |
| 28.12.2026 | GitHub Action (ghcr.io-Veröffentlichung) + Unraid-Vorlagen-XML ergänzt, auf expliziten Nutzerwunsch nach "Ein-Klick"-Installation | XML wohlgeformt geprüft (minidom); Actions-Lauf wird nach Push geprüft | GHCR-Package-Sichtbarkeit manuell auf Public stellen; echter Vorlagen-Import auf Unraid; Phase B |
| 28.12.2026 | Phase B, Slice 1: technische Metadatenextraktion (ffprobe/Pillow), neue `media`-Tabelle, API+UI-Anzeige, Docker-ffmpeg | pytest 54/4 skipped, ruff clean, tsc+build clean, Browser-E2E mit echtem Pillow-JPEG (Auflösung+Format+EXIF-Datum korrekt angezeigt) | Docker-Build mit ffmpeg ungetestet; Slices 2–4 (Fuzzy-Ähnlichkeit, Qualitätsregeln, volle Tabellen-UX) |

## Phase B, Slice 2 — Fuzzy-Namensabgleich (28.12.2026, auf expliziten Nutzerwunsch "vollständig fertig machen alles!")

**Slice 2 (dieser Abschnitt): Titel/Jahr/Edition/Episode aus Dateinamen erkennen und per Namensähnlichkeit transparente Kandidatenpaare bilden — ausdrücklich keine Gruppen und kein einzelner "Magie-Prozentwert" (docs/02 §1–3).**
- Neues Modul `backend/app/title_parser.py`: NFKC-Normalisierung + Casefold, Jahr "mit Vorsicht" (mehrere plausible Jahreszahlen in einem Namen, z. B. "1917"/"2001", führen bewusst zu *keinem* Jahr-Guess statt zu einer Rätselei), Release-Token (1080p, BluRay, x264, Sprachkürzel, Gruppentag) werden nur aus einem klar erkennbaren Release-Segment entfernt, nie aus beliebigen Titelwörtern/Sequel-Nummern/römischen Ziffern; Edition-Phrasen (Extended Cut, Director's Cut, …) separat als "unbestätigt" erfasst; SxxEyy- und `3x07`-Serienerkennung; Fallback auf Ordnernamen wenn der Dateiname keinen brauchbaren Titel liefert.
- Neues Modul `backend/app/name_matcher.py`: RapidFuzz `Ratio` **und** `Token-Sort-Ratio` als getrennte Merkmale (nicht nur Token-Set, wie von docs/02 gefordert), Sequel-Abwertung ("Film" vs. "Film 2" wird negativ gewichtet), Jahr-Konflikt nur bei beidseitig *bestätigtem* Jahr, Episoden-Konflikt erzwingt immer die Kategorie "Konflikt" unabhängig vom Namensscore. Gewichtung 0,60 Name / 0,20 Jahr / 0,20 Dauer, nur über tatsächlich vorhandene Achsen normalisiert; Belegabdeckung wird separat ausgewiesen. Fehlen Jahr *und* Dauer beide, bleibt das Paar auf "Namenshinweis" gedeckelt und wird nie als "Kandidat"/"starker Hinweis" angezeigt.
- Datenmodell: `Media` um `title_guess`, `title_guess_source`, `year_guess`, `year_confident`, `edition_raw`, `season`, `episode`, `episode_is_absolute`, `is_special`, `name_parse_version` erweitert (Migration `30191dd68173`), wie in docs/04 für Titel-/Jahr-/Edition-/Episodenfelder direkt auf der Media-Tabelle vorgesehen.
- Neue Scanner-Stufe `_match_names` (nach `metadata`, Profil "exact"): parst Titel für alle aktiven Videodateien, bildet Kandidatenpaare nur innerhalb grober Namens-Buckets (kein globaler O(n²)-Vergleich), überspringt bereits exakt-duplizierte Paare (Vollhash-Treffer), begrenzt über konfigurierbare Limits (`name_match_top_k`, `name_match_max_pairs`), idempotent bei erneutem Scan. Ergebnisse als neue `MatchRecord`-Zeilen mit `method="name_fuzzy"` — bewusst **einzelne Paare, nicht transitiv zu Gruppen vereinigt** (A≈B, B≈C erzwingt nicht A≈C), passend zur bereits vorhandenen generischen Review-Funktion für `target_type="pair"`.
- API: `GET /matches` (bereits aus Phase A vorhanden) liefert jetzt zusätzlich `left_relative_path`/`left_root_label`/`right_relative_path`/`right_root_label` (gebündelt geladen, kein N+1) für die Anzeige ohne Zusatzabfragen; `MediaOut` liefert die neuen Titel-/Jahr-/Edition-/Episodenfelder; Review über `PUT /reviews/pair/{id}` unverändert wiederverwendet.
- Frontend: neue Karte "Kandidaten (Namensähnlichkeit)" auf der Treffer-Seite — eigene, von den exakten Duplikatgruppen getrennte Tabelle mit Kategorie-Filter, je Zeile einzeln ausgewiesenen Belegen (Namensähnlichkeit, Jahr-Abgleich, Dauer-Abgleich, Belegabdeckung — kein einzelner Prozentwert), Konflikthinweisen, "Vergleichen"-Knopf (bestehende Vergleichsmatrix-Komponente) und eigenem Review-Formular je Paar; Dateidetailpanel zeigt erkannten Titel/Jahr/Edition/Staffel-Episode als klar als "unbestätigt" markierten Hinweis.

**Ausdrücklich noch nicht Teil von Slice 2:**
- Fuzzy-Abgleich für Musik/Audio (Titel/Album-basiert) — nur Video in diesem Slice, wie in der Roadmap für Slice 2 vorgesehen.
- Slice 3: Qualitätsregeln/Behaltensprofile, erweiterte Vergleichsmatrix mit Qualitätskriterien.
- Slice 4: Volle Tabellen-UX (Spaltenpresets, gespeicherte Ansichten), HTML/JSON-Export-Erweiterung um Namenskandidaten.
- Provider-IDs (TMDb/TVDB) für "starke" Serienidentität — laut docs/02 erst mit Phase C/Metadaten-Providern vorgesehen, hier bewusst nicht vorweggenommen.
- Phase C (Jellyfin/Radarr/Sonarr) und Phase D (perzeptuelle Fingerprints) bleiben eigene, spätere Phasen.

**Testnachweise:**
- `pytest -q` → **79 passed, 4 skipped** (vorher 54; 25 neue Tests: 12 für `title_parser.py`, 10 für `name_matcher.py`, 2 neue Scanner-Integrationstests inkl. Idempotenz-Test, 1 neuer API-Test über den vollständigen Scan-Job-Pfad inkl. Review-Speicherung).
- `ruff check app tests` → "All checks passed!".
- `npx tsc --noEmit` + `npm run build` → 0 Fehler.
- **Manueller Browser-E2E-Durchlauf** (zweiter lokaler Scratch-Server, frischer Frontend-Build, echte Migration `alembic upgrade head`): zwei ähnlich benannte, aber inhaltlich unterschiedliche Fake-".mkv"-Dateien ("Interstellar.2014...1080p.BluRay.x264-GROUP" und "...2160p.HEVC-GROUP2") plus eine völlig unabhängige dritte Datei ("Completely.Unrelated.Show.S01E01") → Scan "exact" gestartet → Treffer-Seite zeigt unter "Kandidaten (Namensähnlichkeit)" genau das Interstellar-Paar mit Kategorie "Starker Namenshinweis" und einzeln ausgewiesenen Belegen ("Namensähnlichkeit: 100 · Belegabdeckung: 80 · Jahr-Abgleich: 100"), die unabhängige dritte Datei erscheint korrekt *nicht* als Kandidat → "Vergleichen" öffnet die bestehende Vergleichsmatrix für das Paar → Review mit Notiz gespeichert (`PUT /reviews/pair/{id}` → 200 OK, per Netzwerk-Log verifiziert). Die drei Fake-Dateien sind keine echten Videocontainer, daher schlägt die ffprobe-Metadatenextraktion je Datei fehl (3 erwartete, bereits aus Slice 1 getestete Fehler, Job dennoch "Mit Fehlern" abgeschlossen) — das bestätigt zugleich den fehlertoleranten Pfad: die Namenserkennung läuft trotz fehlgeschlagener technischer Metadaten weiter, da sie rein auf dem Dateinamen basiert.
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung, wie bei Slice 1) — Slice 2 fügt keine neue Systemabhängigkeit hinzu (RapidFuzz ist reines Python-Paket), daher geringeres Risiko als bei Slice 1.

## Zwischenschritt — Unraid-Vorlage: weitere optionale Scan-Pfade (28.12.2026)

Nutzer meldete während eines echten Testlaufs auf dem Server (Job "Mit Fehlern", 126.600 entdeckt, 4 Fehler — siehe unten) den Bedarf, mehrere getrennte Laufwerke/Freigaben scannen zu können. **Kein Code-/Env-Change nötig:** Die Architektur unterstützt das bereits vollständig — `MDI_SCAN_BASE=/scan` ist die einzige Allowlist-Grenze, jede weitere Freigabe wird einfach auf einen weiteren Unterordner darunter gemountet (bereits in docs/03 mit 5 Beispielen dokumentiert). Einzige echte Lücke: Die Unraid-Vorlage bot bisher nur ein vorgefertigtes Pfad-Feld.
- `unraid-templates/media-duplicate-inspector.xml`: zwei weitere, **optionale** `Config Type="Path"`-Felder ergänzt ("Scan-Wurzel 2"/"Scan-Wurzel 3", `Required="false"`, leer lassbar, `/scan/wurzel2`/`/scan/wurzel3`), `Display="advanced-hide"` (ein Klick entfernt, nicht in der Basisansicht).
- `docs/03_ARCHITEKTUR_UND_UNRAID.md`: Klarstellungssatz ergänzt, dass es keine separaten Umgebungsvariablen pro Freigabe braucht.
- Die 4 Fehler im Screenshot (`[Errno 13] Permission denied` auf einzelnen `.sfv`/`.srr`-Begleitdateien) sind ein host-seitiges Dateirechte-Problem (Dateien nicht lesbar für die Container-UID 99:100), kein App-Fehler — der Job lief korrekt mit Status "Mit Fehlern" durch, keine Codeänderung erforderlich.
- Verifikation: XML wohlgeformt geprüft (`python -m xml.dom.minidom`); reine Vorlagenänderung, kein App-Code betroffen, daher keine pytest/Build-Prüfung nötig.

### Entwicklungsprotokoll
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 27.12.2026 | Projektauftrag, Agentenregeln, Spezifikationen erstellt | Dokument-/Paketprüfung; keine App-Tests | Umsetzung Phase A |
| 27.12.2026 | V1.1: tabellarische Primäransicht, Vergleichsmatrix, Filter, Spalten, UX-Prototyp | JS-Syntax und Filter-/Vergleichslogik mit DOM-Teststub geprüft; echtes Browser-Rendering in dieser Umgebung nicht möglich, keine Server-/App-Tests | Umsetzung Phase A |
| 28.12.2026 | Phase A vollständig implementiert: Backend, Frontend, Docker/Compose | pytest 39/4 skipped, ruff clean, npm run build + audit clean, manueller Browser-E2E-Durchlauf (Setup/Login/Scan/Treffer/Vergleich/Review/CSV-Export), Docker-Entrypoint-Logik außerhalb von Docker nachvollzogen | Echter `docker build`/`docker compose up` auf Docker-fähigem Host; danach Phase B |
| 28.12.2026 | Erstes GitHub-Repo (öffentlich, mrder/media-duplicate-inspector) erstellt und gepusht; Docker-Build vom Nutzer auf eigenem Unraid-Server erfolgreich durchgeführt | `Successfully built`/`Successfully tagged` auf echtem Host (Nutzer-Protokoll) | Unraid-WebUI-Einrichtung, Sichtbarkeit Extra-Parameter-Feld |
| 28.12.2026 | GitHub Action (ghcr.io-Veröffentlichung) + Unraid-Vorlagen-XML ergänzt, auf expliziten Nutzerwunsch nach "Ein-Klick"-Installation | XML wohlgeformt geprüft (minidom); Actions-Lauf wird nach Push geprüft | GHCR-Package-Sichtbarkeit manuell auf Public stellen; echter Vorlagen-Import auf Unraid; Phase B |
| 28.12.2026 | Phase B, Slice 1: technische Metadatenextraktion (ffprobe/Pillow), neue `media`-Tabelle, API+UI-Anzeige, Docker-ffmpeg | pytest 54/4 skipped, ruff clean, tsc+build clean, Browser-E2E mit echtem Pillow-JPEG (Auflösung+Format+EXIF-Datum korrekt angezeigt) | Docker-Build mit ffmpeg ungetestet; Slices 2–4 (Fuzzy-Ähnlichkeit, Qualitätsregeln, volle Tabellen-UX) |
| 28.12.2026 | Phase B, Slice 2: Fuzzy-Namensabgleich (Titelparser, RapidFuzz-Namensscore, transparente Einzel-Belege, Kandidatenpaare ohne Gruppenbildung) | pytest 79/4 skipped, ruff clean, tsc+build clean, Browser-E2E mit drei Fake-Videodateien (Kandidat korrekt erkannt, unabhängige Datei korrekt ausgeschlossen, Review gespeichert) | Docker-Build ungetestet (geringeres Risiko, reines Python-Paket); Slices 3–4 (Qualitätsregeln, volle Tabellen-UX) |
| 28.12.2026 | Unraid-Vorlage um 2 optionale Scan-Pfade ergänzt (echter Testlauf auf Server meldete Bedarf für mehrere Freigaben) | XML wohlgeformt geprüft; reine Vorlagen-/Doku-Änderung | Slice 3 (Qualitätsregeln) |

## Phase B, Slice 3 — Qualitätsregeln/Behaltensprofile + erweiterte Vergleichsmatrix (28.12.2026, auf expliziten Nutzerwunsch "Ja, Slice 3 starten")

**Slice 3 (dieser Abschnitt): Qualität als Nutzwert statt Rangfolge (docs/02 §4) und die Vergleichsmatrix auf die in docs/08 Abschnitt B beschriebenen sechs Sektionen erweitert.**
- Neues Modul `backend/app/quality_rules.py`: definiert Kriterien je Medienart (Video/Bild/Audio) aus den bereits vorhandenen Slice-1/2-Rohdaten, je Kriterium mit `direction` (higher_better/lower_better/prefer_true/informational). **Keine einzelne absolute Rangfolge, kein Gesamt-Score**: `evaluate_profile()` liefert pro Datei und Kriterium ein eigenständiges Verdikt (`vorteil`/`nachteil`/`hinweis`/`nicht_vergleichbar`/`gleich`), nie eine "beste Datei". Fehlende Werte führen immer zu `nicht_vergleichbar`, nie zu einer Abwertung. Bitrate ist nur **innerhalb desselben Codecs** vergleichbar (`comparable_group_key`), sonst explizit `nicht_vergleichbar` — direkte Umsetzung von "höhere Bitrate ist über Codecs hinweg nicht direkt vergleichbar". Laufzeit/Codec-Name/Container/Bildformat bleiben in jedem Profil rein informativ (nie Qualitätskriterium). Fünf Profile: "Ohne Wertung (Standard)" (zeigt nur Rohwerte, nie vorteil/nachteil — "kein Gewinnerzwang"), "Maximale technische Ausstattung", "Speicher sparen" (mit Mindestauflösungs-Hinweis, keine Löschregel), "Kompatible Wiedergabe" (unübliche Codecs werden als Hinweis, nie als Mangel gewertet), "Originaldatei/Verlustfreiheit" (mit explizitem Hinweis, dass FLAC kein Beweis für eine verlustfreie Quelle ist).
- API: `POST /comparisons` um `quality_profile` erweitert, `ComparisonFileOut` liefert `quality_results` sowie — für die neue Evidenz-Sektion — `match_category`/`match_conflicts`/`match_evaluated_at`/`match_stale` aus dem bereits geladenen `MatchRecord` (kein Zusatzquery); neuer Endpunkt `GET /comparisons/quality-profiles` für die Profilauswahl im Frontend.
- Frontend: `CompareMatrix.tsx` komplett auf sechs benannte Sektionen umgebaut (Identität, Speicher, Technische Eigenschaften, Metadatenquellen, Evidenz, Bewertung) statt einer flachen Zeilenliste; bei unpassender Medienart zeigt eine Zelle "nicht zutreffend" statt eines falschen Werts; Behaltensprofil-Dropdown mit Beschreibungstext; Qualitätsbewertung zeigt Einzelkriterien mit Verdikt-Text (nie Rot/Grün-Score, wie von docs/08 gefordert) plus eine rein deskriptive Zusammenfassungszeile; Evidenz/Konflikte/Qualitätsbewertung bleiben bei "Nur Unterschiede" immer sichtbar (`alwaysShow`), auch wenn sie zufällig identisch aussehen. Gemeinsame Label-Zuordnungen (`CATEGORY_LABELS`/`EVIDENCE_LABELS`) in `utils/evidenceLabels.ts` ausgelagert, von Treffer-Seite und Vergleichsmatrix gemeinsam genutzt (keine abweichenden Übersetzungen an zwei Stellen).
- Keine neue Scanner-Stufe, keine neue Migration: reine Auswertung vorhandener `Media`-Zeilen zur Anfragezeit.

**Ausdrücklich noch nicht Teil von Slice 3:**
- Benutzerdefinierte Behaltensprofile (nur die vier Beispielprofile aus der Spezifikation sind fest hinterlegt, keine Profil-Erstellung durch den Nutzer).
- Schwarzbild-/Unschärfe-/Artefaktindikatoren, VMAF/SSIM, LUFS/True-Peak/Clipping-Messung (laut docs/02 optional, hier nicht umgesetzt).
- Slice 4: volle Tabellen-UX (Spaltenpresets, gespeicherte Ansichten, Mehrfachauswahl auf der Dateien-Seite — aktuell ist die Vergleichsmatrix nur über eine bestehende exakte Gruppe oder ein Namens-Kandidatenpaar erreichbar, kein freies Mehrfach-Select beliebiger Dateien), HTML/JSON-Export-Erweiterung um Qualitätskriterien.
- Phase C (Jellyfin/Provider-IDs) und Phase D (perzeptuelle Fingerprints) bleiben eigene, spätere Phasen — entsprechend in der UI als "noch nicht verfügbar (Phase C)" gekennzeichnet statt stillschweigend wegzulassen.

**Testnachweise:**
- `pytest -q` → **95 passed, 4 skipped** (vorher 79; 16 neue Tests: 12 für `quality_rules.py` — darunter explizit "Standardprofil erzeugt nie vorteil/nachteil", "Bitrate bei unterschiedlichem Codec nicht vergleichbar", "fehlender Wert ist nicht_vergleichbar, nie ein Nachteil", "Laufzeit bleibt informativ auch in gewertetem Profil", "unüblicher Codec wird nie als Nachteil gewertet" —, 5 neue API-Tests für `/comparisons` inkl. `quality_profile`-Validierung, `/comparisons/quality-profiles`-Liste und eines Tests, der mit echten `Media`-Zeilen unterschiedlicher Auflösung tatsächlich `vorteil`/`nachteil` über die reale HTTP-API nachweist).
- `ruff check app tests` → "All checks passed!".
- `npx tsc --noEmit` + `npm run build` → 0 Fehler.
- **Manueller Browser-E2E-Durchlauf** (dritter lokaler Scratch-Server, frischer Frontend-Build): zwei echte, mit Pillow erzeugte JPEGs unterschiedlicher Auflösung (1920×1080/640×360) gescannt (0 Fehler, echte Pillow-Extraktion) — da die App eine Vergleichsmatrix aktuell nur über eine bestehende Treffergruppe öffnet (freies Mehrfach-Select ist Slice-4-Scope), wurde zusätzlich eine bytegleiche Kopie angelegt, um über die entstehende exakte-Duplikat-Gruppe die Matrix zu öffnen: alle sechs Sektionen rendern korrekt (Identität mit "noch nicht verfügbar (Phase C)"-Hinweisen, Speicher, Technische Eigenschaften mit korrektem "nicht zutreffend" für video-spezifische Felder bei Bildern, Metadatenquellen zeigt "Pillow (Bild)", Evidenz zeigt Kategorie-Badge "Exaktes Duplikat" + Einzelbelege + "Zuletzt bewertet", Bewertung zeigt Qualitätsbewertung mit Zusammenfassungszeile); Profilwechsel auf "Maximale technische Ausstattung" per Dropdown ausgelöst, neu berechnet, zeigt korrekt "(gleich)" für die (hier identischen) Dateien, keine Konsolenfehler; "Nur Unterschiede" blendet identische Zeilen aus, lässt Kategorie/Einzelbelege/Konflikte/Qualitätsbewertung aber weiterhin sichtbar. Die eigentliche vorteil/nachteil-Differenzierung bei unterschiedlichen Dateien ist damit visuell nur mit identischen Testdateien bestätigt (reines Rendering, keine Verzerrung durch Testdaten) — die Korrektheit der Verdikt-Berechnung selbst bei echten Unterschieden ist bereits über die reale HTTP-API bewiesen (`test_comparisons_with_quality_profile_shows_resolution_advantage`), nicht nur in Unit-Tests.
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung) — Slice 3 fügt keine neue Systemabhängigkeit hinzu (reine Python-/TypeScript-Logik auf vorhandenen Daten), daher minimales Risiko.

### Entwicklungsprotokoll
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase B, Slice 3: Qualitätsregeln/Behaltensprofile (5 Profile, transparente Einzelverdikte statt Rangfolge) + Vergleichsmatrix auf 6 Sektionen (docs/08) erweitert | pytest 95/4 skipped, ruff clean, tsc+build clean, Browser-E2E mit zwei echten Pillow-JPEGs (alle Sektionen korrekt gerendert, Profilwechsel fehlerfrei, "Nur Unterschiede" korrekt) | Docker-Build ungetestet (minimales Risiko); freies Dateien-Mehrfach-Select fehlt noch (Slice 4); Slice 4 (volle Tabellen-UX, Export-Erweiterung) |
| 28.12.2026 | Release-Härtung für öffentliche Nutzung: echte LAN-IP aus `examples/config.example.yml` entfernt (Platzhalter eingesetzt); Unraid-Vorlage um `<Icon>` ergänzt (bisher fehlte es ganz, daher "?"-Icon im Docker-Tab) | XML wohlgeformt geprüft (minidom), Icon als 256×256-PNG verifiziert (Pillow); Repo-weite Grep-Prüfung auf IPs/Pfade/Keys/Tokens — keine weiteren Funde | GHCR-Update-Erkennung bei Unraid ist host-seitig (manuelles "Check for Updates" nötig), keine Codeänderung möglich |
| 28.12.2026 | Erste echte App-Version (SemVer, `backend/app/version.py`, aktuell v1.3.0), über `GET /api/v1/health` ausgeliefert und im neuen App-Footer angezeigt (© 2026 mrder, MIT-Lizenz, GitHub-Link — bewusst keine Kontakt-E-Mail); `LICENSE` (MIT) ergänzt, `package.json`/`pyproject.toml` auf v1.3.0 synchronisiert; `unraid-templates/README.md` korrigiert (Unraid hat „Template Repositories" seit 6.10 entfernt — Doku beschrieb das fälschlich noch als Weg B) und um Anleitung „Vorlagen-Update für bereits laufenden Container" ergänzt (Fix: lokale Template-Datei per `curl` erneut überschreiben, dann Container bearbeiten statt neu anlegen) | pytest 96/4 skipped (neuer Health-Test), ruff clean, tsc+build clean, Browser-E2E: Footer zeigt korrekt "v1.3.0 · Build 12.26", keine Konsolenfehler | Offizielle CA-Listung bewusst zurückgestellt (Nutzerentscheidung: erst eigenes Vorgehen etablieren, später ggf. einreichen) |
| 28.12.2026 | Root-Überschneidungsproblem auf echtem Server behoben: (1) `DELETE /api/v1/roots/{id}` neu (Admin-only, löscht nur den App-eigenen Index — Files/Media/Treffer/Reviews dieser Root per bereits vorhandener FK-Kaskade —, keine Host-Datei betroffen) + Button "Entfernen" in der Scan-Wurzeln-Tabelle mit Bestätigungsdialog, damit eine falsch angelegte Root (z. B. Container-Pfad versehentlich auf den gesamten `/scan` statt einen Unterordner) nicht mehr dauerhaft neue, korrekt abgegrenzte Roots blockiert; (2) `_check_overlap` von manuellem String-Präfixvergleich (`rstrip("/")`, setzte Linux-Trenner voraus) auf `pathlib.Path.is_relative_to()` umgestellt — betriebssystemunabhängig korrekt und ohne die Falle, dass "/scan/wurzel1" fälschlich als Präfix von "/scan/wurzel10" durchgehen könnte; bewusst **kein** Editieren des `container_path` einer bestehenden, bereits befüllten Root zugelassen (semantisch unsauber, da `relative_path` der Dateien dann falsch würde) — nur Löschen + Neuanlegen | pytest 100/4 skipped (4 neue Root-Tests: Überschneidung blockiert trotz deaktivierter Root, Löschen gibt den Pfad wieder frei, Löschen nur für Admin, 404 bei unbekannter Root), ruff clean, tsc+build clean, Browser-Probe auf viertem Scratch-Server (Überschneidungsfehler korrekt sichtbar, "Entfernen"-Button vorhanden — der native `confirm()`-Dialog selbst lässt sich vom Browser-Pane-Tool nicht automatisiert bestätigen, daher Klickpfad nur bis zum Dialog geprüft, der DELETE-Aufruf selbst ist per pytest über die echte HTTP-API nachgewiesen) | — |
| 28.12.2026 | Namensähnlichkeit (Slice 2, bereits vorhanden) als eigene, sichtbare %-Spalte: Missverständnis des Nutzers aufgeklärt ("wir suchen nach wie vor nur exakte") — der Fuzzy-Namensabgleich lief schon automatisch mit (Teil des Profils "Exakte Duplikate"), der Score steckte nur unsichtbar im evidence-JSON. Neue, denormalisierte Spalte `matches.name_score` (Migration `ff3cd3e6eb96`, mit Backfill bestehender `name_fuzzy`-Zeilen aus evidence_json — betrifft auch die Produktiv-DB beim nächsten Container-Neustart, da `alembic upgrade head` dort automatisch läuft); `GET /matches` jetzt mit `sort=name_score` sortierbar. Frontend: eigene "Namensähnlichkeit"-Spalte ("NN %") in der Kandidaten-Tabelle plus Sortierungs-Dropdown; Hinweistext klargestellt (Prozentwert sichtbar, aber weiterhin nur ein Hinweis unter mehreren, nie automatische Gruppierung/Beweis — AGENTS.md "Ähnliche Namen niemals als Beweis deklarieren" bleibt in Kraft, hier nur Sichtbarkeit/Sortierung verbessert, keine neue Automatik) | pytest 100/4 skipped (Test erweitert: Spalte = evidence-Wert, Sortierung liefert richtige Reihenfolge), ruff clean, tsc+build clean; Migration isoliert gegen eine Kopie der Produktions-Schemaform geprobt (upgrade mit Backfill `name_score=87` aus vorbefülltem evidence_json, danach downgrade) — beides fehlerfrei; Browser-E2E auf fünftem Scratch-Server mit zwei echten, ähnlich benannten Video-Dateien: Spalte zeigt korrekt "100 %", Sortierung auf "Namensähnlichkeit" funktioniert ohne Konsolenfehler | — |

## Systematischer Abgleich gegen AGENTS.md/docs (28.12.2026, auf expliziten Nutzerwunsch)

Nutzer bat um eine Prüfung, ob alle in den Projektdateien (AGENTS.md, docs/01–08, README, PROJEKTSTATUS) vorgesehenen Funktionen auch wirklich vorhanden sind. Ein eigener Prüfdurchlauf (AGENTS.md §2 Zeile für Zeile gegen den Code, dazu docs/01–08 gegen Routen/Scanner/UI) ergab: alle unverhandelbaren Sicherheitsregeln sind korrekt umgesetzt bis auf eine, die nur host-seitig (Mount-Konfiguration auf dem Unraid-Server selbst) erzwingbar ist, nicht durch die App. Darüber hinaus 7 echte Lücken gegenüber der Spezifikation gefunden (keine davon ein Sicherheitsproblem). Nutzerentscheidung: **"Alle 4 wichtigen Punkte"** umsetzen (die als korrektheits-/vertrauensrelevant eingestuften), die übrigen 3 (eigene "Berichte"-Seite, Export auch für Namens-Kandidaten, Pro-Job-Filter) bleiben als Slice-4-Scope offen.

**Umgesetzt:**
1. **`stale`-Markierung für Namens-Kandidaten repariert** — die Spalte existierte bereits und wurde angezeigt, aber nirgends im Code jemals auf `True` gesetzt: ein Namens-Kandidatenpaar blieb für immer auf dem Stand seiner Ersterkennung stehen, selbst wenn sich Titel/Jahr/Dauer einer beteiligten Datei später änderten (z. B. durch eine künftige Titelparser-Version). Neu: `_match_names` (`app/scanner.py`) führt vor der Kandidatensuche jetzt einen Refresh-Durchlauf über bestehende `name_fuzzy`-Treffer durch, erkennt Eingabeänderungen über einen neuen Fingerabdruck (`matches.name_match_fingerprint`, Migration `80c4b2cfed8d`) und unterscheidet: noch nicht von Hand geprüft → still neu bewerten (gleiche Zeile, neue Werte); bereits geprüft (`Review.status != "open"`) → **nicht** stillschweigend überschreiben, sondern als `stale=True` kennzeichnen, damit die Änderung auffällt, ohne die menschliche Entscheidung zu verlieren (AGENTS.md: "Ähnliche Namen niemals als Beweis deklarieren", keine stille Automatik). Nicht mehr qualifizierende/inaktive Dateien ebenso `stale=True` statt gelöscht.
2. **Hardlinks beim hypothetischen Sparpotenzial korrekt ausgeklammert** (docs/02 §5: "Hardlink mit verbleibendem Link spart keine zusätzlichen Datenblöcke") — `POST /comparisons` summierte bisher naiv die Größe aller nicht behaltenen Dateien, auch wenn eine davon per Hardlink mit einer behaltenen Datei denselben Inode teilte (Löschen würde dann nichts freigeben) oder mehrere verworfene Dateien sich denselben Inode teilten (Löschen gibt den Speicherplatz nur einmal frei). Fix in `app/routers/comparisons.py`: verworfene Dateien, deren `(dev, inode)` mit einer behaltenen Datei übereinstimmt, zählen nicht; unter den übrigen verworfenen Dateien wird jeder `(dev, inode)`-Wert nur einmal gezählt.
3. **Schnelles "Nur Namen"-Scanprofil ohne Vollhash** — bisher lief der Namensabgleich ausschließlich als letzte Stufe *innerhalb* von "Exakte Duplikate", also immer erst nach vollständigem Hashing aller Dateien (widerspricht der HDD-schonenden Philosophie aus docs/03 für eine reine Namens-Voranalyse). Neues Profil `name_only` (`JobCreateRequest.profile`, `app/scanner.py`): führt `_extract_metadata` (ffprobe/Pillow lesen nur Datei-Header, kein Komplettdurchlauf) und `_match_names` aus, **ohne** die teuren Hash-Stufen. Frontend (`ScansPage.tsx`): neue Dropdown-Option mit erklärendem Hinweistext, dass dabei keine exakten Byte-Duplikate gefunden werden.
4. **Fuzzy-Schwellenwerte als Admin-Einstellung im UI** — `name_candidate_min_score`/`name_strong_min_score`/`name_match_top_k`/`name_match_max_pairs` waren bisher nur über die Config-Datei/Umgebungsvariablen änderbar, nicht über die App selbst. Erweiterung des bestehenden `Setting`-Key-Value-Stores (`app/routers/settings.py`): neue, bereichsgeprüfte Ganzzahl-Einstellungen (0–100 bzw. 1–50 bzw. 100–200000), Quervalidierung `name_strong_min_score >= name_candidate_min_score`, nur Admin darf ändern. `_match_names` liest die DB-Einstellung jetzt vorrangig vor dem Config-Datei-Default (`_effective_name_thresholds`) — wirkt erst auf den **nächsten** Scan, bestehende Treffer werden nicht rückwirkend neu bewertet (bewusste Entscheidung: eine Schwellenänderung ist eine Richtlinienänderung, kein "Daten haben sich geändert"-Ereignis wie bei Punkt 1). Neue Sektion "Namensabgleich — Schwellenwerte" auf der Einstellungsseite.

**Testnachweise:**
- `pytest -q` → **110 passed, 4 skipped** (vorher 100; 10 neue Tests: 1 Scanner-Integrationstest für die Stale-Refresh-Logik inkl. Review-Pfad, 1 API-Test für hardlink-bewusstes Sparpotenzial — Hardlink-Beziehung direkt über `dev`/`inode` in der DB simuliert statt über echtes `os.link()`, da manche Windows-Dateisysteme Inode-Werte außerhalb des SQLite-darstellbaren Bereichs liefern und der Test sonst auf dieser Entwicklungsumgebung übersprungen würde, obwohl die geprüfte Rechenlogik plattformunabhängig ist —, 1 Scanner-Test für das neue `name_only`-Profil, 7 neue Settings-Tests (Defaults, Persistenz, Bereichsprüfung, Admin-only, Quervalidierung, echte Wirkung auf `_effective_name_thresholds`)).
- `ruff check app tests` → "All checks passed!".
- `npx tsc --noEmit` + `npm run build` → 0 Fehler.
- Migration `80c4b2cfed8d` isoliert geprüft: `alembic upgrade head` → `downgrade -1` → erneut `upgrade head`, alle drei fehlerfrei.
- **Manueller Browser-E2E-Durchlauf** (sechster lokaler Scratch-Server, `MDI_ALLOW_UNVERIFIED_RO=1`): Einstellungsseite zeigt neue Sektion mit den Config-Defaults (70/90/5/20000), Wert auf 60 geändert → "Gespeichert." → nach vollständigem Neuladen weiterhin 60 (DB-Persistenz bestätigt). Scans-Seite: Profil-Dropdown zeigt "Nur Namen" mit Hinweistext, Scan mit zwei ähnlich benannten Fake-Videodateien gestartet → Job "Mit Fehlern" (erwartete ffprobe-Fehler auf Nicht-Videocontainern, wie bereits aus Slice 1/2 bekannt) → Treffer-Seite zeigt korrekt **keine** exakte Duplikatgruppe (kein Hashing gelaufen) aber das Namens-Kandidatenpaar mit "Starker Namenshinweis"/100 % — bestätigt, dass die Namenserkennung ohne Hashing funktioniert.
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung) — diese Änderungen fügen keine neue Systemabhängigkeit hinzu, daher minimales Risiko.

**Ausdrücklich noch nicht umgesetzt (bewusst zurückgestellt, kein Sicherheitsproblem):**
- Eigene "Berichte"-Seite (docs/05 erwähnt sie in der Navigation) — aktuell nur CSV-Export auf der Treffer-Seite.
- Export (CSV) nur für exakte Duplikatgruppen, nicht für Namens-Kandidatenpaare.
- Keine Pro-Job-Filter (Medientypen, Dateiendungen, Mindestgröße) wie in docs/04 beispielhaft gezeigt — Filterung aktuell nur nachträglich auf der Dateien-/Treffer-Seite.

### Entwicklungsprotokoll (Fortsetzung)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Systematischer AGENTS.md/docs-Abgleich (Fork-Agent-Audit) + 4 der 7 gefundenen Lücken behoben: stale-Markierung für Namens-Kandidaten (Migration `80c4b2cfed8d`), Hardlinks im hypothetischen Sparpotenzial korrekt ausgeklammert, neues Scanprofil `name_only` ohne Vollhash, Fuzzy-Schwellenwerte als Admin-Einstellung im UI | pytest 110/4 skipped, ruff clean, tsc+build clean, Migration up/down/up geprüft, Browser-E2E auf sechstem Scratch-Server (Einstellung persistent, `name_only`-Scan findet Namens-Kandidat ohne Hashing) | Berichte-Seite, Export für Namens-Kandidaten, Pro-Job-Filter (Slice 4); Docker-Build ungetestet (minimales Risiko) |

## Slice 4: die verbliebenen 3 Lücken geschlossen (28.12.2026, auf ausdrücklichen Nutzerwunsch "mache die Lücken fertig")

Die drei beim letzten Abgleich bewusst zurückgestellten Punkte sind jetzt ebenfalls umgesetzt:

1. **Pro-Job-Filter** (docs/04-Beispiel: `media_types`, `extensions`, `min_size_bytes`, `name_threshold`, `candidate_limit_per_file`) — `JobCreateRequest` um die fünf optionalen Felder erweitert, serverseitig validiert (Enum/Bereich, Dedupe, Endungs-Normalisierung), als JSON in das bereits vorhandene, bisher ungenutzte `Job.options_json` geschrieben und über `JobOut.filters` zurückgegeben. **Bewusste Entwurfsentscheidung:** Diese Filter schränken nur ein, was *dieser* Job neu inventarisiert bzw. bewertet (`JobFilters`/`_load_job_filters` in `app/scanner.py`) — bereits indexierte Dateien aus früheren, ungefilterten Scans bleiben unabhängig davon Teil des Gesamtindex für Hashing/Namensabgleich. Eine durch den Filter übersprungene Datei wird in `_discover_root` weiterhin als "gesehen" vermerkt, bevor der Filter geprüft wird — sie darf dadurch nie fälschlich als "missing" markiert werden (AGENTS.md: "niemals Dateien als verschwunden markieren"). `name_threshold`/`candidate_limit_per_file` überschreiben für diesen Job die sonst admin-/config-weiten Schwellen aus Punkt 4 des letzten Abgleichs. Frontend (`ScansPage.tsx`): aufklappbarer Abschnitt "Erweiterte Filter (optional, nur für diesen Scan)" mit Medienart-Checkboxen, Endungs-/Mindestgrößen-/Schwellenwert-Feldern; aktive Filter eines Jobs werden im aufklappbaren Jobverlauf-Detail angezeigt.
2. **Export (CSV) für Namens-Kandidatenpaare** — bisher exportierte `GET /exports/matches` ausschließlich exakte Duplikatgruppen. Neuer Query-Parameter `method=name_fuzzy` schaltet auf eine eigene, paarbasierte Zeilenform um (bewusst keine Gruppenzeilen, da Namens-Kandidaten nie transitiv gruppiert werden, docs/02 §3): Kategorie, Namensähnlichkeit, Review-Status, `stale`, beide Dateipfade samt Root, zusammengefasste Evidenz/Konflikte. Bisheriges Exportverhalten ohne `method`-Parameter unverändert (Rückwärtskompatibilität geprüft). Formel-Injection-Schutz (`_csv_safe`) wiederverwendet. Frontend: eigener "CSV-Export (gefiltert)"-Link direkt in der Namens-Kandidaten-Karte der Treffer-Seite, zusätzlich auf der neuen Berichte-Seite.
3. **Eigene "Berichte"-Seite** (docs/05 nannte sie bereits in der Navigation, existierte aber nicht) — neue Route `/berichte` (`ReportsPage.tsx`, neuer Navigationspunkt zwischen Treffer und Einstellungen): Abschnitt "Letzte Scans" (letzte 10 Jobs, Status, Analyse-Abschlussstatus, Zähler, aktive Filter, bei Fehlern aufklappbare Fehlerliste), Abschnitt "Zuletzt geänderte Treffer" (neueste `MatchRecord`-Bewertungen beider Methoden nach `evaluated_at`, inkl. `stale`-Hinweis), Abschnitt "Exporte" mit beiden CSV-Export-Links samt Hinweis auf Filterumfang/fehlende sensible Werte. Bewusst auf bestehende Endpunkte (`GET /jobs`, `GET /jobs/{id}/errors`, `GET /matches`, `GET /exports/matches`) aufgebaut, kein neuer Backend-Endpunkt nötig.

**Testnachweise:**
- `pytest -q` → **116 passed, 4 skipped** (110 vorher; 6 neue Tests: 2 Scanner-Integrationstests für Pro-Job-Filter — Filter schränkt Neuindizierung ein ohne vorhandene Dateien zu verlieren, keine fälschliche "missing"-Markierung —, 1 Scanner-Test für `name_threshold`-Override mit real über `app.name_matcher.evaluate_pair` verifiziertem Score, 2 API-Tests über die echte HTTP-Route — Filter wirkt End-to-End, ungültiger `media_types`-Wert ergibt 422 —, 1 API-Test für den neuen `method=name_fuzzy`-Export).
- `ruff check app tests` → "All checks passed!".
- `npx tsc --noEmit` + `npm run build` → 0 Fehler.
- **Manueller Browser-E2E-Durchlauf** (siebter lokaler Scratch-Server, `MDI_ALLOW_UNVERIFIED_RO=1`, Backend auf :8080 + eigener Vite-Dev-Server auf :5180): Scan mit Filter `media_types=video` über die echte UI gestartet → Job "Abgeschlossen", im aufklappbaren Jobverlauf korrekt "Filter: media_types=video · min_size_bytes=0" und nur die Video-Dateien entdeckt (Bilddatei ausgeschlossen, aber nicht als Fehler/missing gemeldet); Berichte-Seite zeigt beide zuvor gelaufenen Jobs mit korrekten Fehlerzahlen (Fehlerliste bei Klick aufklappbar, zeigt erwartete "ffprobe nicht installiert" auf Fake-Mediendateien), das Namens-Kandidatenpaar unter "Zuletzt geänderte Treffer", beide Export-Links vorhanden; beide CSV-Exporte zusätzlich per `curl` gegen den echten Server verifiziert (Namens-Export enthält Kategorie/Score/Pfade/Evidenz, bisheriger Export ohne `method`-Parameter unverändert).
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung) — diese Änderungen fügen keine neue Systemabhängigkeit hinzu, daher minimales Risiko.

**Damit sind alle 7 beim letzten Abgleich gefundenen Lücken geschlossen.** Phase B gilt nun als vollständig gegenüber den geprüften Projektdateien.

**Beiläufig entdeckt, bewusst nicht repariert (kein Sicherheitsproblem, aber ein Widerspruch zur Spezifikation — AGENTS.md: "bei Widerspruch das Problem offen benennen"):** `Root.exclude_globs_json` wird gespeichert und über die API ausgegeben, aber **nirgends tatsächlich angewendet** — `_discover_root`/`safe_walk` lesen den Wert nie. Konfigurierte Ausschluss-Globs für eine Root sind aktuell toter Code ohne Wirkung. War nicht Teil der 7 gewählten Punkte und wurde daher nicht korrigiert; sollte vor einem Release nachgeholt werden.

### Entwicklungsprotokoll (Fortsetzung 2)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Slice 4: letzte 3 der 7 Audit-Lücken geschlossen — Pro-Job-Filter (Medienart/Endung/Mindestgröße/Namensschwelle/Kandidatenlimit, wirkt nur auf Neuinventarisierung dieses Jobs), CSV-Export für Namens-Kandidatenpaare (`method=name_fuzzy`), eigene Berichte-Seite (letzte Scans, Fehler, Trefferänderungen, Exporte) | pytest 116/4 skipped, ruff clean, tsc+build clean, Browser-E2E auf siebtem Scratch-Server (Filter wirkt End-to-End über die UI, Berichte-Seite zeigt echte Daten, beide Exporte per curl verifiziert) | Docker-Build ungetestet (minimales Risiko); `exclude_globs` bisher wirkungslos (beiläufig entdeckt, nicht Teil dieses Auftrags); Produktivserver hat das zuvor gebaute Image noch nicht gezogen |

## Root-Löschen blieb bei großer Bibliothek hängen (28.12.2026, Fehlerbericht vom echten Server)

Nutzer meldete auf dem echten Server: eine fälschlich auf `/scan` (statt einen Unterordner) zeigende Root namens "Media" ließ sich nicht entfernen ("Root konnte nicht entfernt werden", nach langem Warten) — und blockierte dadurch weiterhin jede neue, korrekt abgegrenzte Root über die Überschneidungsprüfung (bereits bekanntes, älteres Verhalten, kein neuer Fehler: die Überschneidungsmeldung ist *Folge* der feststeckenden Root, keine eigene Ursache).

**Ursache gefunden:** `matches.right_file_id` und `group_members.file_id` hatten keinen eigenen Index — beide stecken nur als *zweite* Spalte in einem Unique-Index (`left_file_id, right_file_id, …` bzw. `group_id, file_id`), für ein Lookup nach dieser Spalte allein also nicht nutzbar. `DELETE /api/v1/roots/{id}` löscht die Root per `db.delete(root)` + `db.commit()` und verlässt sich vollständig auf SQLites `ON DELETE CASCADE` (so vorgesehen, siehe Code-Kommentar im Router). Für jede einzelne kaskadierend gelöschte Datei musste SQLite ohne diese Indizes einen **vollen Tabellenscan** über `matches` (um Treffer zu finden, in denen die Datei die rechte Seite ist) bzw. `group_members` ausführen — bei einer Bibliothek mit zehntausenden Dateien und entsprechend vielen Treffern/Gruppenmitgliedern (siehe reale Zahlen in `project_local_features`-Notizen: >120.000 entdeckte Dateien) praktisch nie fertig werdend. Per `EXPLAIN QUERY PLAN` bestätigt: vorher `SCAN matches`/`SCAN group_members`, nach dem Fix `SEARCH … USING INDEX ix_matches_right_file_id`/`ix_group_members_file_id`.

**Fix:** zwei neue Indizes (`app/models.py`, Migration `e091a69b5777`): `ix_matches_right_file_id` auf `matches.right_file_id`, `ix_group_members_file_id` auf `group_members.file_id`. Keine Verhaltensänderung, reine Performance-/Korrektheitskorrektur — läuft beim nächsten Containerstart automatisch mit (`alembic upgrade head` im Entrypoint).

**Testnachweise:**
- Migration isoliert geprüft: `upgrade head` → `downgrade -1` → erneut `upgrade head`, alle drei fehlerfrei.
- `EXPLAIN QUERY PLAN` vorher/nachher direkt gegenübergestellt (siehe oben) — als eigener automatisierter Test (`test_cascade_delete_lookups_use_an_index_not_a_full_table_scan`) hinterlegt, damit ein künftiges Entfernen dieser Indizes sofort aufgefallen würde, auch ohne Daten in Produktionsgröße.
- Neuer funktionaler Test über die echte API (`test_delete_root_cascades_cleanly_when_file_is_right_side_of_match`): Root mit einer Datei, die bewusst die *rechte* Seite eines Treffers und Mitglied einer Gruppe ist (genau der vorher ungeprüfte Pfad) — Löschen über `DELETE /api/v1/roots/{id}` erfolgreich, Datei/Treffer/Gruppenmitgliedschaft vollständig weg, eine zweite, unbeteiligte Root samt ihrer Datei bleibt unberührt.
- `pytest -q` → **118 passed, 4 skipped** (116 vorher; 2 neue Tests), `ruff check app tests` → "All checks passed!". Kein Frontend-Code geändert, daher kein erneuter `tsc`/Build nötig.
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung) — reine Indexänderung, minimales Risiko.

**Für den Nutzer auf dem echten Server:** Nach dem Container-Update (neues Image ziehen, siehe Abschnitt oben) sollte das Entfernen der fehlkonfigurierten "Media"-Root jetzt schnell durchlaufen; danach ist der Pfad für "Wurzel 2"/"Wurzel 3" wieder frei, ohne dass an der Überschneidungsprüfung selbst etwas geändert werden musste.

### Entwicklungsprotokoll (Fortsetzung 3)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Fehlende Indizes auf `matches.right_file_id`/`group_members.file_id` ergänzt (Migration `e091a69b5777`) — behebt praktisch unendlich langsames Löschen einer Root mit vielen Dateien (voller Tabellenscan statt Indexsuche bei der Kaskade), live auf dem echten Server als "Root konnte nicht entfernt werden" aufgetreten | pytest 118/4 skipped (2 neue Tests: Query-Plan-Regressionstest, funktionaler Kaskaden-Test über echte API), ruff clean, Migration up/down/up geprüft, `EXPLAIN QUERY PLAN` vorher (SCAN) / nachher (SEARCH USING INDEX) gegenübergestellt | Docker-Build ungetestet (minimales Risiko); Nutzer muss nach Image-Update die "Media"-Root erneut zu löschen versuchen |

Bei jeder Phase aktualisieren: konkrete Dateien, Entscheidungen, Testkommandos und Ergebnisse, bekannte Fehler, nächste Schritte.

## Schutzregel gegen Root = Scan-Basisordner + Verzeichnis-Browser (28.12.2026, auf expliziten Nutzerwunsch "Beides")

Direkter Folgeauftrag zum obigen Fehlerbericht: der Nutzer fragte, ob das Tool einen echten Verzeichnis-Explorer bekommen sollte, damit so eine Fehlkonfiguration (Root "Media" zeigte auf den gesamten Scan-Basisordner `/scan` statt auf einen Unterordner) erst gar nicht mehr passieren kann. Vorschlag war eine Schutzregel **und** ein Durchklick-Browser — Nutzer bestätigte "Beides".

**1. Schutzregel (`app/routers/roots.py`, `create_root`):** Eine neue Root wird abgelehnt (HTTP 400), wenn ihr aufgelöster Pfad exakt dem Scan-Basisordner (`MDI_SCAN_BASE`) entspricht — nie einem seiner Unterordner. Jede Freigabe hängt laut Docker-Vorlage ohnehin unter einem eigenen Unterordner (`/scan/wurzel1`, …), eine Root auf dem gesamten Basisordner ist also so gut wie nie beabsichtigt und war genau die Ursache des Fehlerberichts oben. Die Prüfung sitzt direkt nach der harten Sicherheitsauflösung (`resolve_root_path`), vor der weicheren RO-/Überschneidungsprüfung.

**2. Verzeichnis-Browser (neuer Endpunkt `GET /api/v1/roots/browse`):** Admin-only, rein lesend, nutzt dieselbe geprüfte Pfad-Sandbox wie der bereits bestehende (aber vom Frontend nie genutzte) root-interne Browser `/{root_id}/directories` — hier generalisiert auf `scan_base` selbst, auch bevor irgendeine Root existiert. Pro Unterordner wird zusätzlich angezeigt, ob er bereits als Root konfiguriert ist (mit Label), damit keine doppelte/überlappende Root mehr versehentlich entsteht. Frontend (`ScansPage.tsx`): neuer "Durchsuchen…"-Button neben dem Container-Pfad-Feld öffnet einen Durchklick-Browser (`DirectoryBrowser`-Komponente) — Ordner anklicken zum Hineinnavigieren, "Eine Ebene hoch", "Diesen Ordner auswählen" (deaktiviert für den Basisordner selbst und für bereits konfigurierte Roots, mit erklärendem Tooltip); Auswahl füllt Container-Pfad und (falls leer) die Bezeichnung automatisch.

**Bestehende Tests angepasst:** 3 Tests legten als Testvorbereitung bisher selbst eine Root auf `scan_base` an (jetzt durch die Schutzregel blockiert) — zwei davon testen tatsächlich das Überschneidungs-/Lösch-Szenario und wurden auf einen echten Unterordner als "Media"-Root umgestellt bzw. (für den Lösch-Test, der ja genau den "Altlast aus der Zeit vor der Schutzregel"-Fall abbilden muss) auf direktes DB-Insert umgestellt; der dritte (reine Admin-Rechteprüfung beim Löschen) nutzt jetzt einfach eine normale Unterordner-Root.

**Testnachweise:**
- Neuer Test `test_create_root_rejects_scan_base_itself`: Anlegen auf `scan_base` selbst → 400 mit "Scan-Basisordner" in der Fehlermeldung, keine Root angelegt.
- Neue Tests `test_browse_scan_base_descends_and_flags_configured_roots`, `test_browse_scan_base_rejects_traversal`, `test_viewer_cannot_browse_scan_base`: Navigation in Unterordner, korrekte `already_root`-Markierung nach dem Anlegen einer Root, Pfadausbruch (`../etc`) → 400, Viewer-Rolle → 403.
- `pytest tests/test_api_roots_jobs.py -q` → 19 passed; volle Suite `pytest -q` → **119 passed, 4 skipped**; `ruff check app tests` → "All checks passed!".
- Frontend: `npx tsc --noEmit` und `npm run build` fehlerfrei.
- **Manueller Browser-E2E, exakt der gemeldete Live-Fall nachgestellt:** Scratch-Server mit Verzeichnisstruktur `scan/wurzel1/{Filme,Serien}` + `scan/wurzel2`, eine Legacy-Root "Media" direkt per DB-Insert auf `scan_base` simuliert (genau wie beim Nutzer, von vor der Schutzregel). Ergebnis: (a) neue Root auf `scan_base` über die API → 400 wie erwartet; (b) Browser-Button zeigt am Basisordner "bereits Root 'Media'" und "Diesen Ordner auswählen" korrekt deaktiviert (per DOM-Property geprüft, nicht nur optisch); (c) Hineinklicken in `wurzel1` → Browser zeigt `Filme`/`Serien`, Auswahl von `wurzel1` übernimmt Pfad+Bezeichnung korrekt ins Formular; (d) Löschen der Legacy-"Media"-Root per API: **204 in 0,097 Sekunden** (vorher: hing praktisch endlos) — der eigentliche Produktionsfehler ist damit auch im realistischen End-to-End-Szenario (nicht nur im Unit-Test) bestätigt behoben; (e) danach erfolgreiches Anlegen von "wurzel1" über "Aktivieren", "wurzel2" weiterhin frei und unbeeinträchtigt.
- Docker-Build **ungetestet** (keine Docker-CLI in dieser Umgebung).

**Noch nicht Teil dieser Änderung:** Umbenennen/Verschieben einer bestehenden Root per Browser (weiterhin nur Löschen+Neuanlegen, wie bereits dokumentiert); Mehrfachauswahl mehrerer Unterordner in einem Durchgang; Anzeige von Dateien (nur Verzeichnisse) im Browser.

### Entwicklungsprotokoll (Fortsetzung 4)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Schutzregel: Root darf nie exakt der Scan-Basisordner selbst sein (`create_root`); neuer Verzeichnis-Browser-Endpunkt `GET /roots/browse` + Frontend-Durchklick-Browser in `ScansPage.tsx`, auf Nutzerwunsch "Beides" (Schutzregel + Explorer) | pytest 119/4 skipped (4 neue Tests + 2 bestehende umgestellt), ruff clean, tsc+Build grün, kompletter Browser-E2E-Nachlauf des genauen Live-Fehlerfalls (Legacy-Root auf scan_base per DB simuliert, Löschen jetzt 204 in 0,1s statt endlosem Hängen) | Docker-Build ungetestet; Root-Umbenennen/-Verschieben per Browser weiterhin nicht möglich (nur Löschen+Neuanlegen) |

## Container-Update überschrieb "Scan-Wurzel 1" mit dem Platzhalter (28.12.2026, Fehlerbericht vom echten Server)

Nutzer meldete nach dem Container-Update (neues Image gezogen, "Media"-Root gelöscht, zwei Roots "Hauptordner"/"Downloadordner" neu angelegt) einen Scan mit nur 82 statt der erwarteten ~126.600 Dateien. Ursache per Jobverlauf eingegrenzt: "Hauptordner" meldete `entdeckt 0, Vollständigkeit complete` — kein Scan-Fehler, der gemountete Ordner war aus Containersicht tatsächlich leer. Der Nutzer bestätigte: das Feld "Scan-Wurzel 1" im Unraid-Container-Template stand nach dem Update wieder auf dem Platzhalter `/mnt/user/CHANGE_ME`, obwohl er dort zuvor seinen echten Pfad eingetragen hatte.

**Ursache gefunden (im eigenen Repo, nicht bei Unraid):** Unraid gleicht beim Container-Update (Image- *und* Template-Sync über Community Applications) bereits vom Nutzer eingetragene Werte über die Attribute `Name`/`Target` eines `<Config>`-Eintrags ab, nicht über dessen Position im Dokument. Commit `b233d73` (28.12.2026, selbe Session, "Root-Label umbenennbar machen, irreführenden Vorlagen-Beispielpfad entschärfen") hatte das Feld von `Name="Scan-Wurzel 1 (Beispiel: Filme)"`/`Target="/scan/filme"` auf `Name="Scan-Wurzel 1"`/`Target="/scan/wurzel1"` umbenannt — aus gutem Grund (neutraler Name, kein irreführendes Default-Beispiel mehr), aber ohne zu bedenken, dass Unraid dadurch das Feld als "neu" einstuft und den frischen `Default`-Wert einsetzt, sobald der Nutzer das nächste Mal die Vorlage aktualisiert. Der zuvor korrekt eingetragene Host-Pfad ging dabei kommentarlos verloren.

**Fix:** keine Codeänderung nötig (reine Vorlagendatei + Dokumentation) — `Name`/`Target` von "Scan-Wurzel 1" bleiben ab jetzt für immer `"Scan-Wurzel 1"`/`"/scan/wurzel1"`. Regel dauerhaft an zwei Stellen festgehalten, damit sie bei künftigen Vorlagenänderungen nicht wieder übersehen wird: (1) ausführlicher XML-Kommentar direkt über dem ersten `<Config>`-Eintrag in `unraid-templates/media-duplicate-inspector.xml`, (2) neuer Absatz in `docs/03_ARCHITEKTUR_UND_UNRAID.md`. Beschreibungstext, Default-Beispielwert und Reihenfolge der Felder dürfen sich weiterhin ändern — `Name`/`Target` eines einmal veröffentlichten Feldes nie mehr; ein neues Feld bekommt einen neuen, noch nie verwendeten `Name`/`Target`.

**Für den Nutzer:** Dieser eine Datenverlust ist bereits passiert und lässt sich nur durch erneutes Eintragen des echten Pfads beheben (Unraid → Docker → Container bearbeiten → "Scan-Wurzel 1" → richtigen Host-Pfad statt `/mnt/user/CHANGE_ME` eintragen → Container neu starten). Mit der jetzt stabilen `Name`/`Target`-Kennung sollte das bei künftigen reinen Image-Updates nicht mehr passieren.

**Testnachweise:** `xml.dom.minidom`-Parse bestätigt weiterhin wohlgeformtes XML. Keine Unit-Tests nötig (reine Deployment-Vorlage/Doku, kein App-Code betroffen).

### Entwicklungsprotokoll (Fortsetzung 5)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Ursache für "Scan-Wurzel 1 beim Update auf Platzhalter zurückgesetzt" gefunden (Unraid gleicht Config-Felder über Name/Target ab; ein früherer Commit dieser Session hatte Name/Target umbenannt) und mit XML-Kommentar + docs/03-Absatz dauerhaft als "nie wieder ändern"-Regel festgehalten | XML weiterhin wohlgeformt (minidom-Parse); reine Vorlagen-/Doku-Änderung, kein App-Code betroffen | Nutzer muss den echten Pfad einmalig erneut im Unraid-Template eintragen (bereits eingetretener Datenverlust lässt sich nicht automatisch rückgängig machen) |

## Fortschrittsbalken + Restzeit-Schätzung für laufende Scans (28.12.2026, auf Nutzerwunsch)

Nutzer: "wir könnten beim scannen/analysieren ruhig mal einen Fortschrittbalken mit % einbauen... und noch besser wäre eine Zeitangabe wie lange das noch ca. dauert. die Anzahl der Daten haben wir ja beim Erkennen drin, sodass wir das skalieren könnten."

**Umsetzung:** `ProgressState` (`app/scanner.py`) bekommt `stage_total`/`stage_processed`/`stage_started_at`/`stage_detail`, zusätzlich zum bisherigen, über die gesamte Joblaufzeit durchlaufenden `processed`-Zähler. `start_stage(total, detail)` setzt diese pro Verarbeitungsstufe neu:
- **Hash-Stufe** (`_hash_candidates`): zwei Unterstufen mit je eigener, vorab bekannter Gesamtzahl — Teilhash-Kandidaten (eine einzige COUNT-Abfrage über alle größengleichen Dateien statt der Pro-Gruppe-Schleife) und Vollhash-Kandidaten (COUNT über `(size, partial_hash)`-Paare per `tuple_(...).in_(...)`).
- **Metadaten-Stufe** (`_extract_metadata`): Gesamtzahl ist die bereits vorab geladene Kandidatenliste (`len(file_ids)`), keine Zusatzabfrage nötig.
- **discover/match/name_match/report**: bewusst **keine** Gesamtzahl (Dateizahl beim Entdecken erst während des Durchlaufs bekannt; Gruppierung/Namensabgleich laufen aktuell als eine einzelne DB-Transaktion ohne Zwischenstände) — kein erfundener Balken, lieber ehrlich keiner. Vor jedem Stufenwechsel setzt der Dispatcher jetzt `progress.start_stage(None)`, sonst hätte ein Poll genau im Übergangsmoment die Zahlen der *vorherigen* Stufe unter dem neuen Stufennamen gezeigt (im Test gefunden: "Technische Metadaten" zeigte kurz den alten Vollhash-Stand).

**Frontend** (`ScansPage.tsx`): neue Zeile unter jedem laufenden Job — Stufenname (deutsches Label statt Rohwert wie "hash"/"metadata"), Balken (wiederverwendet die bereits vorhandene, bisher ungenutzte `.progress-bar`-CSS-Klasse), %, "X/Y", und ab >3 s Stufenlaufzeit eine Restzeit-Schätzung ("ca. N Min./Std. verbleibend") aus der bisherigen Verarbeitungsrate hochgerechnet. Ohne bekannte Gesamtzahl (discover/match/...) erscheint die Zeile gar nicht — keine Attrappe.

**Testnachweise:**
- Neuer Test `test_progress_reports_stage_total_for_hash_and_metadata_stages`: fängt alle `_save_progress`-Aufrufe ab (Monkeypatch) und prüft die Gesamtzahlen exakt nach: 3 gleich große Dateien (2 inhaltsgleich, 1 abweichend) → Teilhash-Gesamt 3, Vollhash-Gesamt 2 (nur die inhaltsgleichen); 1 Bilddatei → Metadaten-Gesamt 1; `stage_processed` startet bei jeder Stufe bei 0 und übersteigt nie `stage_total`; discover/match/report haben durchgehend `stage_total = None`.
- `pytest -q` → **123 passed, 4 skipped** (1 neuer Test), `ruff check app tests` → "All checks passed!".
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E** mit realistischer Last (3000 synthetische JPEGs, damit die Hash-Stufe tatsächlich mehrere Sekunden läuft, nicht in einem Poll-Zyklus durchrauscht): Balken erscheint mit "Hashing (Duplikat-Erkennung) – Teilhash (Größenkandidaten)", zeigt 2 % → 22 % → 63 % → 71 % über aufeinanderfolgende Polls korrekt steigend, inklusive "< 1 Min. verbleibend"-Restzeitanzeige ab dem zweiten Poll; sauberer Abbruch über "Abbrechen" während der Balken lief.

**Noch nicht Teil dieser Änderung:** kein Fortschrittsbalken für discover/Gruppierung/Namensabgleich (siehe oben, bewusst); kein über alle Stufen hinweg einheitlicher Gesamt-%-Wert für den ganzen Job (jede Stufe hat ihre eigene, unterschiedlich große Kandidatenmenge — ein gemeinsamer Prozentwert wäre irreführend, siehe AGENTS.md "keine Vortäuschung").

### Entwicklungsprotokoll (Fortsetzung 6)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Fortschrittsbalken + Restzeit-Schätzung je Verarbeitungsstufe (hash/metadata) in `ProgressState`/`ScansPage.tsx`; Stufen ohne vorab bekannte Gesamtzahl (discover/match/name_match/report) zeigen bewusst keinen Balken | pytest 123/4 skipped (1 neuer Test, fängt alle Fortschritts-Snapshots ab), ruff clean, tsc+Build grün, Browser-E2E mit 3000 synthetischen Dateien (Balken 2%→71% über mehrere Polls, ETA-Anzeige bestätigt) | Kein Balken für discover/Gruppierung/Namensabgleich (Gesamtzahl dort nicht vorab bekannt bzw. keine Zwischenstände); kein einheitlicher Gesamt-%-Wert über den ganzen Job hinweg |

## Phase D: Perzeptuelle Fingerprints (Bild/Video/Audio) für Ähnlichkeitssuche ohne Namenshinweis (28.12.2026)

Nutzerwunsch: "Phase D musst du definitiv noch rein bringen, denn es geht ja genau darum, dass wir z. B. einen Film in 3 verschiedenen Qualitäten haben und im Kern ggf. nur ähnlich heißen — dann müssten wir das ja auch teilentziffern." Bisher erkannte das Tool nur byteidentische Duplikate (SHA-256) und ähnliche **Dateinamen** (Slice 2) — kein Weg, inhaltlich verwandte Dateien mit komplett unterschiedlichem Namen zu finden (z. B. derselbe Film in anderer Qualität/Encoding).

**Neues, eigenes Scan-Profil `"fingerprint"`** (vierte Option neben `inventory`/`exact`/`name_only`, bewusst separat wegen "hohe Belastung bewusst starten", docs/02 §4): `discover` → `metadata` (liefert die für Video nötige Laufzeit) → `fingerprint` (Extraktion) → `fingerprint_match` (Kandidatensuche + Bewertung) → `report`.

**Neue Tabelle `fingerprints`** (Migration `a3f6c9d1e204`, 1:1 zu `files`, analog `Media`): `phash_hex` (Bild, 64-Bit pHash via `ImageHash`), `frame_hashes_json`/`sampled_frame_count`/`sampled_duration_ms` (Video: N gleichmäßig verteilte, nicht-schwarze Frames per `ffmpeg`, je ein pHash), `chroma_raw_json`/`chroma_duration_s` (Audio: roher Chromaprint-Fingerprint via `fpcalc -raw -json`). `ImageHash==4.3.1` neu in `requirements.txt`; `libchromaprint-tools` (liefert `fpcalc`) neu im Docker-Image neben `ffmpeg`.

**Kandidaten-Indexierung (kein O(n²) über die ganze Bibliothek, AGENTS.md):**
- Bild/Video: 64-Bit-pHash in 4 Bänder à 16 Bit zerlegt (Mehrband-Index, docs/02 §4), ein gemeinsames Band genügt als Kandidat; bei Video Gruppierung auf Videoebene über die Einzel-Frame-Bänder.
- Audio: nach analysierter Länge sortiertes Sliding-Window (±4 s) statt diskreter Buckets — vermeidet Doppelzählung an Bucket-Grenzen.
- Video/Audio erlauben zusätzlich eine kleine Offset-Suche (±2 Frames bzw. ±5 Fingerprint-Werte), um leicht abweichende Startpunkte/Schnittfassungen zu tolerieren (docs/02 §4: "Segment-/Offsetabgleich").
- Je Art ein Mindest-Score (`fingerprint_image_min_score`/`_video_min_score`/`_audio_min_score`, Default 80–85) sowie `top_k`/`max_pairs`-Begrenzung wie beim Namensabgleich — kein Datenmüll für Zufallstreffer, kein unbegrenzter Aufwand.

**Neue `MatchRecord`-Methoden** `image_phash`/`video_phash`/`audio_chromaprint` mit eigenen Kategorien (`*_similar`/`*_similar_strong`, nie "exakt" oder "Duplikat") — jedes Ergebnis ist ein Hinweis mit Score, Sampling-Parametern (abgetastete Frames, analysierte Audiolänge) und ggf. Konflikten (z. B. Audio-Dauerkonflikt trotz ähnlichem Fingerprint), nie ein automatischer Treffer. Bereits von einem Menschen geprüfte Paare werden bei abweichender Neubewertung als `stale` markiert statt überschrieben (gleiches Prinzip wie beim Namensabgleich).

**Frontend:** vierte Profil-Option "Ähnlichkeitssuche (Bild/Video/Audio-Fingerprints) — hohe Last" mit Warnhinweis in `ScansPage.tsx`; neue Stufenlabel "Perzeptuelle Fingerprints"/"Ähnlichkeitsabgleich"; neue Karte "Ähnlichkeitstreffer (Fingerprints)" auf der Treffer-Seite (`MatchesPage.tsx`) mit Auswahl der Art (Bild/Video/Audio), Kategorie-Badge, Belegen (inkl. übereinstimmender Frames/analysierter Audiolänge) und CSV-Export — analog zur bestehenden Namens-Kandidaten-Karte.

**Testnachweise:**
- `backend/tests/test_fingerprint_extractor.py` (8 Tests): echte synthetische Bilder (Pillow/ImageDraw) belegen, dass gleicher Inhalt in anderer Auflösung einen nahezu identischen Hash ergibt, komplett andere Bilder deutlich abweichen; Video/Audio über gemockten `subprocess.run` (gleiches Muster wie bei ffprobe) inkl. fehlender Binärdatei, Timeout, kaputtem JSON, und Schwarzbild-Frame-Filter.
- `backend/tests/test_fingerprint_matcher.py` (13 Tests): Mehrband-Index, Hamming-Ähnlichkeit, Mindest-Frame-Anzahl bei Video, Offset-Toleranz bei Video/Audio, Audio-Dauerkonflikt trotz Fingerprint-Match.
- `backend/tests/test_scanner_fingerprint.py` (2 Integrationstests): vollständiger Jobdurchlauf mit Profil `"fingerprint"` — zwei Bilder desselben Motivs in unterschiedlicher Auflösung erzeugen genau einen `image_phash`-Treffer, ein unbeteiligtes Bild keinen; Video ohne verfügbares `ffmpeg`/Laufzeit schlägt kontrolliert fehl (Job schließt "mit Fehlern" ab, kein Absturz).
- `pytest -q` → **146 passed, 4 skipped** (23 neue Tests), `ruff check app tests` → "All checks passed!". Alembic-Migration gegen frische SQLite-DB sauber bis Head durchgelaufen.
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E** (Scratch-Server, 7 synthetische Bilder, Profil "Ähnlichkeitssuche"): Job lief durch ("Abgeschlossen", 0 Fehler); Treffer-Seite zeigt das absichtlich erzeugte Ähnlichkeitspaar korrekt als "Bild: starke Ähnlichkeit" (Score 100); CSV-Export-Link vorhanden; Art-Dropdown (Bild/Video/Audio) funktioniert.

**Dabei entdeckt und noch am selben Tag behoben (vorbestehender Bug, unabhängig von Phase D, kein Diff in `CompareMatrix.tsx` durch die Phase-D-Arbeit selbst):** Der "Vergleichen"-Button öffnete die Vergleichsmatrix, die dann mit `Uncaught TypeError: Converting circular structure to JSON` abstürzte (leere Seite). Ursache in `rowIsIdentical()` (`CompareMatrix.tsx`): `JSON.stringify` auf das Ergebnis von `row.render(...)` schlug fehl, sobald eine Zelle eine React-Fiber-/DOM-Referenz enthielt (betraf vermutlich jeden Vergleich, nicht nur Fingerprint-Treffer — reproduziert mit dem bestehenden "Behalten"-Checkbox-Feld). **Fix:** `rowIsIdentical` fängt den Serialisierungsfehler jetzt ab und wertet die Zeile im Zweifel konservativ als "unterschiedlich" (bleibt sichtbar/markiert), statt die ganze Seite abstürzen zu lassen. Browser-E2E bestätigt: Vergleichsmatrix öffnet, "Behalten"-Checkbox und "Nur Unterschiede"-Filter funktionieren fehlerfrei (Konsole ohne neue Fehler).

**Noch nicht Teil dieser Änderung (bewusste Abgrenzung):** keine Zeitversatz-/Teilszenen-Suche bei Video (nur fester Sample-Raster); keine Crop-/Rotations-/Farbverschiebungs-Toleranz bei Bildern; kein persistenter BK-Tree-Index (Bucketierung läuft pro Lauf neu aus der DB); kein automatischer "gleiches Werk"-Schluss — immer nur Hinweis mit Score; ein zuvor passendes Paar, das durch eine Fingerprint-Änderung aus allen gemeinsamen Bändern/Fenstern herausfällt, wird nicht aktiv erkannt (bleibt bis zum nächsten Treffer-Fund unverändert stehen).

### Entwicklungsprotokoll (Fortsetzung 7)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase D: Bild-/Video-/Audio-Fingerprints (`image_phash`/`video_phash`/`audio_chromaprint`), neues Profil `fingerprint`, Migration `a3f6c9d1e204`, neue Module `fingerprint_extractor.py`/`fingerprint_matcher.py`, neue Treffer-Karte im Frontend | pytest 146/4 skipped (23 neue Tests), ruff clean, tsc+Build grün, Browser-E2E (Ähnlichkeitspaar korrekt erkannt, Score 100) | Keine Zeitversatzsuche bei Video, keine Crop-/Rotationstoleranz bei Bildern, kein persistenter Index |
| 28.12.2026 | Fix: CompareMatrix-Absturz (`Converting circular structure to JSON` in `rowIsIdentical`) bei jedem Dateivergleich — vorbestehender, von Phase D unabhängiger Bug, dabei entdeckt | tsc+Build grün, Browser-E2E (Vergleichsmatrix, Behalten-Checkbox, Nur-Unterschiede-Filter alle fehlerfrei) | — |

## Dashboard-Kachel "Geschätztes Einsparpotenzial" (28.12.2026)

Nutzerwunsch (nach Phase D priorisiert): "Geschätztes Einsparpotenzial als Dashboard-Kachel (Summe über alle offenen Duplikat-Gruppen). Das klingt gut."

**Definition:** Summe über alle **offenen** `exact_duplicate`-Gruppen (keine Review oder Review-Status `open` — sobald eine Gruppe als `reviewed`/`intentional_variant`/`not_duplicate` markiert ist, zählt sie nicht mehr mit, der Nutzer hat sich bereits damit befasst) von jeweils (Summe aller Mitgliedsgrößen − Größe des Gruppen-Repräsentanten, der hypothetisch "behalten" wird). Hardlink-Dateien, die sich denselben Inode mit der behaltenen Datei oder einer anderen bereits gezählten verworfenen Datei teilen, zählen **nicht** doppelt (docs/02 §5) — dieselbe Logik, die bisher schon für die Vergleichsmatrix galt, jetzt als gemeinsamer Helfer `estimate_hardlink_aware_saving()` in `app/serializers.py` (von `/comparisons` und `/dashboard` genutzt, kein duplizierter Code mehr). Ausdrücklich als **rein hypothetisch** gekennzeichnet (Hinweistext unter der Kachel) — keine echte Speicherplatzmessung, keine Dateiänderung.

**Backend:** neue Funktion `estimated_open_duplicate_saving_bytes(db)` in `app/serializers.py`; neues Feld `estimated_saving_bytes` in `DashboardOut`/`GET /api/v1/dashboard`.

**Frontend:** neue Kachel auf der Übersicht-Seite neben "Exakte Duplikatgruppen", mit erklärendem Hinweistext darunter.

**Testnachweise:**
- Bestehender Dashboard-Test erweitert (`test_api_roots_jobs.py`): Kachel zeigt die Größe der einen überzähligen Kopie.
- Neue Datei `tests/test_dashboard_savings.py` (2 Tests): Hardlink-Mitglied einer Gruppe zählt nicht mit (nur die echte dritte Kopie); eine als "Geprüft" markierte Gruppe fällt vollständig aus der Summe.
- `pytest -q` → **148 passed, 4 skipped** (2 neue Tests), `ruff check app tests` → "All checks passed!".
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E**: Kachel zeigt korrekt 5.47 KiB (eine Kopie) bei einer offenen exakten Duplikatgruppe; nach "Review speichern" mit Status "Geprüft" sinkt die Kachel sofort auf 0 B.

### Entwicklungsprotokoll (Fortsetzung 8)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Dashboard-Kachel "Geschätztes Einsparpotenzial" (Summe über offene exakte Duplikatgruppen, hardlink-aware, Review-Status-sensitiv); gemeinsamer Helfer `estimate_hardlink_aware_saving()` für `/comparisons` und `/dashboard` | pytest 148/4 skipped (2 neue Tests), ruff clean, tsc+Build grün, Browser-E2E (5.47 KiB → 0 B nach Review) | — |

## Fertig-Benachrichtigung bei Scan-Ende (28.12.2026)

Nutzerwunsch: "Fertig-Benachrichtigung klingt auch an sich passend. Wichtig wäre dann aber auch, dass der Scan weitergeht auch wenn man die Seiten wechselt." Letzteres war bereits vorher der Fall — der Scan läuft serverseitig in einem Hintergrund-Worker, unabhängig von Browser-Tab/Seite (siehe `app/worker.py`/`run_job_sync`); diese Änderung ist rein ein zusätzliches Signal, kein Bugfix am Scan-Ablauf.

**Umsetzung:** Neue Komponente `JobNotificationWatcher` (`frontend/src/components/JobNotificationWatcher.tsx`), in `Layout.tsx` eingehängt (nicht nur auf der Scan-Seite — läuft seitenübergreifend, solange der Tab offen ist). Pollt `/api/v1/jobs` (5 s, teilt sich den React-Query-Cache mit der Scans-Seite), merkt sich beim ersten Laden den Ist-Stand bereits abgeschlossener Jobs (keine rückwirkenden Benachrichtigungen für alte Scans) und zeigt bei jedem neuen Übergang in einen Endzustand (`completed`/`completed_with_errors`/`failed`/`canceled`) eine Browser-`Notification` mit Profil und Verarbeitungszahlen — pro Job höchstens einmal (per `tag`/In-Memory-Set dedupliziert, unabhängig davon, ob Benachrichtigungen zum Zeitpunkt des Übergangs an- oder ausgeschaltet waren).

Opt-in über neue Karte "Benachrichtigungen" in den Einstellungen (für alle Rollen sichtbar, nicht nur Admin — reine Browser-/Geräteeinstellung ohne Serverzustand): Button fordert die Browser-Berechtigung an (`Notification.requestPermission()`), Zustand (aktiv/blockiert/nicht unterstützt) wird live angezeigt, Ein/Aus-Schalter in `localStorage` (`mdi_notify_on_job_finish`).

**Bewusste Abgrenzung:** Die Benachrichtigung erscheint nur, solange der Browser-Tab geöffnet ist — kein Service-Worker-Push, der auch bei geschlossenem Tab benachrichtigt (würde eine eigene Push-Infrastruktur plus HTTPS/Origin-Anforderungen bedeuten, in V1 bewusst nicht enthalten). Das ist im Hinweistext in den Einstellungen so benannt, keine Überversprechung.

**Testnachweise:**
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E**: Ohne Berechtigung zeigt die Karte korrekt "Im Browser blockiert" mit deaktiviertem Aktivieren-Button. Da sich eine echte Browser-Berechtigungserteilung in der automatisierten Browser-Pane nicht auslösen lässt, wurde die `Notification`-API gezielt durch eine Spion-Implementierung ersetzt (`Notification.permission = "granted"`, Konstruktor protokolliert Aufrufe) und ein echter Scan gestartet: Die Benachrichtigung "Scan abgeschlossen" mit korrektem Profil/Verarbeitungszahlen-Text feuerte genau einmal nach Jobende, bei weiteren Polls kein zweites Mal.

### Entwicklungsprotokoll (Fortsetzung 9)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Fertig-Benachrichtigung (Browser-Notification bei Scan-Ende), seitenübergreifend über `JobNotificationWatcher` in `Layout.tsx`, Opt-in in den Einstellungen | tsc+Build grün, Browser-E2E (Notification-Spion bestätigt genau eine Benachrichtigung pro Job) | Nur bei geöffnetem Tab (kein Service-Worker-Push), bewusst so dokumentiert |

## Geplante Scans (28.12.2026)

Nutzerwunsch (dritter der vier priorisierten Folgepunkte): Scans sollen sich im Tool selbst zeitlich planen lassen, statt sie jedes Mal von Hand zu starten.

**Umsetzung:** Neue Tabelle `schedules` (Migration `ccc90ce7aecb`): ein Zeitplan = eine Root + ein Profil + eine Tageszeit (`time_of_day`, Format `HH:MM`, **Europe/Berlin-Wanduhrzeit** — konsistent mit der sonstigen UI-Zeitdarstellung, nicht UTC) + optional eine Auswahl an Wochentagen (leer = täglich). Neuer Hintergrundtask `app/scheduler.py::scheduler_loop`, analog zum bestehenden `app/worker.py::worker_loop` in der `lifespan`-Funktion gestartet (zweiter `asyncio.create_task`, sauber mitbeendet). Prüft alle 30 s über `check_and_trigger_schedules()`, ob ein aktiver Zeitplan fällig ist (Wochentag passt, aktuelle Berlin-Uhrzeit minutengenau gleich, heute noch nicht ausgelöst) und legt dafür einen ganz normalen `Job` an (`Job.triggered_by_schedule_id`, neue Spalte, `ON DELETE SET NULL` — ein gelöschter Zeitplan lässt den historischen Job unangetastet, nur das Label verschwindet). Der Worker verarbeitet ihn danach wie jeden manuell gestarteten Job.

Eine zum Auslösezeitpunkt **deaktivierte oder gelöschte Root** lässt den Job bewusst nicht fehlschlagen, sondern wird übersprungen und als `last_error` am Zeitplan sichtbar vermerkt (AGENTS.md: Fehler sichtbar melden, nicht verschlucken); `last_triggered_at` wird auch dabei gesetzt, damit an diesem Tag nicht wiederholt (erfolglos) versucht wird.

Neuer Router `app/routers/schedules.py` (`GET/POST /api/v1/schedules`, `PATCH/DELETE /api/v1/schedules/{id}`, Mutation admin-only wie bei Roots/Jobs). Neue Karte "Geplante Scans" auf der Scans-Seite (nur Admin): Formular (Root, Profil, Uhrzeit, Wochentage-Checkboxen) + Tabelle bestehender Zeitpläne mit Aktivieren/Deaktivieren/Löschen und sichtbarem `last_error`/`last_triggered_at`. Jobverlauf-Tabelle hat eine neue Spalte "Start", die bei automatisch gestarteten Jobs "Zeitplan: `<Root>` · `<Uhrzeit>`" statt "Manuell" zeigt.

Neue Abhängigkeit `tzdata==2024.2` (reines Python-Paket, Fallback-Zeitzonendatenbank für `zoneinfo.ZoneInfo("Europe/Berlin")` — unter Windows zwingend nötig, da Windows keine IANA-Zeitzonendaten mitbringt; im Docker-Image zusätzliche Absicherung, falls das schlanke Debian-Basisimage `/usr/share/zoneinfo` nicht enthält).

**Bewusste Abgrenzung:** Kein Cron-Ausdruck, keine Mehrfachauslösung pro Tag, keine Zeitzonen-Auswahl pro Zeitplan (immer Europe/Berlin, passend zur restlichen UI) — für den Anwendungsfall "nachts automatisch scannen" bewusst ausreichend einfach gehalten.

**Testnachweise:**
- Backend: `pytest -q` → **156 passed, 4 skipped** (8 neue Tests in `test_api_schedules.py`: CRUD, Validierung, Nicht-Admin 403, Auslösen inkl. deaktivierter Root, Wochentags-Einschränkung, Job-Label + Verhalten nach Zeitplan-Löschung), `ruff check app tests` → "All checks passed!".
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E** (Scratch-Server, Root `wurzel1`): Zeitplan über die UI angelegt (Mo/Mi/Fr, 02:00) — dabei einen echten Bug gefunden und behoben: `ScheduleForm` initialisierte die Root-Auswahl beim ersten Render, bevor die Root-Liste geladen war, und aktualisierte sie danach nie (fixer `useState`-Initialwert statt `useEffect`) — Anlegen schlug mit "Bitte eine aktivierte Root auswählen" fehl, obwohl eine Root sichtbar ausgewählt war. Nach dem Fix: Anlegen, Deaktivieren/Aktivieren, Scheduler-Auslösung (`check_and_trigger_schedules` mit simulierter fälliger Zeit gegen die echte laufende Server-DB aufgerufen) erzeugte den Job korrekt, Jobverlauf zeigte "Zeitplan: wurzel1 · 02:00", Zeitplan-Tabelle zeigte "Zuletzt ausgelöst" aktualisiert; Löschen des Zeitplans entfernte ihn aus der Liste und ließ den historischen Job mit "Manuell" statt Zeitplan-Label zurück (ON DELETE SET NULL bestätigt).
- Docker-Build mit neuer Abhängigkeit (`tzdata`) noch nicht auf einem echten Host verifiziert (keine Docker-CLI in dieser Umgebung) — bestehender Hinweis aus Phase D gilt sinngemäß weiter.

### Entwicklungsprotokoll (Fortsetzung 10)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Geplante Scans (Zeitplan pro Root/Profil/Uhrzeit/Wochentage, Hintergrund-Scheduler, UI in Scans-Seite, Job-Herkunft sichtbar) | pytest 156/4 skipped (8 neue Tests), ruff clean, tsc+Build grün, Browser-E2E (inkl. gefundenem und behobenem Root-Auswahl-Bug) | Docker-Build mit `tzdata` noch nicht auf echtem Host verifiziert |

## TMDb-Anbindung (optional, 28.12.2026)

Nutzerwunsch (vierter und letzter der vier priorisierten Folgepunkte): optionale Metadaten-Anreicherung über TMDb (nicht IMDb — keine nutzbare öffentliche API), Jellyfin-Anbindung ausdrücklich nicht Teil dieser Umsetzung (laut Nutzer "eher optional und nicht als Pflicht").

**Umsetzung, bewusst klein gehalten (rein lesend, siehe AGENTS.md Abschnitt 2 — externe Dienste standardmäßig aus, API-Keys nur serverseitig, keine Posts/Deletes):**
- Neuer `app/tmdb_client.py`: `search_movies()` — eine einzige GET-Anfrage an `api.themoviedb.org/3/search/movie`, fester Host, `follow_redirects=False`, 8-Sekunden-Timeout, API-Schlüssel nur im `Authorization`-Header (nie in der URL), liefert normalisierte Kandidaten (TMDb-ID, Titel, Jahr, Kurzbeschreibung) — **keine Poster/Bilder**, bewusst nur Text-Metadaten.
- TMDb-Einstellungen (`enabled`, `api_key`) liegen in der bestehenden generischen `settings`-Tabelle, aber unter eigenen Schlüsseln **außerhalb** der an `GET /api/v1/settings` exponierten `ALLOWED_KEYS`-Liste — der Schlüssel wird nie wieder im Klartext zurückgegeben (`GET/PUT /api/v1/tmdb/settings` liefern nur `{"enabled", "has_api_key"}`), passend zu docs/05: "Secrets-Felder Write-only, nach Speichern maskiert".
- Neue Spalten auf `media` (Migration `9715d620a279`): `tmdb_id`, `tmdb_title`, `tmdb_year`, `tmdb_confirmed_at`, `tmdb_confirmed_by_user_id` — **immer manuell vom Nutzer bestätigt**, nie automatisch zugewiesen (AGENTS.md: keine aggressive automatische Zuweisung, Kandidaten bei Mehrdeutigkeit manuell bestätigen).
- Neuer Router `app/routers/tmdb.py`: `GET/PUT /api/v1/tmdb/settings`, `GET /api/v1/tmdb/search` (409 wenn deaktiviert/kein Schlüssel, 502 bei TMDb-Fehlern wie ungültigem Schlüssel oder Rate-Limit — Fehler sichtbar, nie stillschweigend leer), `POST /api/v1/tmdb/files/{id}/confirm`, `DELETE /api/v1/tmdb/files/{id}/match`. Alles admin-only (Auslösen einer externen Netzwerkanfrage ist eine andere Vertrauensstufe als reines Lesen lokaler Daten, passend zum bestehenden Muster bei Job-Erstellung).
- Frontend: neue Karte "TMDb-Anbindung (optional)" in den Einstellungen (Aktivieren-Checkbox, API-Schlüssel-Feld maskiert als Passwort, zeigt nur "gesetzt"/"nicht gesetzt"). Neuer Abschnitt "TMDb-Zuordnung" im Datei-Detailbereich der Dateien-Seite (nur bei Video-Dateien mit erfolgreicher Analyse): Suchformular vorausgefüllt mit erkanntem Titel/Jahr aus der Namenserkennung, Kandidatenliste mit "Bestätigen", bestätigte Zuordnung mit "Entfernen"; für Viewer nur lesend (bestätigte Zuordnung sichtbar, kein Such-/Bestätigen-Zugriff — löst keine externe Anfrage aus).
- Neue Abhängigkeit `httpx==0.28.1` (war bereits transitiv vorhanden, jetzt direkt in `requirements.txt` gepinnt, da jetzt auch von Anwendungscode genutzt, nicht nur vom Testclient).

**Bewusste Abgrenzung:** Keine Jellyfin-/Radarr-/Sonarr-/MusicBrainz-Anbindung (laut Nutzer ausdrücklich nicht Teil dieser Umsetzung); keine Poster-/Bild-Anzeige; keine automatische Zuordnung oder Hintergrund-Anreicherung — jede Zuordnung ist ein expliziter, admin-ausgelöster Schritt pro Datei; keine Konflikterkennung zwischen mehreren Dateien mit widersprüchlichen TMDb-IDs in der Vergleichsmatrix (folgt ggf. später, docs/02 beschreibt das Konzept bereits).

**Testnachweise:**
- Backend: `pytest -q` → **165 passed, 4 skipped** (9 neue Tests in `test_api_tmdb.py`: Settings-Default, Schlüssel-Maskierung inkl. Behalten/Löschen, Nicht-Admin 403, Suche abgelehnt bei deaktiviert/fehlendem Schlüssel, Suche mit gemocktem `httpx.get` liefert normalisierte Kandidaten und überträgt den Schlüssel nur im Header nie in der URL, 401 wird als sichtbarer Fehler durchgereicht, Bestätigen/Entfernen-Rundlauf inkl. Sichtbarkeit über `GET /api/v1/files`, unbekannte Datei → 404), `ruff check app tests` → "All checks passed!". Kein Test führt eine echte Netzwerkanfrage aus (`httpx.get` ist in allen Tests gemockt).
- Frontend: `npx tsc --noEmit` + `npm run build` fehlerfrei.
- **Manueller Browser-E2E** (Scratch-Server, Datei direkt in der DB angelegt, da in dieser Windows-Entwicklungsumgebung kein ffmpeg/ffprobe verfügbar ist, siehe `project_local_features_oct2026`-Linie dieser Art Einschränkung): TMDb aktiviert, Fake-Schlüssel gespeichert — Einstellungsseite zeigte korrekt "Gespeichert", Checkbox aktiv, Schlüsselfeld maskiert mit Hinweistext "gesetzt — leer lassen, um ihn zu behalten". Dateien-Seite zeigte das vorausgefüllte Suchformular (Titel/Jahr aus Namenserkennung); "TMDb durchsuchen" gegen den **echten** TMDb-Host ausgelöst — Fake-Schlüssel wurde korrekt als "TMDb-API-Schlüssel ungültig oder abgelehnt" zurückgemeldet, bestätigt echte Konnektivität und Fehlerbehandlung ohne echten Schlüssel zu benötigen. Bestätigen/Entfernen einer Zuordnung über die UI funktionierte beide Richtungen korrekt. Eine echte erfolgreiche Suche mit gültigem TMDb-Schlüssel wurde nicht live getestet (kein TMDb-Konto in dieser Umgebung) — dafür aber vollständig über den gemockten Pytest-Pfad abgedeckt.
- Docker-Build mit neuer direkter Abhängigkeit (`httpx`, vorher nur transitiv) noch nicht auf einem echten Host verifiziert — gleicher offener Punkt wie bei `tzdata`.

### Entwicklungsprotokoll (Fortsetzung 11)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | TMDb-Anbindung (optional, rein lesend): Einstellungen (Write-only-Schlüssel), Suche, manuelles Bestätigen/Entfernen pro Datei | pytest 165/4 skipped (9 neue Tests, httpx gemockt), ruff clean, tsc+Build grün, Browser-E2E (echter TMDb-Host, Fehlerpfad mit Fake-Schlüssel bestätigt) | Jellyfin/Radarr/Sonarr bewusst nicht enthalten; Docker-Build mit `httpx` als Direktabhängigkeit noch nicht auf echtem Host verifiziert |

## Fix: Phase D markierte bereits geprüfte Fingerprint-Treffer bei jedem Rerun erneut als stale (28.12.2026, bei erneuter Prüfung von Phase D gefunden)

Nutzerwunsch: "Phase D sollte nochmal geprüft werden." Beim Review von `_match_fingerprints` fiel auf, dass die Funktion (anders als das strukturell gleichartige `_match_names`) bei **jedem** Lauf des Profils "fingerprint" sämtliche gefundenen Kandidatenpaare bedingungslos überschrieb: `evaluated_at` wurde immer neu gesetzt und `stale` immer auf `reviewed` gesetzt — auch wenn sich an den zugrunde liegenden Fingerprints seit der letzten Bewertung nichts geändert hatte. Konkret: Ein Nutzer prüft ein Bild-/Video-/Audio-Ähnlichkeitspaar und markiert es als "geprüft" — beim nächsten erneuten Scan mit Profil "fingerprint" (z. B. über einen Zeitplan) wäre das Paar sofort wieder als "stale" (veraltet/neu zu prüfen) aufgetaucht, obwohl sich nichts geändert hat. Das widerspricht dem eigenen Docstring ("bei abweichender Neubewertung als stale markiert") und dem bei `_match_names` bereits korrekt gelösten Muster.

**Ursache:** `_match_names` erkennt unveränderte Paare über eine gespeicherte Eingaben-Signatur (`name_match_fingerprint`, Spalte auf `matches`) und überspringt sie komplett, wenn sich nichts geändert hat. `_match_fingerprints` hatte keine entsprechende Signatur und bewertete deshalb bei jedem Lauf blind neu.

**Fix:** Die Spalte `matches.name_match_fingerprint` wurde methodenneutral zu `match_input_signature` umbenannt (Migration `f1a2b3c4d5e6`) und wird jetzt auch von der Fingerprint-Bewertung genutzt. Neuer Helfer `_fingerprint_pair_signature()` (sortierte `Fingerprint.input_signature` beider Seiten + Algorithmus-Version); `_record()` in `_match_fingerprints` überspringt ein Paar jetzt vollständig, wenn die Signatur unverändert ist (kein `evaluated_at`-Bump, kein erneutes `stale`-Setzen) — identisch zum Verhalten von `_match_names` bei unveränderten Eingaben.

**Testnachweis:** Neuer Test `test_fingerprint_match_does_not_reflag_reviewed_pair_when_unchanged` in `backend/tests/test_scanner_fingerprint.py`: läuft den Job dreimal unverändert (inkl. nach einem gesetzten Review) und bestätigt, dass `evaluated_at`/`stale` unangetastet bleiben; überschreibt die Bilddatei danach real mit einer leicht veränderten Variante (Hamming-Distanz 4 von 64 Bit, Score 94, bleibt in 2 von 4 Mehrband-Buckets ein Kandidat) und bestätigt, dass eine **echte** Änderung das bereits geprüfte Paar weiterhin korrekt als stale markiert. `pytest -q` → **166 passed, 4 skipped** (1 neuer Test), `ruff check app tests` → "All checks passed!", `npx tsc --noEmit` + `npm run build` weiterhin fehlerfrei (reine Backend-Änderung, Frontend unberührt).

### Entwicklungsprotokoll (Fortsetzung 12)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Fix: `_match_fingerprints` markierte bereits geprüfte Paare bei jedem unveränderten Rerun erneut als stale; Spalte `matches.name_match_fingerprint` → `match_input_signature` umbenannt und methodenübergreifend genutzt (Migration `f1a2b3c4d5e6`) | pytest 166/4 skipped (1 neuer Test), ruff clean, tsc+Build grün | — |

## Phase E, Teil 1: Joblog-Grenze + Indexwartung (28.12.2026)

Nutzerwunsch: "Phase E weiter vorbereiten", konkret zuerst "Job-/Log-Limits + Indexwartung" (von vier vorgeschlagenen Phase-E-Teilstücken). Jobs (und über ON DELETE CASCADE ihre JobRoot-/ScanError-Zeilen) wuchsen bisher unbegrenzt — docs/06 nennt Phase E explizit "Cache-/Joblog-Limits" und "Indexwartung".

**Umsetzung:**
- Neues Modul `app/maintenance.py`: `prune_old_jobs()` löscht abgeschlossene Jobs (erkannt an gesetztem `finished_at` — laufende/wartende/pausierte Jobs haben das nie, werden also nie angefasst) älter als eine konfigurierbare Frist (`job_retention_days`, Default 90 Tage, 0 = deaktiviert); `vacuum_database()` führt `VACUUM` gegen die SQLite-Datei aus, höchstens einmal pro 7 Tage (Zeitpunkt in der bestehenden generischen `settings`-Tabelle vermerkt), läuft in einer eigenen AUTOCOMMIT-Verbindung außerhalb jeder ORM-Transaktion. `AuditLogEntry` (Admin-Aktionen) wird bewusst **nicht** geprunt — Sicherheits-/Nachvollziehbarkeitsprotokoll, kein Scan-Joblog.
- Neuer Hintergrundtask `maintenance_loop()` (gleiches Muster wie `app/scheduler.py`), läuft einmal pro `maintenance_interval_hours` (Default 24h), in `app/main.py` wie Worker/Scheduler verdrahtet.
- `job_retention_days` ist admin-editierbar über die bestehende generische `/api/v1/settings`-Route (gleiches Muster wie die Namensabgleich-Schwellen) und wird vom Hintergrundtask bei jedem Lauf live neu gelesen (Änderung wirkt ohne Neustart).
- Neuer Router `app/routers/maintenance.py`: `GET /api/v1/maintenance/status` (Frist + letzter VACUUM-Zeitpunkt), `POST /api/v1/maintenance/run` (sofortiger manueller Lauf) — beide admin-only.
- Frontend: neue Karte "Wartung — Joblog-Grenze" in den Einstellungen (Frist editierbar, "Jetzt aufräumen"-Button, zeigt letzten VACUUM-Zeitpunkt und das Ergebnis des letzten manuellen Laufs).

**Testnachweise:** `backend/tests/test_maintenance.py` (8 neue Tests): alte abgeschlossene Jobs werden gelöscht, laufende/wartende Jobs nie; `retention_days=0` deaktiviert; Löschen kaskadiert korrekt zu JobRoot/ScanError; VACUUM läuft beim ersten Aufruf, dann nicht erneut vor Ablauf der Frist; DB-Einstellung hat Vorrang vor der Config-Datei; API verlangt Admin-Rechte. `pytest -q` → **173 passed, 4 skipped**, `ruff check app tests` → "All checks passed!", `npx tsc --noEmit` + `npm run build` fehlerfrei. **Manueller Browser-E2E** (Scratch-Server `mdi_e10`): neue Karte sichtbar inkl. automatisch bereits beim Start gelaufenem VACUUM-Zeitstempel; Frist auf 30 Tage geändert, gespeichert, nach Seiten-Reload weiterhin 30 (DB-Persistenz bestätigt); "Jetzt aufräumen" zeigt korrekt "0 Job(s) gelöscht." (kein VACUUM, da Mindestfrist seit dem automatischen Start-Lauf noch nicht abgelaufen war — Drosselung bestätigt).

**Bewusste Abgrenzung:** Keine separaten "Ausschlussfenster" für Scan-Startzeiten (das ist ein eigenes, noch offenes Phase-E-Teilstück); PostgreSQL-spezifische Wartung (kein VACUUM-Äquivalent nötig) nicht implementiert, da PostgreSQL laut docs/06 "nur falls tatsächlich nötig" vorgesehen ist.

### Entwicklungsprotokoll (Fortsetzung 13)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase E, Teil 1: Joblog-Grenze (`job_retention_days`) + SQLite-Indexwartung (VACUUM), Hintergrundtask + Admin-API + Einstellungen-UI | pytest 173/4 skipped (8 neue Tests), ruff clean, tsc+Build grün, Browser-E2E (Frist-Änderung persistiert, manueller Lauf, Drosselung bestätigt) | Ausschlussfenster für Scan-Startzeiten noch offen (eigenes Phase-E-Teilstück) |

## Phase E, Teil 3: Backup/Upgrade/Rollback zu einer Betriebsanleitung gebündelt (28.12.2026)

Drittes der vier Phase-E-Teilstücke (docs/06: "Dokumentiertes Upgrade/
Backup/Rollback"). Vorher nur verstreut als einzelne Migrations-IDs in
den jeweiligen Feature-Abschnitten dieser Datei.

**Neues Dokument [`docs/09_BETRIEB_UPGRADE_BACKUP.md`](docs/09_BETRIEB_UPGRADE_BACKUP.md):**
- Backup: was gesichert werden muss (`MDI_DATA_DIR`: SQLite-DB + `secrets/`
  + optionale `config.yml`); zwei konkrete Wege — Container kurz stoppen
  und kopieren (einfach, sicher, konsistenter WAL-Checkpoint) oder
  `VACUUM INTO` ohne Ausfallzeit (über Pythons eingebautes `sqlite3`-Modul
  im Container, da das Image keine eigene `sqlite3`-CLI installiert hat).
- Upgrade: `docker compose pull && up -d`, Entrypoint führt
  `alembic upgrade head` automatisch vor dem API-Start aus; empfohlene
  Reihenfolge Backup → Upgrade → `/api/v1/health` prüfen.
- Rollback: der eigentliche Mechanismus ist der von `docker-publish.yml`
  automatisch vergebene `sha-<kurzer-commit-sha>`-Image-Tag (nicht
  `APP_VERSION`, die nicht bei jeder Änderung angehoben wird) — Image auf
  einen älteren `sha-...`-Tag zurücksetzen genügt, **solange** seitdem nur
  additive Migrationen liefen. Vollständige Migrationskette (`alembic
  history`) als Referenztabelle dokumentiert: aktuell ist jede Migration
  additiv bis auf die letzte (reine Spaltenumbenennung, keine
  Datenverluste) — reiner Image-Rollback ist nach heutigem Stand also
  immer sicher. Für den hypothetischen Fall einer künftigen destruktiven
  Migration: Restore aus dem Backup statt `alembic downgrade`, da eine
  `downgrade()`-Funktion nicht automatisch verlustfrei ist, wenn
  zwischenzeitlich Daten in die betroffene Spalte geschrieben wurden.

**Bewusste Abgrenzung:** Backup-Zeitplan/-Rotation bleibt Host-Sache
(Cron/Unraid-Plugin), keine App-Funktion; PostgreSQL-Migration und
Root-Mapping-Assistent sind eigene, noch offene Phase-E-Teilstücke.

### Entwicklungsprotokoll (Fortsetzung 14)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase E, Teil 3: Backup/Upgrade/Rollback zu `docs/09_BETRIEB_UPGRADE_BACKUP.md` gebündelt (Backup-Wege, Upgrade-Reihenfolge, Image-Tag-Rollback, vollständige Migrationskette als Referenz) | Dokumentation, gegen tatsächliches Entrypoint-/Dockerfile-Verhalten geprüft (kein `sqlite3`-CLI im Image, `python -m alembic` wie im Entrypoint) | Root-Mapping-Assistent und 10k/100k-Benchmark noch offen |

## Phase E, Teil 4: Root-Mapping-Assistent (28.12.2026)

Letztes der vier Phase-E-Teilstücke. Backend hatte das Feld
`roots.host_display_hint` ("nur Beschriftung", docs/03 §40) sowie die
Endpunkte `/roots/discover` (unkonfigurierte Verzeichnisse unter `/scan`
vorschlagen) und `/roots/browse` (klickbarer Verzeichnis-Browser) bereits
vollständig — nur die Oberfläche hat das Feld bisher nirgends angezeigt
oder editierbar gemacht. Kein neuer Endpunkt, keine Migration nötig.

**Warum nicht mehr:** Die App sieht ausschließlich den Container-Pfad
unter `/scan` — welcher echte Host-Pfad (z. B. `/mnt/user/Filme`)
dahinter per Docker-/Unraid-Template gemountet ist, kann sie grundsätzlich
nicht auslesen oder prüfen (kein Host-Zugriff, AGENTS.md Abschnitt 2). Ein
"Assistent" kann hier ehrlicherweise nur eine Gedächtnisstütze anbieten,
keine automatische Zuordnung vortäuschen.

**Umsetzung (`frontend/src/pages/ScansPage.tsx`):**
- `NewRootForm`: neues Feld "Echter Pfad auf dem Host (nur Hinweistext,
  nicht geprüft)". Beim Tippen eines Container-Pfads oder Auswählen über
  den Verzeichnis-Browser wird ein **Vorschlag** nach der in docs/03
  genannten Namenskonvention vorausgefüllt (`/scan/<name>` →
  `/mnt/user/<name>`) — nur bei einem echten POSIX-`/scan/...`-Pfad, sonst
  bleibt das Feld leer statt einen irreführenden Vorschlag zu zeigen.
  Sobald der Nutzer das Feld selbst anfasst, wird nichts mehr automatisch
  überschrieben. Erläuternder Hinweistext direkt im Formular, dass die App
  das nicht prüfen kann.
- `RootsTable`: neue Spalte "Host-Pfad (Hinweis)"; die bisherige
  Label-Umbenennung wurde zu einer gemeinsamen Bearbeitung von Label **und**
  Host-Pfad-Hinweis erweitert (ein PATCH mit beiden geänderten Feldern).

**Testnachweise:** `npx tsc --noEmit` + `npm run build` fehlerfrei; Backend
unverändert (`pytest -q` weiterhin 173/4 skipped, `ruff check app tests`
clean). **Manueller Browser-E2E** (Scratch-Server `mdi_e11`): Vorschlag
anfangs fehlerhaft entdeckt — da `MDI_SCAN_BASE` in dieser lokalen
Windows-Testumgebung selbst ein Windows-Pfad ist, erzeugte die erste
Fassung der Vorschlagslogik Unsinn (`/mnt/user/C:\...`); korrigiert auf
ein striktes `/^\/scan\/([^/]+)/`-Muster, das bei einem nicht passenden
Pfad lieber gar keinen Vorschlag zeigt. Danach bestätigt: manuell
getippter Pfad `/scan/filme` schlägt korrekt `/mnt/user/filme` vor; über
"Aktivieren" (Discover-Karte) angelegte Root zeigt zunächst "–", Hinweis
über "Bearbeiten" auf `/mnt/user/Filme-Freigabe` gesetzt, gespeichert,
nach vollem Seiten-Reload weiterhin vorhanden (DB-Persistenz bestätigt).

### Entwicklungsprotokoll (Fortsetzung 15)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase E, Teil 4: Root-Mapping-Assistent — `host_display_hint` in der Scans-UI sichtbar/editierbar gemacht, Namenskonvention-Vorschlag beim Pfad-Picker | tsc+Build grün, Backend unverändert (173/4 skipped), Browser-E2E (Vorschlag korrigiert nach Windows-Pfad-Fehlversuch, Bearbeiten + Reload-Persistenz bestätigt) | Alle vier Phase-E-Teilstücke aus "alles hintereinander weg" erledigt bis auf den 10k/100k-Benchmark (100k läuft noch) |

## Phase E, Teil 2: Performance-Benchmark 10k/100k synthetische Dateien (28.12.2026)

docs/06 fordert für Phase E ausdrücklich: "Metriken und Limits
dokumentieren statt unbelegte Performanceversprechen." Neues,
wiederverwendbares Werkzeug `backend/scripts/benchmark_scan.py`: erzeugt
eine synthetische Bibliothek aus kleinen Zufallsdateien (1–8 KB) in einem
frischen Scratch-Verzeichnis mit eigener Scratch-SQLite-DB (nie die echte
Konfiguration/Datenbank des Nutzers), misst einen vollständigen
Job-Durchlauf (Profil `exact`) je Stufe (Zeitstempel über ein
nicht-invasives Monkeypatch von `_save_progress`, ohne `scanner.py`
selbst zu verändern), plus Python-Heap-Peak (`tracemalloc`, plattform­
unabhängig) und — wo verfügbar (Linux/Mac) — OS-Peak-RSS
(`resource.getrusage`; auf diesem Windows-Entwicklungsrechner nicht
verfügbar, explizit als `null` ausgewiesen statt erfunden). 1 Mio. Dateien
bewusst nicht gemessen (laut docs/06 "optional") — bei der unten
gemessenen Rate hätte das viele Stunden auf diesem Entwicklungsrechner
gedauert; der Nutzer kann `benchmark_scan.py --file-count 1000000` bei
Bedarf auf der echten Zielhardware (Unraid-Server) selbst laufen lassen.

**Stolperstein unterwegs:** Der erste Lauf fand 0 Dateien und lief in
< 1 s durch — `_discover_root` bricht bei einer "fail-closed"
Read-only-Prüfung (`app/path_safety.py`, kein `/proc/self/mountinfo` auf
Windows) sofort mit `root_unavailable` ab, ohne überhaupt zu scannen.
Behoben wie in `tests/conftest.py`: `MDI_ALLOW_UNVERIFIED_RO=1` im
Benchmark-Skript selbst gesetzt (nur Entwicklung/Test, siehe
`app/path_safety.py` Docstring) — real gemessen wird danach in beiden
Läufen `final_state: "completed"`.

**Ergebnisse (dieser Windows-Entwicklungsrechner, Profil `exact`, SQLite):**

| Dateien | Gesamtzeit | Discover | Hash | Match+Metadaten+Namensabgleich+Bericht | Durchsatz | Python-Heap-Peak |
|---|---|---|---|---|---|---|
| 10.000 | 187,9 s | 48,5 s | 139,3 s | ~0,1 s | 53,2 Dateien/s | 42,7 MiB |
| 100.000 | 2.477,7 s (41,3 min) | 566,1 s (9,4 min) | 1.911,1 s (31,9 min) | ~0,5 s | 40,4 Dateien/s | 417,6 MiB |

**Einordnung (die eigentliche Erkenntnis, nicht nur die Zahlen):**
Discover und Hash dominieren beide Läufe vollständig — Match/Metadaten/
Namensabgleich/Bericht zusammen liegen durchgängig im Sub-Sekundenbereich,
weil die hier verwendeten `.bin`-Testdateien keine Video/Bild/Audio-
Metadaten enthalten und als Zufallsdaten nie Namens-/Exakt-Kandidaten
bilden. Der Durchsatz sinkt mit wachsender Dateizahl (53,2 → 40,4
Dateien/s), ist also **nicht konstant** — ein Hinweis darauf, dass die
Pro-Datei-Kosten mit der Tabellengröße selbst wachsen (`_discover_root`
und die Hash-Stufe öffnen laut Code je Datei eine eigene
`with session_local() as db:`-Sitzung/Commit; das ist das bereits
bestehende, bewährte Muster aus Phase A, hier aber erstmals unter realer
Last vermessen statt nur angenommen). Das ist eine reale, bisher nur
vermutete Grenze dieses Entwurfs, keine Behauptung einer bestimmten
Dateianzahl, die "noch geht" — auf echter Server-Hardware (SSD-Appdata
statt dieses Entwicklungsrechners) dürften die absoluten Zeiten
abweichen, die **Tendenz** (sinkender Durchsatz bei wachsender
Bibliothek) aber grundsätzlich bestehen bleiben, da sie aus der
Anzahl der DB-Transaktionen folgt, nicht aus der Hardware.

**Bewusst nicht Teil dieser Umsetzung:** keine Optimierung des
Commit-pro-Datei-Musters (z. B. Batch-Commits) — das wäre eine
Architekturänderung mit eigenem Akzeptanztest, nicht Teil eines reinen
Mess-/Dokumentationsauftrags; als möglicher künftiger Optimierungspunkt
hier festgehalten, falls die echte Bibliotheksgröße des Nutzers das
tatsächlich nötig macht.

### Entwicklungsprotokoll (Fortsetzung 16)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 28.12.2026 | Phase E, Teil 2: Performance-Benchmark 10k/100k (neues `backend/scripts/benchmark_scan.py`), Ergebnisse dokumentiert: 53,2 bzw. 40,4 Dateien/s, Discover+Hash dominieren, sinkender Durchsatz bei wachsender Bibliothek | Benchmark-Läufe selbst sind der Nachweis (final_state completed, siehe Tabelle); pytest/ruff/tsc/Build unverändert, da reines Zusatzwerkzeug ohne App-Code-Änderung | Batch-Commit-Optimierung als möglicher künftiger Schritt festgehalten, nicht umgesetzt; 1-Mio-Lauf optional, nicht gemessen |

**Damit sind alle vier vom Nutzer priorisierten Phase-E-Teilstücke
("alles hintereinander weg") abgeschlossen:** Joblog-Grenze +
Indexwartung, Performance-Benchmark 10k/100k, Backup/Upgrade/Rollback-
Doku, Root-Mapping-Assistent. Aus docs/06 weiterhin offen für Phase E:
Ausschlussfenster für Scan-Startzeiten, Mehrsprachigkeit, optionale
PostgreSQL-Migration.

## Namensabgleich-Verbesserung + visuelle Vorschau in der Vergleichsmatrix (29.12.2026)

Anlass: Auf dem echten Server erzeugte der Namensabgleich tausende
"Nur Namenshinweis"-Treffer zwischen WhatsApp-/Kamera-Videos
(`VID-20220910-WA0000.mp4` vs. `VID-20210125-WA0018.mp4`, Pagination
"1–20 von 20001"). Ursache war **keine** fehlerhafte Metadaten-
Kreuzvalidierung (Dauer/Jahr wurden bereits korrekt gegengeprüft),
sondern dass Kamera-/Messenger-Autonamen (Gerätepräfix + Datum/Zähler)
rein zeichenkettenbasiert zufällig ähnlich aussehen.

- `backend/app/title_parser.py` (Version title-v2): neue Erkennung
  `_looks_like_capture_dump()` für Autonamen (WhatsApp `VID-`/`IMG-`/
  `AUD-`, Android `VID_`/`PXL_`/`DSC_`, GoPro, Screenrecorder u. a.) —
  solche Dateien bekommen `title_guess = None` und **keinen** Fallback
  auf den (für alle Dateien identischen) Ordnernamen, nehmen also gar
  nicht erst am Namensabgleich teil. Ein echter Titel mit Zahlen
  ("Spider Man 2") bleibt unberührt, da immer mindestens ein echtes
  Wort-Token vorhanden ist (bewusst nicht zu aggressiv ausgrenzend).
- `backend/app/name_matcher.py` (Version name-v2): ein klarer
  Dauer-Widerspruch (>5 % Abweichung) wird jetzt als sichtbarer
  `duration_conflict` geführt (Kategorie "Konflikt" statt stillschweigend
  nur niedrigerer Score) — konsistent mit der bestehenden Behandlung von
  Jahr-/Episoden-Konflikten.
- `backend/app/scanner.py`: `_name_match_fingerprint` bezieht jetzt die
  Algorithmusversion mit ein, damit eine reine Logikänderung (wie diese)
  auch bei unveränderten Dateien zur Neubewertung bestehender Treffer
  beim nächsten Scan führt (vorher nur bei geänderten Titel-/Jahr-/
  Dauer-Werten) — bestehende WhatsApp-Namenstreffer werden beim nächsten
  Scan als "veraltet" markiert, nicht gelöscht.
- Neue visuelle Vorschau in der Vergleichsmatrix: `backend/app/
  thumbnails.py` (Bild-Thumbnail via Pillow, Video-Einzelframe via
  ffmpeg, beides nur lesend, nichts dauerhaft gespeichert) + Route
  `GET /api/v1/files/{id}/thumbnail`, eingebunden als neue "Vorschau"-
  Sektion ganz oben in `CompareMatrix.tsx` (`ThumbnailCell`, mit
  Fallback-Text statt kaputtem Bild bei Audio/sonstigen Dateien oder
  Extraktionsfehlern, z. B. fehlendem ffmpeg).
- Das tiefere Problem "gleicher Film in anderer Qualität, komplett
  anderer Dateiname" wird bereits durch Phase D (perzeptuelle
  Fingerprints, Profil "fingerprint") abgedeckt — hier nicht erneut
  gelöst.
- Bewusst nicht Teil dieser Änderung: manuelle Auswahl/Aufräumen
  (Löschen/Verschieben von Duplikaten) — laut AGENTS.md Abschnitt 2
  ausdrücklich ein eigenes, späteres Feature mit gesonderter
  Nutzerfreigabe, kein Bestandteil dieser Spezifikation.

### Entwicklungsprotokoll (Fortsetzung 17)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 29.12.2026 | Namensabgleich: Kamera-/Messenger-Autonamen ausgeschlossen (title-v2), Dauer-Widerspruch jetzt sichtbarer Konflikt (name-v2), Algorithmusversion erzwingt Neubewertung; neue Vorschau (Bild-Thumbnail/Videoframe) in der Vergleichsmatrix (`app/thumbnails.py`, `GET /files/{id}/thumbnail`) | pytest 187/4 skipped (10 neue Tests: Titel-Parser, Name-Matcher, Thumbnails, API), 1 vorbestehender unabhängiger Flake (`test_scheduler_triggers_due_schedule_and_skips_disabled_root`, reproduziert auch isoliert vor dieser Änderung); ruff clean; tsc+Build grün; Browser-E2E (Scratch-Server: WhatsApp-Namenspaar erzeugt keinen Treffer mehr, Bild-Vorschau zeigt echtes Bild, Video-Vorschau fällt ohne ffmpeg sauber auf Hinweistext zurück) | Bestehende WhatsApp-Namenstreffer auf dem echten Server werden erst beim nächsten Scan als "veraltet" markiert, nicht automatisch bereinigt; Video-Vorschau in dieser Entwicklungsumgebung nicht mit echtem ffmpeg verifiziert (hier nicht installiert) |

## Aufräumfunktion (Quarantäne) für bestätigte Exakt-Duplikate (29.12.2026)

Anlass: Nutzerwunsch, das in der vorigen Änderung bewusst zurückgestellte
"manuelle Aufräumen/Löschen von Duplikaten" jetzt vorzubereiten — per ENV
aktivierbar, standardmäßig aus, mit Hinweis im Webinterface, falls jemand
es ohne Aktivierung versucht.

Das ist eine **explizite, eng gefasste Ausnahme** von der bisherigen
"unverhandelbaren Sicherheitsregel" in `AGENTS.md` Abschnitt 2 ("keine
Lösch-/Verschiebeoperationen an Quellmedien") — genau die dort selbst
vorgesehene "gesonderte Nutzerfreigabe für ein späteres Projektfeature".
`AGENTS.md` wurde dafür um einen neuen, präzise abgegrenzten Absatz
ergänzt (nicht ersatzlos gestrichen); alle übrigen Invarianten bleiben
unverändert (Mounts standardmäßig weiterhin read-only, kein Score-
basiertes Löschen, admin-only, protokolliert).

**Zwei-Schalter-Design**, weil ein `:ro`-Docker-Mount jede Schreiboperation
physisch verweigert, unabhängig von App-Logik:
1. Globaler Schalter `MDI_QUARANTINE_DIR` (ENV, Default nicht gesetzt):
   wohin verschoben wird — frei wählbarer, separat gemounteter,
   beschreibbarer Pfad (muss nicht der Quell-Mount sein).
2. Pro-Root-Schalter `Root.cleanup_enabled` (DB, Default aus): woraus
   verschoben werden darf. Nur admin-seitig scharfstellbar, wenn
   `app/path_safety.py::validate_root_cleanup_mount()` den Mount dieser
   Root **in diesem Moment** als tatsächlich beschreibbar bestätigt (nie
   bei read-only oder unbestätigtem Status — fail-closed, Umkehrung der
   bestehenden Scan-Root-Prüfung `validate_root_is_usable`).

Wirkt ausschließlich auf `Group.type == "exact_duplicate"`-Gruppen
(Vollhash-bestätigt, nie Namens-/Fingerprint-Ähnlichkeitshinweise) mit
bereits gespeicherter `Review` (Status "reviewed", nicht-leere
`chosen_keep_file_ids` — bestehendes Feld, keine neue Auswahl-UI nötig)
und lehnt ab, wenn eine Gruppe dadurch vollständig geleert würde.
Verschiebt (`shutil.move`, funktioniert sowohl bei gleichem als auch bei
unterschiedlichem Dateisystem), **löscht nie** — weder Quelle noch
Quarantäne; echtes Löschen bleibt bewusst App-seitig nicht implementiert,
das macht der Nutzer bei Bedarf selbst außerhalb der App. Jede Datei
einzeln behandelt (ein Fehler blockiert die übrigen nicht), jede
Verschiebung protokolliert (`quarantine_entries` + `AuditLogEntry`),
`File.state` bekommt dafür den neuen Wert `quarantined` (eigener Wert
statt `missing`, damit ein beabsichtigtes Verschieben nie wie
unerwarteter Datenverlust aussieht).

- Backend: `app/cleanup.py` (`plan_quarantine_move`/`execute_quarantine_move`),
  neue Migration `b2d4e6f8a1c3` (`roots.cleanup_enabled`, Tabelle
  `quarantine_entries`), neue Routen `POST /roots/{id}/cleanup-enable`
  `.../cleanup-disable`, `GET /cleanup/status`, `GET/POST
  /groups/{id}/quarantine-plan` `.../quarantine`.
- Frontend: Scans-Seite zeigt je Root einen Aufräumen-Status/Schalter
  (mit Hinweis-Tooltip, wenn global deaktiviert); Treffer-Seite zeigt im
  Gruppen-Review-Panel nach gespeichertem Review einen Vorschau-Dialog
  (zeigt exakt, welche Datei wohin verschoben würde) mit Bestätigung vor
  dem eigentlichen Verschieben.

### Entwicklungsprotokoll (Fortsetzung 18)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 29.12.2026 | Aufräumfunktion (Quarantäne): `MDI_QUARANTINE_DIR` + `Root.cleanup_enabled` Zwei-Schalter-Gate, `app/cleanup.py`, Migration `b2d4e6f8a1c3`, neue Routen (`/cleanup/status`, `/roots/{id}/cleanup-enable|disable`, `/groups/{id}/quarantine-plan|quarantine`), Frontend-UI auf Scans-/Treffer-Seite, `AGENTS.md`-Ausnahme dokumentiert | pytest 215/4 skipped (15 neue Tests: `test_cleanup.py`, `test_api_cleanup.py`), derselbe 1 vorbestehende unabhängige Flake wie oben; ruff clean; tsc+Build grün; Browser-E2E (Scratch-Server: ohne `MDI_QUARANTINE_DIR` zeigt UI korrekt den Deaktiviert-Hinweis; mit gesetzter ENV-Variable schlägt das Scharfstellen einer Root korrekt mit "Beschreibbarkeit nicht bestätigbar, fail-closed" fehl, da diese Windows-Entwicklungsumgebung kein `/proc/self/mountinfo` hat — der volle Erfolgspfad mit tatsächlich verschobener Datei ist stattdessen in `test_cleanup.py::test_execute_moves_files_and_records_entries` und `test_api_cleanup.py::test_quarantine_group_full_success_path` über einen gemockten beschreibbaren Mount verifiziert) | Der volle Erfolgspfad (Root-Mount tatsächlich beschreibbar) ist hier nur über gemockten `check_mount_readonly` getestet, nicht gegen einen echten Linux-Mount — Verifikation gegen den echten Docker-Build/Unraid-Server steht noch aus; kein "Wiederherstellen"-Button (Daten dafür liegen in `quarantine_entries`, UI ist ein möglicher späterer Slice) |

## Fix: Vergleichsmatrix erschien nicht als Popup (29.12.2026, Nutzerrückmeldung)

Anlass: Nutzer meldete, die Vergleichsmatrix (`CompareMatrix.tsx`) erscheine nicht als
Popup/Frame, sondern wurde dort eingefügt, wo der auslösende Button in der normalen
Seite steht — bei der Öffnung aus der Namensähnlichkeit-Kandidatenliste musste man
dafür erst weit nach unten scrollen, da die Komponente bislang nur eine normale
`<div className="card">` ohne Overlay/Modal-Styling war.

- `frontend/src/components/CompareMatrix.tsx`: äußerer Wrapper ist jetzt ein echtes
  Overlay (`position: fixed`, `inset: 0`, dunkler Backdrop, zentriert, scrollbar bei
  langem Inhalt), schließt per Klick auf den Backdrop oder Escape-Taste zusätzlich zum
  bestehenden "Schließen"-Button. Betrifft alle drei Aufrufstellen in
  `MatchesPage.tsx` gleichermaßen, da der Fix an der Komponente selbst ansetzt.
- Kein erstes Modal/Overlay-Muster im Projekt vorhanden gewesen — keine bestehende
  CSS-Klasse wiederverwendet, stattdessen Inline-Styles analog zum übrigen
  Komponentenstil.

### Entwicklungsprotokoll (Fortsetzung 19)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 29.12.2026 | Fix: `CompareMatrix.tsx` als echtes Overlay/Popup (fixed+Backdrop+zentriert+Escape/Klick-außerhalb-zum-Schließen) statt normalem Seiteninhalt | tsc+Build grün; Browser-E2E (Scratch-Server: Öffnen aus Treffer-Seite zeigt Matrix sofort als zentriertes Overlay ohne Scrollen, Escape schließt sauber zurück zur Treffer-Seite) | Keine automatisierten Frontend-Tests für dieses Projekt vorhanden (nur tsc+Build als Verifikation, wie bei allen bisherigen Frontend-Änderungen) |

## Fix: Restzeit-Anzeige bei Scans missverständlich (29.12.2026, Nutzerrückmeldung live am echten Server)

Anlass: Nutzer beobachtete bei einem laufenden "Exakte Duplikate"-Scan über ~127.000 Dateien
die Anzeige "Teilhash (Größenkandidaten) 33 % 5/15 · ca. 3 Min. verbleibend" und meldete, das
komme nicht hin (letzter vergleichbarer Scan dauerte ~7 Std.) und die Angabe werde beim
Zusehen "immer länger".

Ursachenanalyse (`backend/app/scanner.py`): Die Restzeit-Schätzung war technisch korrekt,
aber nur für die aktuelle, oft sehr kleine Teilstufe gerechnet — "Teilhash" zählt ausschließlich
Dateien, die eine Byte-Größe mit mindestens einer anderen Datei teilen (hier 15 von 127.000),
nicht den gesamten Scan. Direkt danach folgen "Vollhash" (echter Bytevergleich, viel teurer
pro Datei), "Gruppierung", "Technische Metadaten" (ffprobe/Pillow über *alle* Dateien — bei
dieser Datenmenge vermutlich der eigentliche Zeitfresser) und "Namensabgleich" — keine davon
in der "3 Min."-Angabe enthalten. Das ist kein Rechenfehler, sondern ein reines
Anzeige-/Kommunikationsproblem: "X Min. verbleibend" wurde ohne Einschränkung dargestellt und
liest sich wie die Restzeit des *gesamten* Scans.

- `frontend/src/pages/ScansPage.tsx`: Label umformuliert zu "… für diese Teilstufe" statt
  nur "… verbleibend"; neue, rein informative Zeile "Danach folgen noch: …" mit den laut
  Profil (`PROFILE_STAGE_ORDER`, aus `backend/app/scanner.py run_job_sync` abgeleitet) noch
  ausstehenden Stufen, solange nach der aktuellen Stufe noch etwas außer "Abschluss" kommt.
  Kein Versuch einer Gesamt-Scan-ETA (laut AGENTS.md "keine Vortäuschung" bewusst weiterhin
  unterlassen — bei so unterschiedlichen Datei-/Stufenkosten wäre eine einzelne Zahl über den
  ganzen Job selbst irreführend).

### Entwicklungsprotokoll (Fortsetzung 20)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 29.12.2026 | Fix: Restzeit-Label in `ScansPage.tsx` klargestellt ("… für diese Teilstufe") + neue Zeile "Danach folgen noch: …" mit den laut Scanprofil noch ausstehenden Stufen | tsc+Build grün; Browser-Verifikation im Scratch-Server mit händisch eingefügtem `jobs`-Datensatz (Stufe "hash": zeigt Hinweis mit den drei Folgestufen; Stufe "name_match": Hinweis korrekt ausgeblendet, da danach nur noch "Abschluss" kommt) | Keine automatisierte Gesamt-Scan-Restzeit — weiterhin bewusst nicht umgesetzt; auf dem echten Server mit den ~127.000 Dateien noch nicht erneut live beobachtet |

## Gesamtstatus-Leiste + Lebenszeichen für laufende Scans (29.12.2026, Nutzerrückmeldung "keine Ahnung ob der hängt")

Anlass: direkte Folgerückmeldung zur vorigen Änderung — die Teilstufen-Klarstellung half zwar
beim Verständnis, aber der Nutzer wollte ausdrücklich einen Balken, der den **Gesamtstatus**
des ganzen Jobs zeigt, nicht nur eine einzelne Teilstufe, plus ein Mittel zu erkennen, ob ein
Job wirklich hängt oder nur gerade an einer großen Einzeldatei arbeitet.

Bewusst **keine** erfundene Gesamt-Prozentzahl (AGENTS.md "keine Vortäuschung" — die Stufen
eines Jobs haben völlig unterschiedliche, vorab nicht bekannte Kosten; eine gewichtete
Gesamtzahl wäre Rätselraten). Stattdessen:

- `frontend/src/pages/ScansPage.tsx`: neue `OverallStageBar` — eine Kachel pro echter Stufe des
  gewählten Profils (`PROFILE_STAGE_ORDER`, ohne "Abschluss"): bereits durchlaufene Stufen voll
  gefüllt, die laufende Stufe zeigt ihren eigenen echten %-Anteil, falls bekannt (wiederverwendet
  `stageProgress`), sonst eine pulsierende Markierung ("läuft, aber ohne messbaren Anteil" —
  z. B. Inventar/Gruppierung/Namensabgleich), kommende Stufen bleiben leer. Dazu "Stufe N von M"
  als Text. Die bisherige Teilstufen-Zeile (%/ETA) bleibt als zweite, sekundäre Zeile erhalten.
- Neu: "zuletzt aktiv vor Xs/Min." aus dem bereits vorhandenen, bisher im Frontend ungenutzten
  `Job.heartbeat_at` — beantwortet direkt "hängt der jetzt?". Tooltip weist darauf hin, dass eine
  sehr große Einzeldatei bei Vollhash (liest die komplette Datei) länger ohne neue Meldung
  bleiben kann, ohne dass der Job hängt (`CooperativeChecker.tick()` meldet sich nur zwischen
  Dateien, nicht während einer einzelnen langen Leseoperation).
- `frontend/src/styles/global.css`: neue `.stage-track`/`.stage-segment`-Klassen plus
  `@keyframes stage-segment-pulse` für den unbestimmten Zustand.

### Entwicklungsprotokoll (Fortsetzung 21)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 29.12.2026 | Neue `OverallStageBar` (Gesamtstatus über alle Stufen eines Scanprofils, ohne erfundene Gesamt-%) + "zuletzt aktiv vor …" aus `heartbeat_at` in `ScansPage.tsx`/`global.css` | tsc+Build grün; Browser-Verifikation im Scratch-Server mit händisch eingefügten `jobs`-Datensätzen: Stufe "hash" (2 von 5 Kacheln gefüllt, 100 % Teilstufe, "zuletzt aktiv vor 3 Min." bei künstlich alter Heartbeat korrekt angezeigt) und Stufe "match" ohne bekannte Gesamtzahl (3 von 5 Kacheln, pulsierende Markierung statt Zahl, Teilstufen-Zeile korrekt ausgeblendet, "zuletzt aktiv vor 2s" bei frischer Heartbeat) | Auf dem echten Server mit dem ~127.000-Dateien-Scan noch nicht live gegengeprüft; kein konfigurierbarer Schwellwert, ab wann "zuletzt aktiv" als Warnung statt neutral angezeigt wird (bewusst zurückhaltend formuliert, da große Einzeldateien das legitim erklären) |

## Vollaudit vor Produktions-Update (29.–30.12.2026, Nutzerwunsch "kleinstes Detail")

Anlass: Nutzer wollte vor dem nächsten echten Server-Update das gesamte Tool nochmal
durchgeprüft haben, nicht nur die zuletzt geänderten Stellen. Ergebnisse, der Reihe nach:

**1. Echter Bug, bisher fälschlich als "bekannter Flake" abgetan:** `test_scheduler_triggers_
due_schedule_and_skips_disabled_root` schlug erneut fehl (zuvor in mehreren früheren
Testläufen dieser Session als "vorbestehender, unabhängiger Flake" durchgewunken). Ursache in
`backend/app/scheduler.py::check_and_trigger_schedules`: `now_berlin`/`today_key` (für den
Duplikat-Check "heute schon ausgelöst?") stammten aus dem übergebenen `now`-Parameter, aber
`schedule.last_triggered_at` wurde an drei Stellen separat mit der **echten** Systemzeit
(`datetime.now(timezone.utc)`) gestempelt statt mit demselben `now`. Das fiel in Tests mit
fest verdrahtetem historischem `now` erst auf, sobald die echte Kalenderzeit (30.12.2026) über
das Testdatum (28.12.2026) hinauslief — also kein Flake, sondern ein Zeitinkonsistenz-Bug, der
Monate unbemerkt bleiben konnte. Fix: ein einziges `effective_now` am Funktionsanfang, davon
sowohl `now_berlin` als auch das bisher separate `now_utc` abgeleitet. `pytest -q` danach wieder
vollständig grün (202 passed statt zuvor 201 passed + 1 failed).
**Lehre:** ein wiederholt beobachteter "bekannter, unabhängiger Flake" verdient bei einer
gezielten Vollprüfung eine erneute, skeptische Untersuchung statt erneuter Abhakung.

**2. Lückenhafte Fehlertoleranz in der Quarantänefunktion:** `execute_quarantine_move`
(`backend/app/cleanup.py`) committete bisher erst **nach der gesamten Schleife** über alle zu
verschiebenden Dateien einer Gruppe. Da `shutil.move()` pro Datei aber bereits vorher real
ausgeführt wird, hätte ein Absturz mitten in der Schleife eine Datei zurückgelassen, die
physisch bereits verschoben, aber in der DB noch als "aktiv" am alten Pfad geführt wurde — ganz
ohne `QuarantineEntry` oder Audit-Log-Eintrag, also spurlos "verschwunden". Fix: `db.commit()`
jetzt direkt nach jeder einzelnen Datei, nicht erst am Ende. Bestehende und neue Tests weiterhin
grün (`pytest tests/test_cleanup.py tests/test_api_cleanup.py`, volle Suite).

**3. Docker-Build/Startprobe nie automatisiert, obwohl von AGENTS.md Abschnitt 4 verlangt:**
`.github/workflows/docker-publish.yml` baute und veröffentlichte das Image bisher ohne jede
Startprobe — ein Image, das baut, aber nicht hochkommt, wäre unbemerkt veröffentlicht worden.
Auf diesem Entwicklungsrechner ist kein lokales Docker verfügbar, daher Fix direkt in der
CI-Pipeline: neuer Zwischenschritt baut das Image lokal im Runner (`load: true`, noch nicht
`push`), startet testweise einen Container ohne echte Mounts, wartet auf den im Dockerfile
bereits definierten `HEALTHCHECK` (`/api/v1/health`, kein Login nötig) und bricht bei
Fehlschlag **vor** dem eigentlichen Push-Schritt ab. Der Push selbst verschiebt sich dadurch
auf einen eigenen, letzten Schritt. YAML-Syntax lokal mit `python -c "import yaml; ..."`
geprüft; der echte Durchlauf zeigt sich erst beim nächsten Push nach `main` (siehe CI-Lauf).

**4. Drei kleinere Ehrlichkeits-/Vollständigkeitslücken im Frontend, beim Cross-Check aller
drei Session-Änderungen gefunden:**
   - `File.state` kennt serverseitig seit der Quarantänefunktion den Wert `"quarantined"`
     (Migration `b2d4e6f8a1c3`), aber `frontend/src/api/types.ts` listete ihn nicht im
     TypeScript-Uniontyp, und der Zustand-Filter auf der Dateien-Seite bot keine Option dafür —
     eine quarantänierte Datei war über die Filter nicht gezielt auffindbar (die Badge-Anzeige
     selbst war bereits korrekt). Beide Stellen ergänzt, im Scratch-Server mit echter
     Quarantäne-Vorschau gegengeprüft (neue Option "In Quarantäne" erscheint).
   - `QuarantineAction` (`MatchesPage.tsx`) behielt eine einmal geladene Vorschau/ein Ergebnis
     im lokalen State, auch wenn sich die zugrunde liegende Review (Behaltensauswahl) danach
     änderte — die angezeigte Vorschau hätte dann nicht mehr zu dem gepasst, was ein Klick auf
     "Jetzt verschieben" tatsächlich träfe (der Server wertet beim Ausführen zwar immer den
     aktuellen Stand aus, aber die Anzeige darf nicht veraltet wirken). Fix: `useEffect` setzt
     Vorschau/Ergebnis zurück, sobald sich `review.updated_at` ändert.
   - Der statische Instanz-Hinweistext auf der Einstellungen-Seite behauptete unbedingt "keine
     ... Verschiebung" — seit der Quarantäne-Ausnahme nicht mehr uneingeschränkt wahr, sobald
     ein Server-Betreiber sie aktiviert hat (AGENTS.md: keine Vortäuschung). Fix: ein zweiter
     Satz erscheint nur, wenn `/cleanup/status` `enabled: true` meldet, und nennt die Ausnahme
     korrekt (einzeln, nie automatisch, nie löschend).
   - Alle drei Fixes: `tsc --noEmit` + `npm run build` grün.

**5. Vollständiger Live-Smoke-Test** in einem frischen Scratch-Server (neuer Admin, neue Root,
echter `exact`-Scan, echte Exakt-Duplikat-Gruppe): alle sechs Seiten (Übersicht, Scans,
Dateien, Treffer, Berichte, Einstellungen) einzeln im Browser geöffnet und auf Fehler/leere
Zustände geprüft — keine weiteren Befunde. Review gespeichert, Quarantäne-Vorschau real
abgerufen (zeigte echten Zielpfad), Bestätigungsdialog mit korrektem Inhalt ausgelöst (Ausführen
selbst in dieser Browser-Umgebung nicht möglich, da native `confirm()`-Dialoge hier unterdrückt
werden — der eigentliche Verschiebe-Pfad ist bereits durch die Backend-Testsuite abgedeckt).
Scratch-Umgebung danach vollständig aufgeräumt (Tab, Server, Vite-Config, `launch.json`-Eintrag,
Datenverzeichnis).

**6. `mypy` geprüft, bewusst nicht in den Workflow aufgenommen:** `mypy==1.14.0` ist als
Dev-Abhängigkeit in `pyproject.toml` gelistet, aber nirgends in `PROJEKTSTATUS.md`, `AGENTS.md`
oder den Roadmap-Dokumenten als Teil des Prüfschritts erwähnt — "Typprüfung" in AGENTS.md
Abschnitt 4 bezieht sich in der gelebten Praxis auf `tsc` im Frontend. Ein Testlauf
(`mypy app`) findet 29 vorbestehende Fehler, verteilt über 9 Dateien, keiner davon in den
dieser Session geänderten Dateien (betrifft u. a. `metadata_extractor.py`, `quality_rules.py`,
`scanner.py`s Fingerprint-Matching, `comparisons.py`) — bestehende, nicht durch diese Session
verursachte technische Schuld. Keine blinde Sammelkorrektur vorgenommen (unverhältnismäßig
riskant ohne vertieften Kontext zu jedem betroffenen Modul); als offener Punkt dokumentiert.

### Entwicklungsprotokoll (Fortsetzung 22)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Vollaudit vor Produktions-Update: echter Scheduler-Zeitbug (nicht der vermutete Flake) behoben, Quarantäne-Commit pro Datei statt am Schleifenende, CI bekommt echte Docker-Startprobe vor dem Push, drei Frontend-Lücken (Zustand-Filter `quarantined`, veraltete Quarantäne-Vorschau, Instanz-Hinweistext) behoben | Volle Backend-Suite 202 passed/4 skipped, ruff clean, tsc+Build clean, Live-Smoke-Test aller 6 Seiten in frischem Scratch-Server | CI-Lauf mit der neuen Docker-Startprobe noch nicht beobachtet (erst beim nächsten Push nach `main`); 29 vorbestehende, nicht session-bezogene mypy-Befunde bewusst nicht behoben; `quarantine_entries` hat keine Indizes auf den drei FK-Spalten (unkritisch bei der erwarteten kleinen Zeilenzahl, aber nicht geprüft unter Last) |

## mypy-Befunde behoben, Typprüfung fest im Arbeitsablauf (30.12.2026, Nutzerwunsch "mypy zuerst")

Direkte Fortsetzung des Vollaudits: alle 29 vorbestehenden `mypy`-Befunde beseitigt, nicht nur
pauschal unterdrückt. Stub-Pakete `types-PyYAML`/`types-passlib` ergänzt (behebt zwei
Import-Fehler ohne Codeänderung). Je Datei:

- `config.py`: defensiver `yaml = None`-Fallback bei fehlendem PyYAML bekommt einen gezielten
  `# type: ignore[assignment]` (Import ist Pflichtabhängigkeit, der Fallback bleibt als
  Verteidigung gegen eine kaputte Installation bestehen).
- `serializers.py`: `file_to_out`s Sentinel-Default-Pattern (`media: Media | None | object`)
  wird jetzt vor der Verwendung sauber auf `Media | None` verengt (`resolved_media`), statt sich
  implizit auf eine vom Typchecker nicht nachvollziehbare Erzählung zu verlassen.
- `routers/exports.py`: eine komplette Funktion `_rows` war **zweimal** buchstabengleich
  definiert (Zeile 30 und 116) — die erste Fassung war seit jeher toter, nie erreichter Code
  (Python behält nur die letzte Definition). Entfernt, Verhalten unverändert.
- `routers/comparisons.py`: eine Schleifenvariable `m` wurde für zwei verschiedene Typen
  wiederverwendet (`MatchRecord` aus der äußeren Schleife, `MatchRecord | None` aus einem
  `dict.get()` danach) — auf `matched` umbenannt.
- `quality_rules.py`: `_common_kind` nutzt jetzt `cast(Kind, ...)` statt eines zu pauschalen
  `# type: ignore`; `evaluate_profile` kehrt bei fehlendem gemeinsamen Medientyp früh zurück,
  statt mit einem potenziell `None`-wertigen Schlüssel weiterzurechnen (Ergebnis identisch,
  vorher ergab sich für diesen Fall ohnehin eine leere Kriterienliste).
- `thumbnails.py` + `metadata_extractor.py`: `ImageOps.exif_transpose()` kann laut Stub `None`
  liefern (in der Praxis nur bei `in_place=True`, was hier nie gesetzt wird) — Rückfall auf das
  Ausgangsbild ergänzt, falls doch. `metadata_extractor.py` zusätzlich: fünf Stellen, an denen ein
  `dict.get(...)`-Ergebnis zweimal ausgewertet wurde (einmal in `isinstance()`, einmal als Wert)
  verengten den Typ nicht wie beabsichtigt — jetzt über eine Zwischenvariable sauber verengt;
  `_int_or_none` nimmt jetzt bewusst `Any` statt `object` entgegen (seine ganze Aufgabe ist die
  sichere Konvertierung beliebiger, nicht vertrauenswürdiger ffprobe-Werte).
- `scanner.py` (Fingerprint-Matching, Bild/Video/Audio): eine einzige Variable `result` wurde
  nacheinander mit drei unvereinbaren Typen belegt (`ImageMatchResult`/`VideoMatchResult`/
  `AudioMatchResult`) — zur Laufzeit unproblematisch (sequenzielle Blöcke), aber dadurch verdeckte
  der Typchecker einen echten Tippfehler: `result.conflicts` im Audio-Block griff nur zufällig,
  weil zur Laufzeit dort tatsächlich ein `AudioMatchResult` vorlag; `ImageMatchResult` und
  `VideoMatchResult` haben dieses Feld gar nicht. Auf drei eigene Namen aufgeteilt
  (`image_result`/`video_result`/`audio_result`). Dazu mehrere Stellen, an denen die Spalten
  `phash_hex`/`chroma_raw_json`/`chroma_duration_s` (alle nullable) bereits vorher gefiltert, aber
  nach Zwischenspeicherung in Dicts/Listen nicht mehr als garantiert nicht-`None` erkennbar
  waren — mit `assert`/`cast` an der jeweiligen Verwendungsstelle explizit gemacht.
- `pyproject.toml`: neue `[tool.mypy]`-Sektion (bisher keine vorhanden), `AGENTS.md` Abschnitt 4
  nennt jetzt ausdrücklich `mypy app` (Backend) neben `tsc --noEmit` (Frontend) als Typprüfung,
  damit das nicht wieder unbemerkt zu Schulden wird wie bei diesem Audit festgestellt.

**Keine Verhaltensänderung in allen Fällen** — volle Backend-Suite weiterhin 202 passed/4 skipped,
`ruff check` weiterhin clean, `mypy app` jetzt `Success: no issues found in 44 source files`.

### Entwicklungsprotokoll (Fortsetzung 23)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Alle 29 vorbestehenden mypy-Befunde behoben (Stub-Pakete, Sentinel-Verengung, toter Code in `exports.py` entfernt, Variablen-Wiederverwendung in `scanner.py` aufgelöst, nullable DB-Spalten an der Verwendungsstelle explizit verengt); `mypy app` jetzt fester Teil von AGENTS.md Abschnitt 4 | `mypy app` clean (0 Befunde), volle Backend-Suite weiterhin 202 passed/4 skipped, ruff clean | Kein neuer offener Punkt — die vorher dokumentierte mypy-Schuld ist abgearbeitet |

## "Erneut starten" für unterbrochene/fehlgeschlagene Jobs (30.12.2026, Nutzerrückmeldung "keine Fortsetzen-Taste")

Anlass: Nutzer hatte nach einem Server-Neustart mitten im Scan (echter ~127.000-Dateien-Scan,
durch das Update unterbrochen) im Jobverlauf keine Möglichkeit, weiterzumachen — nur Status
"Unterbrochen" ohne jede Aktion in der Spalte. Ein echtes "Fortsetzen" des exakt selben,
unterbrochenen Jobs ist technisch nicht möglich (der Worker-Prozess/-Thread ist mit dem
Container-Neustart weg, siehe `recover_interrupted_jobs()`), aber ein **neuer** Scan mit
denselben Parametern ist dank der bereits bestehenden Idempotenz (siehe Hash-/Metadaten-Stufen)
genauso gut: bereits verarbeitete Dateien werden in den Hash-/Metadaten-/Namensabgleich-Stufen
übersprungen, nicht erneut gelesen.

**Korrektur (30.12.2026, nach echtem Test durch den Nutzer):** Die erste Formulierung oben
("bereits verarbeitete Dateien werden übersprungen") war unvollständig und hat beim Nutzer den
Eindruck erweckt, der komplette Scan würde quasi sofort fertig sein. Tatsächlich übersprungen
wird nur das teure Pro-Datei-Lesen in den Stufen Hashing (`_hash_candidates`, Filter
`partial_hash IS NULL`/`full_hash IS NULL`), Technische Metadaten (`_extract_metadata`, Filter
auf `stat_signature`+Algorithmus-Version) und Namensabgleich (`_match_names`, Filter auf
`match_input_signature`) — geprüft durch Lesen des jeweiligen SQL-Filters in `scanner.py`. Die
**Discover-Stufe** (`_discover_root`) dagegen durchläuft bei jedem Lauf, auch beim "Erneut
starten", immer wieder den kompletten Verzeichnisbaum und ruft für jede einzelne Datei `stat()`
auf, ohne jede Abkürzung — bei ~127.000 Dateien ist das allein schon ein voller Durchlauf, der je
nach Storage-Geschwindigkeit lange dauern kann, bevor die eigentlich schnellen Stufen überhaupt
beginnen. Der Button startet also **keinen** Job, der sofort durchläuft, sondern einen, der die
Dateiliste komplett neu aufbaut und erst danach von der Idempotenz der teuren Stufen profitiert.
Tooltip entsprechend korrigiert.

- `frontend/src/pages/ScansPage.tsx`: neuer Button "Erneut starten" für Jobs in den Zuständen
  `interrupted`, `failed`, `completed_with_errors`, `canceled` — liest `job.profile`,
  `job.roots[].root_id` und `job.filters` (alles bereits über `JobOut`/`GET /jobs` verfügbar)
  und ruft damit denselben `POST /jobs`-Endpunkt auf, den auch das normale "Scan starten"-Formular
  nutzt. Tooltip erklärt (korrigierte Fassung), dass die Dateiliste komplett neu erfasst wird und
  erst danach Hashing/Metadaten/Namensabgleich für unverändert erfasste Dateien übersprungen
  werden. Eigene Fehleranzeige, falls die ursprüngliche(n) Root(s) inzwischen entfernt wurden
  (dann `job.roots` leer — vorab geprüft, kein Server-Roundtrip mit leerer Root-Liste) oder
  deaktiviert sind (Server liefert in dem Fall bereits eine klare 409-Meldung).
- Keine Backend-Änderung nötig — alle benötigten Daten waren bereits über die bestehende API
  erreichbar, nur im Frontend bisher nicht zu einem Button zusammengeführt.
- Verifiziert in frischem Scratch-Server (`mdi_e18`): synthetischer `interrupted`-Job-Datensatz
  (126688 entdeckt, Stufe "Gruppierung", passend zum vom Nutzer gezeigten Screenshot) direkt per
  SQLite eingefügt, Button erscheint, Klick startet sofort einen neuen, erfolgreich
  durchlaufenden Job mit identischer Root/Profil — der unterbrochene Job bleibt unverändert in
  der Historie stehen (kein Datenverlust, rein additiv). tsc+Build clean.

### Entwicklungsprotokoll (Fortsetzung 24)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Neuer Button "Erneut starten" im Jobverlauf für `interrupted`/`failed`/`completed_with_errors`/`canceled`-Jobs — startet einen neuen Scan mit denselben Wurzeln/Profil/Filtern, keine Backend-Änderung nötig; Tooltip nach echtem Nutzertest korrigiert (Discover läuft immer komplett neu, nur Hash/Metadaten/Namensabgleich sind idempotent) | tsc+Build clean, Browser-Verifikation im Scratch-Server mit synthetischem `interrupted`-Job (passend zum Nutzer-Screenshot): Button erscheint, neuer Job startet und läuft erfolgreich durch | Kein echtes "Fortsetzen" des exakt selben Jobs (technisch nicht möglich nach Prozess-Neustart); Discover-Stufe (Verzeichnisbaum + stat() je Datei) ist NICHT idempotent und läuft bei ~127.000 Dateien jedes Mal komplett neu — das ist der tatsächliche Grund für "startet alles von vorne" aus Nutzersicht, nicht ein Bug in den Hash-/Metadaten-Stufen |

## Discover-Stufe beschleunigt: Commit pro Verzeichnis statt pro Datei (30.12.2026)

Anlass: Nutzer hat "Erneut starten" auf dem echten Server getestet — der neue Job lief "von
vorne", nicht annähernd sofort durch, obwohl Hashing/Metadaten laut Code eigentlich idempotent
sind. Nach Prüfung von `scanner.py`: `_discover_root` committete bisher **nach jeder einzelnen
Datei** (`with session_local() as db: ...; db.commit()` innerhalb der Pro-Datei-Schleife). Bei
SQLite im WAL-Modus kostet jeder Commit einen Flush — bei ~127.000 Dateien potenziell der
Löwenanteil der gesamten Laufzeit der Discover-Stufe, unabhängig vom eigentlichen `stat()`.

Fix: Dateien werden jetzt gesammelt und in Chargen zu 500 committet (`DISCOVER_COMMIT_BATCH`),
zusätzlich spätestens am Ende jedes Verzeichnisses geflusht. **Wichtiger Stolperstein dabei, der
im ersten Anlauf übersehen und erst beim Testen gefunden wurde:** `checker.tick()` (Pause/Abbruch-
Prüfung + Heartbeat) schreibt alle `CHECK_INTERVAL_FILES` (=25) Dateien über eine **eigene**
DB-Verbindung. Hätte die Discover-Charge währenddessen eine offene, nicht committete Transaktion,
würde SQLite (nur ein Schreiber gleichzeitig) `checker.tick()` bis `busy_timeout` (30 s) blockieren
— und zwar **ohne Ausweg**, weil derselbe Thread, der in `checker.tick()` wartet, auch derjenige
ist, der die eigene Transaktion erst noch committen müsste (echtes Selbst-Deadlock, kein bloßes
Warten). Deshalb jetzt striktes "Sammeln ohne offene DB-Session, dann kurzer Flush": pro Datei
wird während des Sammelns NICHT auf die DB zugegriffen, `checker.tick()` läuft also nie während
eine Discover-Transaktion offen ist.

- `backend/app/scanner.py`: `_discover_root` sammelt `(rel_path, stat, extension, media_type)`-
  Tupel in einer Liste, flusht alle 500 Dateien sowie am Ende jedes Verzeichnisses über eine
  neue, kurzlebige Session (`_flush_discover_batch`). Keine Änderung an der eigentlichen Logik
  (neue Datei anlegen / `last_seen_at` aktualisieren / `stat_signature`-Änderung erkennt und
  Hash-Felder zurücksetzt) — nur die Commit-Granularität.
- Verifiziert direkt über `run_job_sync` (ohne Browser, schneller und präziser für dieses
  spezielle Timing-/Nebenläufigkeitsproblem) gegen einen Scratch-Baum mit 1635 Dateien über 6
  Verzeichnissen (5/10/20/100/300/1200 Dateien, das große Verzeichnis durchläuft bewusst 3
  Flush-Chargen und >48 `checker.tick()`-Heartbeats während offener Sammelphase):
  - Erster Lauf (`inventory`): 1635/1635 entdeckt, `completed`, kein Hang, kein
    `database is locked`.
  - Zweiter Lauf unverändert (`exact`, inkl. Hashing): 15,5 s → 1,2 s beim direkt folgenden
    dritten, unveränderten Lauf (`processed: 0` im Hash-Schritt — Idempotenz unangetastet).
  - Eine einzelne bereits gehashte Datei inhaltlich geändert, neuer Lauf: `processed: 1` im
    Hash-Schritt (genau die geänderte Datei neu gehasht, alle anderen weiterhin übersprungen).
  - Commit-Anzahl der Discover-Stufe in diesem Testbaum: 8 (6 Verzeichnisse + 2 zusätzliche
    Chargen im 1200er-Verzeichnis) statt vorher 1635 — ca. 200-fache Reduktion; auf schnellem
    lokalem NTFS kein messbarer Laufzeitunterschied (das `stat()` selbst dominiert dort), auf
    langsamerem Storage (Unraid-Array, Netzwerk) sollte der Effekt deutlich stärker sein, da dort
    der Commit-Flush pro Datei stärker ins Gewicht fällt.
  - Volle Backend-Suite (202 passed/4 skipped), `mypy app` (0 Befunde), `ruff check` (clean)
    nach dem Fix erneut grün.
- Discover selbst bleibt bewusst NICHT idempotent (jede Datei wird weiterhin bei jedem Lauf
  erneut `stat()`-et, siehe Eintrag oben) — das ist unverändert nötig, um Inhaltsänderungen bei
  gleichem Dateinamen zu erkennen. Dieser Fix beschleunigt nur den DB-Overhead der Stufe, nicht
  die Zahl der `stat()`-Aufrufe selbst.

### Entwicklungsprotokoll (Fortsetzung 25)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Discover-Stufe: Commit-Granularität von "pro Datei" auf "pro Charge (500) / pro Verzeichnis" geändert — reduziert SQLite-Commit-Overhead bei sehr großen Bibliotheken drastisch; dabei ein echtes Selbst-Deadlock-Risiko mit dem Heartbeat-Mechanismus (`checker.tick()`, eigene DB-Verbindung) erkannt und durch striktes "erst sammeln, dann kurz flushen ohne offene Session während tick()" vermieden | Direkter `run_job_sync`-Test mit 1635 Dateien über 6 Verzeichnisse (bis 1200 Dateien/Verzeichnis, >48 Heartbeats während Sammelphase): kein Hang, korrekte Idempotenz bei Hash/Metadaten weiterhin bestätigt (Change-Erkennung: genau 1 von 1634 Dateien neu gehasht nach gezielter Änderung); volle Suite 202/4, mypy clean, ruff clean | Kein Lasttest auf echter Unraid-/Netzwerk-Storage möglich (lokales NTFS zu schnell, um den Commit-Flush-Effekt in der Laufzeit sichtbar zu machen) — tatsächlicher Geschwindigkeitsgewinn beim Nutzer auf dem echten ~127.000-Dateien-Scan noch nicht gegengeprüft |
| 30.12.2026 | Offenen Punkt aus dem Vollaudit (Fortsetzung 22, Punkt 6 der Liste) nachgeholt: `quarantine_entries` hatte keine Indizes auf `file_id`/`root_id`/`group_id`, obwohl alle drei `ondelete="CASCADE"` tragen — dieselbe Fehlerklasse, die beim Root-Löschen in einer großen Bibliothek bereits einmal zum Hänger führte (siehe `e091a69b5777`). Migration `c3d4e5f6a7b8` ergänzt die drei Indizes, `models.py`/`QuarantineEntry.__table_args__` entsprechend | Alembic upgrade+downgrade+upgrade in frischem Scratch-DB gegengeprüft (Indizes werden real angelegt), volle Suite 202/4, mypy clean, ruff clean | Kein Lasttest mit vielen `quarantine_entries`-Zeilen und kaskadierendem Löschen (bei der heute erwarteten kleinen Zeilenzahl unkritisch, aber nicht unter Last geprüft) |

## Sieben Erweiterungen, Punkt 1+2: Prozent-Match (Fingerprints) + Vergleichsbild-Popup (30.12.2026, Nutzerwunsch)

Nutzer wollte zusätzlich den bisher nur als Rohwert versteckten Fingerprint-Ähnlichkeitsscore als
`%`-Spalte sehen (der Namensabgleich-Score war das schon) und ein Großbild/Side-by-side-Popup für
die Vergleichsmatrix (bisher nur 220×220-Inline-Thumbnail ohne Klickverhalten).

**Punkt 1 (reines Frontend):** `MatchesPage.tsx`, `FingerprintCandidatesCard`: neue Spalte
"Ähnlichkeit" extrahiert den `evidence`-Eintrag, dessen `type` auf `_similarity` endet
(`phash_similarity` bei Bild/Video, `chromaprint_similarity` bei Audio — beide bereits 0–100 in
`fingerprint_matcher.py`), und zeigt ihn als `${value} %`; die restlichen Belege (Frame-Anzahl,
Konflikte) bleiben in der "Belege"-Spalte. `colSpan` der Review-Zeile von 5 auf 6 angepasst.

**Punkt 2:** `GET /files/{id}/thumbnail` bekommt einen optionalen `size`-Query-Parameter
(`thumb`[Default, 480px] | `large`[1600px, neue Konstante `THUMBNAIL_LARGE_DIM`] — weiterhin
serverseitig gedeckelt, gleicher Decompression-Bomb-Schutz, nie das unbegrenzte Original).
`CompareMatrix.tsx`: `ThumbnailCell` klickbar, öffnet ein neues `ImageFocusOverlay` mit dem
`size=large`-Bild; bei genau 2 Dateien in der Matrix zusätzlicher Umschalter "Nebeneinander", der
beide Großbilder side-by-side zeigt.

**Tests:** `test_thumbnails.py` (neuer Unit-Test: `large`-Dim liefert größeres Bild als
Default-Dim), `test_api_files.py` (neue Tests: `size=large` liefert größeres Bild als `size=thumb`
über echten 2000×1000-Testupload; ungültiger `size`-Wert → `422`) — volle Suite weiterhin grün.
`tsc --noEmit` + `npm run build` clean. Browser-E2E in frischem Scratch-Server (`mdi_e20`, echter
`exact`-Scan mit zwei identischen 2000×1000-JPEGs → echte Exakt-Duplikatgruppe): Klick auf
Thumbnail öffnet Großbild-Overlay, "Nebeneinander" zeigt beide Bilder nebeneinander (horizontal
scrollbar) — beides visuell bestätigt. Kleine, unkritische UX-Nuance: ein einzelnes Escape schließt
sowohl das Bild-Overlay als auch die darunterliegende Vergleichsmatrix gleichzeitig (beide
Komponenten lauschen unabhängig auf Escape) statt nacheinander — kein Funktionsfehler, bewusst
nicht behoben, da beide Dialoge ohnehin schließbar bleiben.

### Entwicklungsprotokoll (Fortsetzung 26)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 1+2: Fingerprint-Score als `%`-Spalte, Vergleichsbild-Popup (Großbild + Side-by-side) über neuen `size`-Parameter auf `/files/{id}/thumbnail` | pytest (neue Thumbnail-/Files-Tests grün), tsc+Build clean, Browser-E2E in `mdi_e20` mit echter Duplikatgruppe (Großbild + Nebeneinander visuell bestätigt) | Escape schließt beide Overlays gleichzeitig statt nacheinander (kosmetisch); Punkte 3–7 der Liste noch offen |

## Sieben Erweiterungen, Punkt 3: Ordner-/Dateitypen-Erkennung (30.12.2026, Nutzerwunsch)

Zwei Teile wie vom Nutzer per Rückfrage bestätigt ("Beides"):

- `media_type.py`: `VIDEO_EXT`/`IMAGE_EXT`/`AUDIO_EXT` um gängige, bisher fehlende Endungen
  erweitert (`3gp`, `mts`, `m2v`, `vob`, `ogv` bei Video; `cr3`, `arw`, `dng`, `orf`, `rw2`,
  `avif`, `jxl` bei Bild; `aiff`, `aif`, `dsf`, `mka` bei Audio). Reine Datenerweiterung, wirkt
  erst bei der nächsten Discover-Erfassung der jeweiligen Datei (wie bei jeder
  Endungslisten-Änderung).
- Neuer, rein lesender Endpunkt `GET /api/v1/roots/{id}/content-type-hint`
  (`routers/roots.py`): aggregiert `File.media_type` für aktive Dateien dieses Roots,
  liefert `{dominant, counts, sample_size}` (`dominant` ist `null` ohne Dateien, `"mixed"` ohne
  klare Mehrheit). Keine Migration — reine Aggregation zur Anzeigezeit, kein Einfluss auf
  Scan-/Review-Logik. Frontend (`ScansPage.tsx`, `RootsTable`): neue `ContentTypeHintBadge`
  zeigt unterhalb des Root-Labels einen Hinweistext ("überwiegend Bild-Dateien erkannt"), nur
  wenn mindestens eine Datei indexiert ist — reiner Hinweis, keine Automatik.

**Tests:** `backend/tests/test_media_type.py` (neu, Endungs-Klassifikation), `backend/tests/
test_api_root_content_type_hint.py` (neu, 5 Fälle: leerer Root, eindeutige Mehrheit, kein
Mehrheitstyp, inaktive Dateien zählen nicht, unbekannter Root → 404) — volle Suite 215/4 grün,
mypy/ruff clean. Browser-E2E in `mdi_e20` (echte Scan-Daten mit 2 Bilddateien): Badge
"überwiegend Bild-Dateien erkannt" korrekt sichtbar unter dem Root-Label.

### Entwicklungsprotokoll (Fortsetzung 27)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 3: mehr erkannte Dateiendungen + neuer Root-Inhaltstyp-Hinweis (`/roots/{id}/content-type-hint`, reine Aggregation, keine Migration) | pytest 215/4 skipped (10 neue Tests), mypy/ruff clean, tsc+Build clean, Browser-E2E in `mdi_e20` (Badge sichtbar) | Punkte 4–7 der Liste noch offen |

## Sieben Erweiterungen, Punkt 4: 3 weitere optionale Scan-Wurzel-Slots in der Unraid-Vorlage (30.12.2026, Nutzerwunsch)

Rein additive Ergänzung: `unraid-templates/media-duplicate-inspector.xml` hatte bisher
"Scan-Wurzel 2/3 (optional)" als leer vorausgefüllte Slots — jetzt zusätzlich "Scan-Wurzel 4/5/6
(optional)", identisches Muster (`Target="/scan/wurzelN"`, `Mode="ro"`, `Required="false"`,
`Display="advanced-hide"`). `unraid-templates/README.md` beschreibt weitere Freigaben bereits
generisch über Unraids eigenes "Add another Path" (nennt keine festen Slot-Nummern) — kein
Änderungsbedarf dort. Kein Code-/Backend-Risiko, keine Migration.

**Tests:** XML-Wohlgeformtheit lokal geprüft (`xml.dom.minidom`), 6 "Scan-Wurzel"-Slots gezählt.

### Entwicklungsprotokoll (Fortsetzung 28)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 4: Unraid-Vorlage um 3 weitere optionale Scan-Wurzel-Slots (4/5/6) ergänzt | XML-Wohlgeformtheit geprüft, reine Vorlagenänderung | Punkte 5–7 der Liste noch offen |

## Sieben Erweiterungen, Punkt 5: bereits erledigt (29.12.2026, diese Sitzung nur verifiziert)

Beim Umsetzen festgestellt: der "echte Gesamtfortschrittsbalken" war bereits am 29.12.2026 in
einer früheren Sitzung gebaut und live (siehe oben, Abschnitt "Gesamtstatus-Leiste + Lebenszeichen
für laufende Scans") — `OverallStageBar` + `PROFILE_STAGE_ORDER` in `ScansPage.tsx` zeigen pro
Profil eine Kachel je Stufe, "abgeschlossen" wird korrekt aus der Position von `job.stage` in der
festen, streng sequentiellen Stufenreihenfolge abgeleitet (kein Rückwärtslauf, keine übersprungenen
Stufen im Worker, siehe `run_job_sync`), ganz ohne erfundene Gesamt-Prozentzahl. Die Sieben-Punkte-
Planung hatte das beim Schreiben übersehen. Versuchsweise ein redundantes `completed_stages`-Feld
im Backend ergänzt, dann wieder verworfen, da ungenutzt (kein Konsument im Frontend, reine
Duplikation der bereits vorhandenen, korrekten Logik) — `scanner.py` ist dadurch unverändert
gegenüber dem letzten Commit.

### Entwicklungsprotokoll (Fortsetzung 29)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 5: als bereits erledigt erkannt (29.12.2026 Vorarbeit), keine Code-Änderung nötig | `git diff` bestätigt scanner.py unverändert | Punkte 6–7 der Liste noch offen |

## Sieben Erweiterungen, Punkt 6: GPU-Erkennung fürs Video-Fingerprinting (30.12.2026, Nutzerwunsch, Quadro P400)

Rein optionale Hardware-Beschleunigung der perzeptuellen Video-Analyse (Profil "fingerprint"),
generisch für beliebige Nvidia-/Intel-/AMD-Hardware, nie Pflicht, nie stillschweigend als aktiv
behauptet (AGENTS.md: keine Vortäuschung). Die App kann Hardware-Zugriff weder selbst anfordern
noch Treiber installieren — das bleibt host-seitige Docker-Konfiguration des Nutzers
(NVIDIA Container Toolkit bzw. `/dev/dri`-Mapping, siehe `examples/compose.example.yml`).

**Neues Modul `backend/app/gpu_accel.py`:** `detect_gpu_capability(mode)` prüft in drei Schritten
— (1) `ffmpeg -hwaccels` listet `cuda`/`vaapi`, (2) passendes Gerät ist durchgereicht
(`/dev/nvidia*` + lauffähiges `nvidia-smi` bzw. `/dev/dri/renderD*`), (3) ein echter, winziger
Testdecode (synthetisches 1-Frame-Testbild per ffmpeg-`lavfi` erzeugt, kein mitgeliefertes Sample
nötig, dann mit dem zu prüfenden `-hwaccel`-Flag wieder dekodiert) — erst wenn alle drei gelingen,
gilt die Methode als `available`. Schritt 3 deckt den in der Praxis häufigen Fall ab, dass
Gerätedateien zwar sichtbar sind, dem Container aber die passenden Treiberbibliotheken fehlen
(unvollständiges GPU-Passthrough). `MDI_GPU_ACCEL` (`auto` [Default] | `off` | `nvdec` | `vaapi`)
steuert das Verhalten; `off` überspringt jede Erkennung ganz ohne Subprozessaufruf.

**Scanner-Integration** (`app/scanner.py::_extract_fingerprints`): Erkennung läuft einmal pro
Stufenlauf (nicht pro Datei — der Testdecode kostet ~1s), das Ergebnis wird an
`extract_video_fingerprint(..., hwaccel=...)` durchgereicht. Schlägt die Hwaccel-Extraktion für
einen konkreten Frame fehl (Codec/Container von der GPU nicht unterstützt), versucht
`fingerprint_extractor.py` automatisch denselben Frame ohne `-hwaccel` erneut (Software-Fallback) —
nie als harten Scan-Fehler zählen, solange der Software-Pfad gelingt.

**Status sichtbar gemacht** (Ehrlichkeit, wie beim Quarantäne-Status): neuer Endpunkt
`GET /api/v1/settings/gpu-status` (`routers/settings.py`, für alle angemeldeten Rollen lesbar)
liefert `{accel_mode, available, method, detail}`. Einstellungen-Seite (`SettingsPage.tsx`, neue
`GpuStatusCard`) zeigt das als Klartext: "Keine GPU-Beschleunigung erkannt — reine
Software-Verarbeitung" bzw. "NVDEC (Nvidia)/VAAPI (Intel/AMD) erkannt und aktiv", nie
stillschweigend GPU-Nutzung behaupten, die nicht läuft.

**Docker/Compose:** `docker/Dockerfile` installiert `ffmpeg`/`ffprobe` nicht mehr aus Debians
`apt-get`-Paket (hat zwar VAAPI, aber kein NVDEC/CUDA — Debian baut ohne die unfreien
nv-codec-headers, für die Quadro P400 des Nutzers reicht das nicht), sondern lädt einen
gepinnten, per SHA256 geprüften Static-Build von FFmpeg-Builds/FFmpeg-Builds (vormals
BtbN/FFmpeg-Builds, stabiler `n9.1`-Versionstag, nicht der rollierende `latest`/`master`-Build) mit
NVDEC- UND VAAPI-Unterstützung herunter; eine Prüfsummen-Abweichung lässt den Image-Build
kontrolliert fehlschlagen. **Lizenzhinweis:** diese `-gpl`-Variante ist GPL+nonfree
(patentbehaftete Codecs, nicht-freie Bestandteile) statt des bisherigen schlanken Debian-Pakets —
bewusste, hier offen benannte Abweichung für Hardware-Decoding-Unterstützung.
`libchromaprint-tools` (fpcalc) bleibt unverändert aus Debian. `examples/compose.example.yml`
bekommt zwei auskommentierte, dokumentierte Blöcke (Nvidia über
`deploy.resources.reservations.devices`, Intel/AMD über `/dev/dri`-Mapping) sowie eine
auskommentierte `MDI_GPU_ACCEL`-Zeile; bestehendes Hardening (`cap_drop: ALL`,
`no-new-privileges`, `read_only: true`) bleibt unverändert, Geräte-Passthrough braucht keine
Zusatz-Capabilities. `docker/README.md` entsprechend aktualisiert (auch der veraltete Hinweis
"Docker-Build nie getestet" — die CI-Pipeline baut und startet den Container inzwischen bei jedem
Push wirklich, das war beim letzten Mal übersehen).

**Tests:** `backend/tests/test_gpu_accel.py` (neu, 7 Fälle: `off`-Modus ruft nie subprocess auf,
kein ffmpeg gefunden, ffmpeg ohne passende Hwaccel-Methode, Methode gelistet aber kein Gerät,
Gerät vorhanden aber Testdecode schlägt fehl, voller Erfolgspfad, echter ungemockter Aufruf auf
diesem GPU-losen Entwicklungsrechner — muss sauber `available=False` liefern); zwei neue Tests in
`test_fingerprint_extractor.py`/`test_scanner_fingerprint.py` (Software-Fallback bei
fehlgeschlagenem Hwaccel-Frame, Verdrahtungstest dass die erkannte Methode tatsächlich an
`extract_video_fingerprint` durchgereicht wird, Job mit `MDI_GPU_ACCEL=off` schließt normal ab).
Volle Suite 225/4 skipped grün, mypy/ruff clean, tsc+Build clean. Browser-E2E in `mdi_e20`:
GPU-Status-Karte zeigt korrekt "Inaktiv — Keine GPU-Beschleunigung erkannt" mit ehrlichem
Detailtext (kein ffmpeg auf diesem Windows-Entwicklungsrechner).

**Nebenbefund, sofort behoben:** `tests/conftest.py`'s `app_env`-Fixture rief
`Base.metadata.create_all()` auf, bevor `app.models` irgendwo importiert war — funktionierte nur,
weil die volle Testsuite vorher andere Dateien einsammelt, die `app.models` modulweit importieren.
Eine Testdatei mit ausschließlich funktionsinternen Modell-Imports schlug isoliert mit
"no such table" fehl (reproduziert beim gezielten Testen der neuen GPU-Tests). Fix: expliziter
`import app.models` in der Fixture vor `create_all`.

**Noch offen / vom Nutzer selbst zu verifizieren:** ein echter Geschwindigkeitsvergleich mit
laufender Nvidia-Hardware (Quadro P400) auf dem Server des Nutzers mit echten Daten — hier gibt es
keine Nvidia-GPU, daher wurde nur der korrekte, sichere Fallback verifiziert (`available=False`
ohne Exception). Kein Lasttest des neuen Dockerfile-Downloads unter echter Netzwerklast/Registry-
Rate-Limits geprüft.

### Entwicklungsprotokoll (Fortsetzung 30)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 6: GPU-Erkennung (NVDEC/VAAPI) fürs Video-Fingerprinting, Software-Fallback, Status-Endpunkt+UI, Dockerfile-ffmpeg-Austausch (GPL+nonfree, gepinnt+SHA256) | pytest 225/4 skipped (10 neue Tests), mypy/ruff clean, tsc+Build clean, Browser-E2E (Status-Karte), **echte CI-Startprobe (Docker-Build + Healthcheck) grün** | Echter GPU-Speedtest steht beim Nutzer aus; Punkt 7 der Liste noch offen |

## Sieben Erweiterungen, Punkt 7: abschließender Abgleich gegen Projektdateien (30.12.2026)

Gezielter Nachtrags-Audit (kein kompletter Neuabgleich wie am 28.12.2026, sondern Fokus auf das,
was in dieser Sieben-Punkte-Liste neu dazukam), geprüft gegen AGENTS.md Abschnitt 2 und docs/01–09:

- **GPU-Ausnahme/ffmpeg-Download:** kein bestehendes "unverhandelbar" aus AGENTS.md widerspricht
  ihr — GPU-Zugriff ist kein Sicherheits-, sondern ein Lizenz-/Supply-Chain-Thema; der neue externe
  Build-Zeit-Download ist jetzt an vier Stellen offen benannt (Dockerfile-Kommentar,
  `docker/README.md`, `docs/06_ROADMAP_UND_TESTS.md`, PROJEKTSTATUS.md oben) statt nur an einer.
  "Externe Dienste standardmäßig aus" (AGENTS.md) bezieht sich auf Laufzeit-Integrationen
  (TMDb/Jellyfin u. ä.), nicht auf einen Build-Zeit-Toolchain-Download — bewusst als andere
  Kategorie eingeordnet, keine stille Umdeutung der Regel.
- **Neue Endpunkte vs. Auth-Modell:** `GET /roots/{id}/content-type-hint` und
  `GET /settings/gpu-status` nutzen beide `get_current_user` (nicht `require_admin`), konsistent
  mit dem bestehenden `GET /cleanup/status` — beide rein lesend, keine Mutation, keine Secrets.
- **docs/04 (API-Vertrag) und docs/06 (Roadmap):** beide Endpunkte bzw. die GPU-Erkennung waren
  dort noch nicht nachgetragen — jetzt per "Nachtrag"/"Umgesetzt"-Absatz ergänzt, nach demselben
  Muster wie die Quarantäne-Ausnahme vom 29.12.2026.
- **docs/01/02/03/08 (Dateiendungen, Unraid-Vorlage, Fortschrittsbalken):** keine Textstellen
  gefunden, die eine feste Endungsliste, eine feste Slot-Anzahl oder einen einzelnen
  Gesamt-%-Wert als Soll festschreiben — keine Änderung nötig, bestehende Beschreibungen sind
  bereits generisch genug.
- Alle sechs umgesetzten Punkte sind in PROJEKTSTATUS.md mit eigenem Abschnitt + Entwicklungs-
  protokoll-Zeile dokumentiert (siehe oben); keines als "fertig" markiert, ohne tatsächlich
  getestet zu sein (Punkt 6 nennt den noch offenen echten GPU-Speedtest explizit).

**Keine Befunde, die sofortiges Nachbessern erfordern** — nur Dokumentationslücken (behoben, s. o.).
Damit ist die am 30.12.2026 begonnene Sieben-Punkte-Liste vollständig abgearbeitet.

### Entwicklungsprotokoll (Fortsetzung 31)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 30.12.2026 | Sieben-Punkte-Liste, Punkt 7: gezielter Abgleich AGENTS.md/docs gegen die neuen Punkte 1–6, docs/04+docs/06 um fehlende Nachträge ergänzt | Manueller Abgleich, keine Code-Änderung | Sieben-Punkte-Liste komplett abgearbeitet; echter GPU-Speedtest bleibt beim Nutzer offen |

## Dateisystem-Änderungsdatum in Dateilisten (31.12.2026, Nutzerwunsch)

Nutzer wollte in der Duplikat-Gruppenansicht (Treffer-Seite) sehen, welche von zwei gleichen
Dateien älter/neuer ist. `mtime_ns` wurde schon seit Phase A pro Datei gespeichert, aber nirgends
in der API/UI ausgegeben.

- `backend/app/schemas.py`: `FileOut` um `modified_at: datetime` ergänzt (mit Kommentar, dass dies
  die echte Dateisystem-mtime ist, nicht `first_seen_at`/`last_seen_at`, die reine Scan-Buchhaltung
  sind).
- `backend/app/serializers.py::file_to_out`: `modified_at` aus `f.mtime_ns` (Nanosekunden seit
  Epoche) berechnet.
- `backend/app/routers/files.py`: neuer Sortierschlüssel `sort=modified` (sortiert direkt über
  `File.mtime_ns`).
- Frontend: neue Spalte "Geändert am" in der Gruppen-Detailtabelle (`MatchesPage.tsx`,
  `GroupDetailPanel` — das ist die vom Nutzer gezeigte Tabelle), in der Dateien-Seite
  (`FilesPage.tsx`, inkl. Sortierbarkeit und im Detail-Karten-Panel) und in der
  Vergleichsmatrix (`CompareMatrix.tsx`).
- Bewusst **kein** "Erstellt am" ergänzt: Linux-Dateisysteme (auch die typischen Unraid-Mounts)
  liefern über den normalen `stat()`-Aufruf keine verlässliche Erstellzeit — `ctime` ist dort
  "Metadaten geändert", nicht "erstellt", und würde bei einer Umbenennung/einem Kopiervorgang
  irreführend als Entstehungsdatum erscheinen (AGENTS.md: keine vorgetäuschte Sicherheit bei
  Daten). Nur die echte, verlässliche `mtime` wird angezeigt.
- Keine Migration nötig (Spalte war schon in der DB), rein additiv.

**Tests:** 2 neue Backend-Tests (`test_api_files.py`): `modified_at` entspricht einer bewusst
gesetzten, von "jetzt" abweichenden Datei-mtime (nicht `last_seen_at`); Sortierung nach
`modified` liefert ältere Datei zuerst. Volle Suite 227/4 übersprungen grün, mypy/ruff clean,
tsc+Build clean. Browser-E2E: zwei identische Testdateien mit mtime 2019 bzw. 2024 angelegt,
Scan gelaufen, Gruppenansicht zeigt beide Daten korrekt und unterscheidbar an.

### Entwicklungsprotokoll (Fortsetzung 32)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 31.12.2026 | Änderungsdatum (Dateisystem-mtime) in Gruppen-/Dateien-/Vergleichsansicht, Sortierung danach | pytest 227/4 übersprungen (2 neue Tests), mypy/ruff clean, tsc+Build clean, Browser-E2E mit künstlich gesetzten mtimes | Kein "Erstellt am" (auf den meisten Linux-Mounts nicht verlässlich ermittelbar) |

## Zwei Nutzerfunde auf dem echten Server (31.12.2026)

**1) Lücke im Namensabgleich-Fix vom 29.12.2026:** Der damalige Fix erkannte Kamera-/
Messenger-Autonamen nur, wenn ein bekanntes Geräte-Präfix (`VID_`, `PXL_`, `IMG-`, `-WA...`
usw.) vorkommt. Auf dem echten Server zeigte sich eine Lücke: manche Kameras benennen ganz
ohne Präfix, nur `Datum_Uhrzeit` (z. B. `20131206_230416.mp4`) — zwei völlig unabhängige
Videos vom selben Tag wurden dadurch als 80 % namensähnlich mit Dauer-Konflikt gemeldet.

- `backend/app/title_parser.py` (title-v3): `_looks_like_capture_dump()` erkennt jetzt
  zusätzlich reine Ziffernfolgen-Dateinamen als Autoname, wenn mindestens ein Zifferntoken
  5+ Stellen hat (eindeutig Zeitstempel/Zähler, nie eine plausible Jahreszahl). Kurze Zahlen
  (≤4 Stellen, z. B. Dateiname "1917.2019...BluRay...") bleiben unverändert ein möglicher
  echter Titel — bewusst keine Überkorrektur.
- Kein manuelles Eingreifen am bestehenden Datenbestand nötig: `_update_title_hints` läuft
  ohnehin bei jedem Scan unbedingt neu für alle Videodateien; betroffene Dateien bekommen beim
  nächsten Scan `title_guess = None` und nehmen nicht mehr am Namensabgleich teil, bestehende
  Treffer werden dabei als "veraltet" markiert (nicht gelöscht) — gleicher Mechanismus wie beim
  29.12.2026-Fix.
- Tests: `test_bare_timestamp_camera_filename_without_prefix_has_no_title_guess` (neuer Fall),
  `test_two_short_numeric_tokens_still_treated_as_possible_title` (Abgrenzung, sperrt das
  "1917.2019"-Verhalten explizit fest). Volle Suite 229/4 übersprungen grün, mypy/ruff clean.
  Browser-E2E: zwei Testdateien exakt im gemeldeten Namensmuster angelegt, nach Scan zeigt die
  Treffer-Seite keinen Namenskandidaten mehr, DB bestätigt `title_guess=None`.

**2) Scroll-Leck in der Vergleichsmatrix:** Ein Mausrad über dem geöffneten Vergleichs-Popup
scrollte die dahinterliegende Hauptseite statt des Dialogs, sobald der Dialoginhalt an seinem
eigenen Rand ankam (fehlendes Scroll-Lock auf `document.body`).

- `frontend/src/components/CompareMatrix.tsx`: neuer `useEffect` in der Hauptkomponente
  setzt `document.body.style.overflow = "hidden"` beim Öffnen und stellt den vorherigen Wert
  beim Schließen wieder her (deckt auch das verschachtelte Bild-Fokus-Overlay mit ab, da dieses
  nur innerhalb der Matrix gerendert wird).
- Browser-E2E: Popup mit zwei Dateien geöffnet, bis zum Ende seines eigenen Inhalts gescrollt
  und darüber hinaus weitergescrollt — Hintergrund bleibt in beiden Fällen unverändert stehen.

### Entwicklungsprotokoll (Fortsetzung 33)
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 31.12.2026 | Namensabgleich: reine Zeitstempel-Dateinamen ohne Geräte-Präfix jetzt auch ausgeschlossen (title-v3); Scroll-Lock für Vergleichsmatrix-Popup | pytest 229/4 übersprungen (2 neue Tests), mypy/ruff clean, tsc+Build clean, Browser-E2E für beide Funde | Keine |
