# AGENTS.md — Media Duplicate Inspector

## 1. Auftrag und Lese-Reihenfolge
Dieses Repository soll zum vollständigen, wartbaren Media Duplicate Inspector entwickelt werden. Vor Codeänderungen README.md, docs/01 bis docs/06 und docs/08, PROJEKTSTATUS.md und einschlägige Referenzen lesen. Benutzeranforderungen zuerst, Sicherheitsinvarianten immer erhalten. Bei Widerspruch das Problem offen benennen und die sichere Variante wählen; keine stillen Funktionserweiterungen.
Die Beispiele sind Spezifikationsmaterial, noch keine vorhandene API oder Implementierung. Vorhandene Dateien zuerst prüfen. Kein unaufgefordertes Ersetzen eines funktionierenden Systems.

## 2. Unverhandelbare Sicherheitsregeln
- V1 ist Analyse- und Berichtswerkzeug. Keine Lösch-, Verschiebe-, Umbenennungs-, Hardlink-, Symlink-, Rechteänderungs- oder Metadaten-Schreiboperationen an Quellmedien; keine entsprechenden API-Routen oder UI-Aktionen.
  - **Eng gefasste Ausnahme (gesonderte Nutzerfreigabe, 29.12.2026 — ersetzt dafür die Zeile unten zu "Spätere Quarantäne"):** Ist die Umgebungsvariable `MDI_QUARANTINE_DIR` gesetzt (Default: nicht gesetzt, Feature global aus) UND ein Root admin-seitig explizit als `cleanup_enabled` markiert (nur möglich, wenn dessen Mount zu diesem Zeitpunkt tatsächlich beschreibbar bestätigt ist, nie bei unbestätigtem oder read-only Mount), darf die App bestätigte Exakt-Duplikate (ausschließlich Vollhash-Gruppen mit gespeicherter Review und `chosen_keep_file_ids`, nie Namens- oder Fingerprint-Ähnlichkeitshinweise) einzeln in das konfigurierte Quarantäneverzeichnis **verschieben**. Kein Löschen (weder Quelle noch Quarantäne), keine andere Schreiboperation an Quellmedien, keine leere Gruppe erzeugen, jede Aktion protokolliert (Audit-Log + `quarantine_entries`) und admin-only. Alle übrigen Regeln dieses Abschnitts gelten unverändert weiter.
- Quell-Mounts auf Docker-Ebene read-only. Nicht privilegiert; kein Docker-Socket, kein Gerätezugriff, kein Host-Netzwerkzwang, kein Zugriff auf Host-Root oder Unraid-Flash. Keine Mount-/Rescan-/SMART-Reset-/Array-Stop-Kommandos.
- Ausgewählte Scan-Pfade sind explizite Allowlist innerhalb /scan. Keine Pfade außerhalb, auch bei Symlinks, ../, URL-Protokollen, Spezialdateien und konkurrierenden Umbenennungen. Verzeichnissymlinks standardmäßig nicht folgen; Dateisymlinks nicht öffnen. Keine Shell-Interpolation bei ffprobe/ffmpeg/exiftool. Begrenzte Timeouts, Dateigrößen, Bildpixelzahl, Subprozessausgabe; Parser als untrusted input behandeln.
- /mnt/user und einzelne /mnt/diskN bzw. Pools niemals im selben logischen Scan als alternative Sicht auf dieselben Daten verwenden. Keine Behauptung, Alias-/Reflink-/Hardlink-Speicher exakt zu kennen, wenn der Mount das nicht erlaubt.
- Keine automatische Zuordnung oder Löschung aufgrund eines Scores. Exakte Gleichheit, Werkidentität, ähnliche Dateien und Qualität separat. 100 % für Byteidentität erst nach vollständigem Bytevergleich; Hashgleichheit als eigene Evidenz. ID-Konflikte sichtbar lassen. Ähnliche Namen niemals als Beweis deklarieren.
- APIs ausschließlich lesend; keine Bibliothek aktualisieren, Filme umbenennen oder Radarr/Sonarr-Aufträge starten. API-Keys nur serverseitig, nicht in URLs, Logs, Exporten, Browser-Bundles oder Git. Externe Dienste standardmäßig aus; keine Rohmedien, lokalen Pfade oder Fingerprints ohne separate Zustimmung versenden.
- Logins, CSRF-Schutz bei zustandsändernden Requests, sichere Sessions, Rechte für Admin und Viewer. Kein Default-Passwort. Keine Internetfreigabe ohne Authentifizierung/TLS. Bei Integrationen serverseitig URLs validieren, Redirects begrenzen/verbieten; nur admin-konfigurierte Hosts, keine beliebigen Client-URLs oder Medienprotokolle.
- Quellen können ausfallen. Fehler und unvollständige Scans sichtbar melden; niemals Dateien als verschwunden markieren, wenn ein Mount fehlt oder ein Scan abgebrochen ist.
- Spätere Quarantäne oder Löschung ist ein eigenes Projektfeature mit gesonderter Benutzerfreigabe, nicht Teil dieser Spezifikation.

