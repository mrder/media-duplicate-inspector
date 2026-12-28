# 03 — Architektur, Ressourcen und Unraid-Betrieb

## Architekturvorschlag
```mermaid
flowchart TD
  UI[Web-UI React / TypeScript] --> API[FastAPI / Auth / REST]
  API --> DB[(SQLite WAL / Appdata)]
  API --> Q[Persistente Job-Queue]
  Q --> W[Scanner-Worker]
  W --> DB
  W --> R[Explizite Scan-Wurzeln read-only]
  W --> P[Lokale Analyse: SHA-256 / ffprobe / Pillow / Fingerprints]
  W --> C[Optionale lesende Connectoren]
  C --> J[Jellyfin / Radarr / Sonarr]
  C --> E[Optionale externe Metadaten]
  API --> X[CSV / HTML / JSON-Berichte]
```
MVP: ein Docker-Container, ein API-Prozess und ein getrennt überwachter Worker-Prozess, eine SQLite-Datenbank. Alternativ API + Worker in getrennten Containern mit gemeinsamem Appdata auf lokalem Datenträger, genau ein Worker initial. Frontend statisch über denselben HTTPS-fähigen HTTP-Dienst, kein zusätzlicher Webport. Interne Module getrennt halten:
- inventory, roots, jobs, hashing, candidate_index, matching, metadata, video, image, audio, quality, grouping, integrations, reports, auth.
- Adapterverträge MediaAnalyzer, MetadataConnector, Matcher, Repository, JobRunner; Tests mit Fake-Connectoren, keine zwingend laufenden Fremdsysteme.
- DB als Quelle der Wahrheit; SQLite im WAL-Modus und Busy-Timeout, kurze Transaktionen, ein koordinierter Schreibpfad, Fremdschlüssel und Migrationen. Kein SQLite auf SMB/NFS; kein unkontrolliertes paralleles Schreiben.
- Worker-Job-Lease/Heartbeat mit Ablauf und Wiederaufnahme; Unique-Job-Key verhindert doppeltes Claiming. Jobs in begrenzten Chunks, persistenter Cursor bzw. idempotente Wiederholung. Abbruch kooperativ, Subprozess beenden, DB konsistent halten.
- Aufwendige Verarbeitung nie in Request-Threads. UI nutzt Polling zunächst, optional SSE für Live-Events (keine unbounded event history).

## Skalierung
- Ziele für eine einzelne Installation: 100.000–1.000.000 Dateieinträge als Planungsgröße, keine behauptete Benchmark. Keine vollständige Dateiliste im RAM, effiziente Indizes, Batch-Operationen, paginierte Gruppen/Ergebnisse, Streaming CSV. Begrenztes Kandidatenbudget und transparenter Hinweis bei Trunkierung.
- Inkrementell: Wiederverwendung von Hash/Metadaten/Fingerprints solange stat-signatur, Analyseversion und Konfiguration passen. Neue/entfernte Kandidaten gezielt nachberechnen. Kein Vollscan pro UI-Filter.
- Verzeichniseinträge batchen; Fingerprints und Cover/Thumbnails nur optional, gecacht und größenbegrenzt; keine Poster- oder Video-Vollkopien. Cache-Budget konfigurierbar z. B. 2 GiB Vorschaudaten; DB/Joblogs separate Limits/Warnungen, Aufbewahrung konfigurierbar.
- Erster Scan kann viele HDDs wecken und lange dauern. Zeiten/Bytes abhängig vom Profil, Dateianzahl und Hardware. Auf Unraid nicht parallel zu Parity-Check/Mover/Backups starten, solange Ressourcenlimit oder Lastmessung dafür nicht ausreichen.
- Default 2 Metadaten-/Hashworker insgesamt, pro aktivem Quell-Laufwerk bzw. Root max. 1 schwerer Lesejob; FUSE-User-Shares sind keinem einzelnen Datenträger zuverlässig zuordenbar, hier konservativ Root-/globales Limit. Videoanalyse max. 1 Worker, ffmpeg Threads begrenzen. Optional Nice/I/O-Priorität sofern unterstützt, nicht auf privilegierte Rechte verlassen. Bounded queue, Read-Rate-Limit optional, CPU-/RAM-Limit in Docker.
- Pause/Abbruch müssen an sicheren Grenzen funktionieren. Ein hängendes blockierendes Kernel-I/O ist durch User-Space-Timeout nicht garantiert abbrechbar; UI Status "Warte auf I/O" und keine weiteren Jobs in fehlerhaften Root starten.
- Planer zunächst deaktiviert, später Cron-ähnliche Zeiten, Europe/Berlin/DST sauber behandeln, maximal eine aktive Instanz pro überlappender Wurzel, keine gleichzeitigen schweren Jobs. Neue/gelöschte Dateien anhand vollständigen Scanlaufs erkennen. Fehlende Mounts nie als leere Bibliothek behandeln.
- PostgreSQL + getrennte Worker bei tatsächlich nötiger Skalierung als spätere Migration; nicht einfach SQLite WAL über Netzwerk teilen.

