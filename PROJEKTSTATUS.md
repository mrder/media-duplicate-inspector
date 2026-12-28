# Projektstatus

Stand: 27.12.2026 · initialer Entwicklungsauftrag

## Phasen
- [x] A — Grundgerüst, Auth, Root-Scan, exakte Treffer, UI, CSV (implementiert, automatisiert und manuell getestet; Docker-Build + Unraid-Installation erfolgreich auf echtem Host durchgeführt, siehe unten)
- [ ] B — Fuzzy-Namen, Metadaten, technische Qualitätsmerkmale
- [ ] C — Jellyfin und weitere optionale Metadaten-Connectoren
- [ ] D — Bild-, Video- und Audio-Fingerprints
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

### Entwicklungsprotokoll
| Datum | Phase/Änderung | Nachweis/Tests | Offen |
|---|---|---|---|
| 27.12.2026 | Projektauftrag, Agentenregeln, Spezifikationen erstellt | Dokument-/Paketprüfung; keine App-Tests | Umsetzung Phase A |
| 27.12.2026 | V1.1: tabellarische Primäransicht, Vergleichsmatrix, Filter, Spalten, UX-Prototyp | JS-Syntax und Filter-/Vergleichslogik mit DOM-Teststub geprüft; echtes Browser-Rendering in dieser Umgebung nicht möglich, keine Server-/App-Tests | Umsetzung Phase A |
| 28.12.2026 | Phase A vollständig implementiert: Backend, Frontend, Docker/Compose | pytest 39/4 skipped, ruff clean, npm run build + audit clean, manueller Browser-E2E-Durchlauf (Setup/Login/Scan/Treffer/Vergleich/Review/CSV-Export), Docker-Entrypoint-Logik außerhalb von Docker nachvollzogen | Echter `docker build`/`docker compose up` auf Docker-fähigem Host; danach Phase B |
| 28.12.2026 | Erstes GitHub-Repo (öffentlich, mrder/media-duplicate-inspector) erstellt und gepusht; Docker-Build vom Nutzer auf eigenem Unraid-Server erfolgreich durchgeführt | `Successfully built`/`Successfully tagged` auf echtem Host (Nutzer-Protokoll) | Unraid-WebUI-Einrichtung, Sichtbarkeit Extra-Parameter-Feld |
| 28.12.2026 | GitHub Action (ghcr.io-Veröffentlichung) + Unraid-Vorlagen-XML ergänzt, auf expliziten Nutzerwunsch nach "Ein-Klick"-Installation | XML wohlgeformt geprüft (minidom); Actions-Lauf wird nach Push geprüft | GHCR-Package-Sichtbarkeit manuell auf Public stellen; echter Vorlagen-Import auf Unraid; Phase B |

Bei jeder Phase aktualisieren: konkrete Dateien, Entscheidungen, Testkommandos und Ergebnisse, bekannte Fehler, nächste Schritte.
