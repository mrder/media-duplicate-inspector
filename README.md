# Media Duplicate Inspector (MDI)
## KI-Agent-Projektpaket · Version 1.1 · 27.12.2026

**Ziel:** Eine selbst gehostete Webanwendung zur Inventarisierung, Erkennung und Bewertung von Dateiduplikaten und Medienvarianten auf Unraid. Keine automatische Löschung. Der Benutzer entscheidet anhand nachvollziehbarer Belege, welche Kopien er behält.

Status dieses Pakets ursprünglich: Entwicklungsauftrag, Spezifikation und Umsetzungsvorgaben; noch keine lauffähige Anwendung. Alle Beispieldaten sind fiktiv.

**Aktueller Stand (28.12.2026): Phase A sowie Phase B, Slices 1–3 sind implementiert und getestet** (Backend, Frontend, automatisierte Tests, manuelle Browser-Durchläufe), produktiv auf einem echten Unraid-Host im Einsatz. Details, Testnachweise und offene Punkte: siehe `PROJEKTSTATUS.md`.

### Schnellstart (Entwicklung, Docker)
```bash
./docker/dev/generate_fixtures.sh        # synthetische Testdateien anlegen
MDI_UID=$(id -u) MDI_GID=$(id -g) docker compose up --build
# UI/API: http://localhost:8788
# Setup-Token: docker/dev-data/config/secrets/bootstrap_token
```
Details, Sicherheits-Defaults und bekannte Einschränkungen: `docker/README.md`.
Für Unraid-Produktion: `examples/compose.example.yml` (echte Freigaben/PUID/PGID prüfen) oder die fertige Vorlage in `unraid-templates/`.

### Unraid-Installation ohne lokalen Build
`.github/workflows/docker-publish.yml` veröffentlicht das Image bei jedem Push nach `ghcr.io/mrder/media-duplicate-inspector:latest`. `unraid-templates/media-duplicate-inspector.xml` ist eine fertig ausgefüllte Unraid-Docker-Vorlage (Port, Pfade, Variable, Sicherheits-Parameter) — Einrichtung in `unraid-templates/README.md`.

### Backend/Frontend direkt (ohne Docker, für Entwicklung)
```bash
cd backend && python -m venv .venv && ./.venv/Scripts/pip install -r requirements.txt -r requirements-dev.txt
./.venv/Scripts/pytest -q                 # 39 passed, 4 skipped (Windows-Plattformgrenzen)
cd ../frontend && npm install && npm run build
```

### Einstieg für den Projektinhaber
1. ZIP entpacken und den enthaltenen Ordner in einem neuen Git-Repository öffnen.
2. Einen Coding-Agenten (z. B. Codex oder Claude Code) auf den Projektordner ansetzen.
3. Den Inhalt von START_PROMPT.md als ersten Arbeitsauftrag verwenden.
4. AGENTS.md bleibt im Root-Verzeichnis. Die Dokumente sind die gemeinsame Anforderungsbasis.
5. Agent soll zunächst Phase A entwickeln und testen; weitere Phasen anschließend einzeln abnehmen. Keine echten Mediendaten und keine Zugangsdaten ins Repo kopieren.

### Dokumente
| Datei | Inhalt |
|---|---|
| AGENTS.md | Verbindliche Agentenregeln und Prioritäten |
| START_PROMPT.md | Direkt nutzbarer Initialprompt |
| docs/01_PRODUKTSPEZIFIKATION.md | Funktionen, Nutzerabläufe, Medienarten, Scope |
| docs/02_ERKENNUNG_UND_QUALITAET.md | Matching, Metadaten, Fingerprints, Qualität und Speicher |
| docs/03_ARCHITEKTUR_UND_UNRAID.md | Stack, Scanner, Limits, Docker, Pfade, Integrationen |
| docs/04_DATENMODELL_UND_API.md | Persistenz, Endpunkte, Datenverträge |
| docs/05_WEBINTERFACE.md | Seiten, visuelles Design, Filter, Vergleich |
| docs/06_ROADMAP_UND_TESTS.md | Umsetzungsphasen und Abnahmekriterien |
| docs/07_REFERENZEN.md | Offizielle Dokumentationen und technische Grundlagen |
| docs/08_TABELLENVERGLEICH_UND_UX.md | Primäre gruppierte Dateitabelle, Vergleichsmatrix, Filter, Spalten, Akzeptanztests |
| prototype/MDI_Tabellenansicht_Mockup.html | Offline-UI-Designreferenz mit fiktiven Daten; im Browser öffnen |
| examples/config.example.yml | Soll-Konfiguration als Vertragsbeispiel, keine echten Daten |
| examples/compose.example.yml | Ziel-Deployment nach der Implementierung, noch nicht startfähig |
| PROJEKTSTATUS.md | Fortschrittspunkte für künftige Agenten |
| backend/ | FastAPI/SQLAlchemy/Alembic-Backend (Phase A implementiert) |
| frontend/ | React/TypeScript/Vite-Weboberfläche (Phase A implementiert) |
| docker/Dockerfile, docker-compose.yml | Build + lokaler Testlauf (siehe docker/README.md) |

### Kernentscheidungen
- Weboberfläche auf Deutsch, responsive, englische Übersetzung später möglich. Primäransicht: gruppierte, filter- und sortierbare Dateitabelle mit frei wählbaren Spalten; Vergleichsmatrix und Kartenansicht für mehrere Dateien. Details und UX-Abnahme in docs/08.
- Lokale Verarbeitung ohne Cloud-KI-Zwang. Fingerprints und Fuzzy-Verfahren sind die Basis.
- Dateiscans für beliebige freigegebene Ordner; Filme, Serien, Bilder, Musik, sonstige Dateien.
- Trefferarten getrennt von Medienqualität und Platzbedarf. Gleiche Film-ID bedeutet nicht identische Datei.
- Jellyfin zuerst als optionale Metadatenquelle; Radarr/Sonarr/MusicBrainz/TMDb später zusätzlich.
- Quellen grundsätzlich read-only; App speichert ausschließlich in ihrem eigenen Datenverzeichnis.
- Für Unraid mit vielen Platten, Docker-Containern und VMs: inkrementell, pausierbar, begrenzte CPU/IO, ohne Array-Neustart.

Arbeitsname und vorgeschlagener Stack sind anpassbar; die Sicherheitsregeln und Abnahmekriterien gelten verbindlich.

### Version & Lizenz
Die oben angegebene "KI-Agent-Projektpaket"-Version ist die Version dieser Spezifikation/Doku, nicht die der laufenden App. Die tatsächliche App-Version (SemVer) steht in `backend/app/version.py`, wird über `GET /api/v1/health` ausgeliefert und im Footer der Weboberfläche angezeigt. Lizenz: [MIT](LICENSE) — © 2026 [mrder](https://github.com/mrder).