## Scan-Modi und Unraid-Freigaben
**Logische Ansicht (Standard):** nur /mnt/user/<Freigabe> oder eine dedizierte, nicht überlappende Pool-Wurzel. /mnt/user ist die zusammengeführte Ansicht; ein gleichnamiger Pfad auf mehreren physischen Disks kann darin verborgen sein. Für normale Mediensammlungen die logische Sicht bevorzugen.

**Physische Bestandsprüfung (später/fortgeschritten):** nur individuell eingebundene /mnt/diskN/<Freigabe> bzw. Pools; separate Job-/Index-Sicht, keine gemeinsame Summierung mit logisch gescannten Dateien. Auf physischen Disks gleichnamige relative Pfade separat darstellen. Keine automatisierte Ableitung logisch↔physisch ohne verifizierbare Mapping-Regel.

Root-Konfiguration: label, root_id, container_path, optional host_display_path (nur Beschriftung), view_mode, alias_domain, capability, allowed scan types, exclusions, enabled. Verzeichnis vorhanden und unter /scan, kanonischer Pfad, keine Root-Überschneidung, mount/read-only Status prüfen (z. B. /proc/self/mountinfo); bei nicht bestätigtem ro in Produktionskonfiguration fail closed, Root unzugänglich anzeigen. Alias zwischen unterschiedlichen Bind-Mounts ist nicht immer erkennbar: explizite Benutzerwarnung und bestätigte Konfiguration verlangen. Hardlink-Gleichheit nur bei verlässlichem device+inode, optional stärkere Prüfung, kein falsches Ausschließen aufgrund FUSE.
- Host-Mount fehlt: Docker kann ein leeres Verzeichnis sehen; Mount/Root-Identität, Marker/erwartete Quelle soweit verfügbar und ungewöhnlicher leerer Scan prüfen; bei Zweifeln Root "unverfügbar/unvollständig", nicht auf massenhaft missing setzen. Kein automatischer Mount-Versuch.
- Nicht standardmäßig global /mnt scannen. Keine Schreibrechte auf Medien. Weder Appdata, VM-Pools, USB-Backups noch Software-Pool automatisch einbinden. Der Benutzer wählt.
- Der Scan-Worker erhält keine Unraid-Administrationsrechte, keine SMB-Passwörter und setzt keine Linux-Rechte um.

## Ziel-Docker-Mapping (erst nach Implementierung)
| Host (Beispiel, anpassen) | Container | Modus |
|---|---|---|
| /mnt/user/appdata/media-duplicate-inspector | /config | RW |
| /mnt/user/DEINE_FILMFREIGABE | /scan/filme | RO |
| /mnt/user/DEINE_SERIENFREIGABE | /scan/serien | RO |
| /mnt/user/DEINE_FOTOFREIGABE | /scan/fotos | RO |
| /mnt/user/DEINE_MUSIKFREIGABE | /scan/musik | RO |
| /mnt/user/DEINE_DOKUMENTFREIGABE | /scan/dokumente | RO |

Optional tatsächlich vorhandenen Downloadpfad /mnt/user/Cache-SSD/Downloads separat RO (nur falls gewünscht; incomplete und temp standardmäßig auslassen, nicht gemeinsam mit identischen gemappten Quellen). Keine Änderung der vorhandenen Serverstruktur.

**Mehrere getrennte Laufwerke/Freigaben:** Es gibt nur eine einzige Allowlist-Grenze (`MDI_SCAN_BASE`, Container-Pfad `/scan`), keine separaten Umgebungsvariablen pro Freigabe nötig. Jede zusätzliche Freigabe wird einfach auf einen weiteren Unterordner darunter gemountet (siehe Tabelle oben: `/scan/filme`, `/scan/serien`, ... beliebig erweiterbar), danach erscheint sie automatisch unter "Erkannte Verzeichnisse" zur Aktivierung. Die Unraid-Vorlage bietet dafür "Scan-Wurzel 1" (Pflicht) sowie zwei vorgefertigte optionale Felder "Scan-Wurzel 2"/"Scan-Wurzel 3"; darüber hinaus beliebig viele weitere über Unraids "Add another Path".