## 3. Technische Konventionen
Vorschlag: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, SQLite im WAL-Modus (lokales Appdata), Pydantic; React/TypeScript/Vite, REST/JSON, React Query; FFmpeg/ffprobe, Pillow, ImageHash sowie RapidFuzz; optional ExifTool und Chromaprint. Versionen bei Umsetzung prüfen, pinnen und Lockfiles erzeugen. Eine API und ein Worker (im MVP ein gemeinsamer Container zulässig), DB-gestützte Jobs mit Recovery. Keine Redis-/GPU-/LLM-Pflicht.
- Python: Typhinweise, kleine Module, strukturierte Logs, pytest; UI: TypeScript strict, komponentenbasierte Oberfläche, Tests.
- Relationale Datenbank mit versionierten Migrationen; niemals Datenbank zur Migration löschen. SQLite nur auf lokalem Appdata, keine Mehrfach-Writer-Cluster ohne Anpassung; bei echtem Multiworker-Scale später PostgreSQL.
- Pfadangaben als strukturierte root_id + relative_path, nicht als unvalidierte Host-Pfade von Clients. Zeit UTC, UI Europe/Berlin; Größen Bytes, UI GiB/TiB mit eindeutiger Einheit.
- Der Scan ist nie ein HTTP-Blocking-Request. Jobs mit Fortschritt, Fehler, Pause/Abbruch, Wiederanlauf. Verarbeitung idempotent.
- Semantische Scores und Qualitätsheuristiken versionieren, mit Komponenten und Begründung speichern. Fehlende Evidenz als unbekannt, nicht als Nullqualität bewerten.
- Primäre Tabellenansicht gemäß docs/08 (frei konfigurierbare Spalten, vollständige Pfade, serverseitige Filter/Sortierung/Pagination, gruppierte Dateizeilen und Vergleichsmatrix). Offline-Prototyp nur als Designreferenz, niemals Live-Daten vortäuschen.
- UI muss echte API-Daten verwenden, leere/fehlerhafte/ladende Zustände zeigen. Demo nur explizit und getrennt.
- Testmedien synthetisch generieren (Charts, Testbilder, Rauschmuster, Töne); keine persönlichen oder geschützten Filme/Musik als Testdaten.

## 4. Arbeitsablauf
1. Bestand und offene Annahmen im Projektstatus festhalten.
2. Nächste Phase aus docs/06 auswählen; für Änderungen einen kleinen Plan mit Akzeptanztests erstellen.
3. Funktionalität, Tests und Dokumentation gemeinsam implementieren. Keine unerwähnten Mock-Screens als fertige Funktion verkaufen.
4. Lint (`ruff check`), Typprüfung (`mypy app` im Backend, `tsc --noEmit` im Frontend), Unit-Tests, Integrations- und UI-Tests ausführen; Docker-Build und Startprobe vor Release. Wenn Umgebung etwas nicht erlaubt: ausdrücklich als ungetestet markieren.
5. PROJEKTSTATUS.md, README und API-Contract entsprechend aktualisieren. Kein Feature als fertig markieren, das nur geplant oder nicht getestet ist.
6. Keine echten Unraid-Änderungen ohne ausdrückliche Nutzeranweisung. Nicht selbstständig neue Netzwerkdienste, Portfreigaben, SSH oder Secrets konfigurieren.