**⚠️ `Config Name`/`Target` in der Unraid-Vorlage sind eine dauerhafte, unveränderliche Kennung — niemals nachträglich ändern.** Unraid gleicht beim Update eines Containers (Image-Update *und* Template-Sync über Community Applications) die vom Nutzer bereits eingetragenen Werte anhand von `Name` (primär) und `Target` ab, nicht anhand der Position im Dokument. Ändert sich `Name` oder `Target` eines bestehenden `<Config>`-Eintrags zwischen zwei Vorlagenversionen, erkennt Unraid das Feld nicht wieder und setzt stillschweigend den neuen `Default`-Wert ein — der vom Nutzer eingetragene echte Pfad geht verloren, ohne Fehlermeldung. Genau das ist am 28.12.2026 passiert: Commit `b233d73` benannte "Scan-Wurzel 1 (Beispiel: Filme)"/`Target=/scan/filme` in "Scan-Wurzel 1"/`Target=/scan/wurzel1` um (aus gutem Grund, siehe PROJEKTSTATUS.md), und beim nächsten Container-Update auf dem echten Server wurde dadurch der zuvor korrekt eingetragene Host-Pfad des Nutzers durch den Platzhalter `/mnt/user/CHANGE_ME` ersetzt. **Regel ab jetzt:** Beschreibungstext, Default-Beispielwert und Reihenfolge der `<Config>`-Einträge dürfen sich jederzeit ändern — `Name` und `Target` eines einmal veröffentlichten Feldes nie mehr. Ein neues Feld (z. B. "Scan-Wurzel 4") bekommt einen neuen, noch nie verwendeten `Name`/`Target`.
Web-UI Container-Port 8080, Beispiel-Host-Port 8788 nach Portprüfung. Normaler Docker-Bridge-Modus, nur benötigte LAN-Verbindung. Bestehende Unraid-Instanzen bleiben unberührt. PUID/PGID passend zum tatsächlich berechtigten Benutzer; bei Sonny wurde zuvor 1000:100 ermittelt — Beispiel, vor Deployment prüfen. Lesen muss erlaubt sein; kein chmod/chown auf Quellordner. Appdata-Pfad vorbereiten und nur dort Berechtigungen setzen.
Container möglichst read-only Root-FS, /config RW, /tmp als begrenztes tmpfs, no-new-privileges, cap_drop ALL, kein root bei Laufzeit. Medienparser nicht netzwerkfähig verwenden: nur validierte lokale reguläre Dateien, FFmpeg-Protokolle auf benötigte lokale beschränken, keine Playlists/Remote-URLs aus Metadaten ausführen. Kein /dev/dri oder GPU erforderlich; optional bewusst später.

## Jellyfin-Integration
Benutzer kennt lokal http://192.168.178.79:8096. Nur als konfigurierbares Beispiel, nicht fest in Code. Erreichbarkeit aus Docker prüfen. API-Key serverseitig über Secret/Datei bzw. sichere Konfigurationsablage, Rechte so schmal wie möglich (Jellyfin-Key kann weitreichende Rechte besitzen, daher read-only Connector erzwingen). Version und unterstützte Endpunkte anhand OpenAPI des tatsächlichen Servers prüfen. GET-only Items mit Pagination und relevanten Fields. Falls MediaSources nicht direkt verfügbar, kompatiblen read-only Endpunkt nutzen. Keine Wiedergabe/Transcodes anfordern. Mapping von Jellyfin-Pfadpräfix zu Root/Subpfad mit Segmentgrenzen und spezifischster eindeutiger Regel. Beispiele: /movies → /scan/filme, /tv → /scan/serien; tatsächliche Container-Mappings bei Benutzer erfragen. Keine Zuordnung per zufälligem Namensmatch. Bei fehlendem Connector funktioniert die lokale Suche weiter.
Später Radarr/Sonarr ähnlich: Read-only API, eigene Schlüssel, eindeutige Entity-IDs und Quellpfade, keine Import/Refresh-Aufrufe.
Externe Anbieter: standardmäßig deaktiviert. Aktivierung mit transparenten Datenfeldern, Host-Allowlist, User-Agent, Limits und Attribution entsprechend Nutzungsbedingungen; keine geheimen Dateipfade oder Medien hochladen. TMDb/MusicBrainz nur stichhaltige Zuordnungen bestätigen. Optional offline-only Profil.

## Betriebsstabilität
- Healthcheck meldet API/DB/Worker-Heartbeat, Root-Fehler separat: keine automatische Array-Maßnahme. Container-Restart darf keine Doppeljobs oder verlorene Bewertungen verursachen.
- Appdata und DB regelmäßig mit SQLite-Backup-API bzw. konsistentem Snapshot sichern; keine rohe DB-Dateikopie im laufenden WAL ohne zugehörigen Zustand. Quellen bleiben unverändert. Export und Appdata-Backup sind kein Backup der Filme.
- Logs rotieren und enthalten keine Secrets; Anzeige/Export sensibler Pfade nur für authentifizierte Nutzer.
- Versionsupdates: DB-Schema prüfen, Migration und Rollback-Plan, Versionen pinnen. Docker-Build erst nach Tests. Bereinigungen nur eigener Cache und eigene Joblogs.
