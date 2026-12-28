# 09 — Betrieb: Backup, Upgrade, Rollback

Phase E (docs/06) fordert "Dokumentiertes Upgrade/Backup/Rollback". Dieses
Dokument bündelt, was vorher über PROJEKTSTATUS.md verstreut war
(Migrations-IDs je Feature), zu einer zusammenhängenden Betriebsanleitung.
Es ersetzt keine der Sicherheitsregeln aus AGENTS.md — insbesondere bleibt
jede echte Aktion auf dem Produktivserver (Container stoppen, Backup
ziehen, Image wechseln) ausschließlich eine manuelle Entscheidung/Aktion
des Betreibers, nie etwas, das die App selbst automatisch tut.

## 1. Was gesichert werden muss

Alles unter `MDI_DATA_DIR` (Default `/config` im Container, bei Unraid
typischerweise ein Appdata-Unterordner):

- `mdi.sqlite3` (+ `-wal`/`-shm` im laufenden Betrieb, WAL-Modus siehe
  docs/03) — der komplette App-Zustand: Benutzer, Roots, Jobs/Scan-Historie,
  Dateien/Treffer/Reviews, Zeitpläne, Einstellungen.
- `secrets/` — Session-Secret, Bootstrap-Token. Ohne das Session-Secret
  werden beim nächsten Start alle bestehenden Logins ungültig (kein
  Datenverlust, nur erneutes Anmelden nötig).
- `config.yml`, falls manuell angelegt (Scan-Limits/Schwellen abseits der
  Admin-UI).

**Nicht Teil des App-Backups:** die gescannten Quellmedien selbst
(`/scan/...`, read-only gemountet) — ein Export/CSV aus der App ist kein
Ersatz für ein Backup der eigentlichen Mediendateien (siehe docs/03 §70).

## 2. Backup ziehen

**Empfohlen (einfach, sicher): Container kurz stoppen, dann kopieren.**
Ein sauberer Stopp checkpointet die WAL-Datei zurück in `mdi.sqlite3` und
schließt sie konsistent — damit entfällt das Risiko einer rohen Kopie
mitten im laufenden WAL-Betrieb (docs/03 §70: "keine rohe DB-Dateikopie im
laufenden WAL ohne zugehörigen Zustand").

```bash
docker compose stop mdi                      # oder: Unraid-UI → Container stoppen
cp -a /pfad/zu/appdata/mdi /pfad/zu/backup/mdi-$(date +%Y%m%d-%H%M)
docker compose start mdi
```

**Alternative ohne Ausfallzeit:** SQLite besitzt eine Online-Backup-API,
die auch bei offener WAL einen konsistenten Snapshot zieht
(`VACUUM INTO`), ohne den Container zu stoppen. Das Image enthält keine
eigene `sqlite3`-CLI (nur `ffmpeg`/`libchromaprint-tools`, siehe
`docker/Dockerfile`), aber Python mit dem eingebauten `sqlite3`-Modul:

```bash
docker compose exec mdi python -c "
import sqlite3, datetime
dst = f'/config/mdi-backup-{datetime.datetime.now():%Y%m%d-%H%M}.sqlite3'
sqlite3.connect('/config/mdi.sqlite3').execute(f\"VACUUM INTO '{dst}'\")
"
```

Das erzeugt nur eine Kopie der Datenbank (nicht `secrets/`) — `secrets/`
ändert sich praktisch nie und kann separat/seltener gesichert werden.

**Wann:** vor jedem Upgrade (siehe unten) und zusätzlich auf einem
eigenen, regelmäßigen Zeitplan außerhalb dieser App (Cron/Unraid-
Backup-Plugin o.ä.) — die App verwaltet ihr eigenes Backup nicht selbst,
das bleibt eine Host-Entscheidung.

## 3. Upgrade (Normalfall)

```bash
docker compose pull mdi
docker compose up -d mdi
```

(oder auf Unraid: „Check for Updates" / „Apply Update" im Docker-Tab.)

Der Entrypoint führt `alembic upgrade head` **automatisch beim
Containerstart** aus, bevor der API-Prozess startet (siehe
`docker/entrypoint.sh`, `docker/README.md`) — kein manueller
Migrationsschritt nötig.

**Reihenfolge:** 1) Backup ziehen (Abschnitt 2), 2) pullen/starten,
3) `GET /api/v1/health` prüfen (Version/Build, `database: true`) und die
UI einmal öffnen, bevor man sich auf die neue Version verlässt.

## 4. Rollback (wenn ein Upgrade Probleme macht)

Jedes auf `main` gepushte Image wird zusätzlich zu `:latest` auch mit dem
kurzen Commit-SHA getaggt (`.github/workflows/docker-publish.yml`:
`type=sha,prefix=sha-,format=short`) — das ist der eigentliche
Rollback-Mechanismus, nicht eine von Hand gepflegte Versionsnummer
(`APP_VERSION`/`APP_BUILD` in `backend/app/version.py` wird nicht bei
jeder Änderung angehoben, siehe PROJEKTSTATUS.md).

**Erster Schritt immer:** welches Image lief vorher? `docker inspect
<container> --format '{{.Config.Image}}'` oder im Unraid-Docker-Tab
nachsehen; alternativ in den GitHub-Actions-Läufen
(`gh run list --workflow docker-publish.yml`) den Lauf vor dem
problematischen Push finden und dessen Commit-SHA nehmen.

**Entscheidend für den sicheren Weg: war die seitdem gelaufene Migration
additiv oder destruktiv?**

- **Additiv** (neue Spalte/Tabelle, nichts gelöscht/umbenannt) — bisher
  **jede** Migration in diesem Projekt (siehe Tabelle unten: ausschließlich
  `add_column`/`create_table`/neuer Index). Eine ältere App-Version liest
  einfach die neuen Spalten nicht, funktioniert aber unverändert gegen die
  bereits hochgezogene (neuere) Datenbank. **Reiner Image-Rollback genügt:**

  ```bash
  # in docker-compose.yml das image: auf den alten sha-Tag setzen, dann:
  docker compose pull mdi && docker compose up -d mdi
  ```

- **Destruktiv** (eine künftige Migration löscht/benennt eine Spalte um,
  von der eine ältere Version abhängt) — das ist **noch nie vorgekommen**,
  aber falls doch: ein reiner Image-Rollback ist dann NICHT sicher (die
  ältere App würde gegen ein Schema laufen, das ihr fehlende Spalten
  zeigt). Stattdessen: Container stoppen, Datenbank aus dem Backup von vor
  dem Upgrade zurückspielen (Abschnitt 2), erst danach das ältere Image
  starten. Ein `alembic downgrade <revision>` gegen die *aktuelle* DB ist
  nur dann gleichwertig sicher, wenn die betroffene Migration ihre eigene
  `downgrade()`-Funktion wirklich verlustfrei umkehrt (bei Spalten, die
  zwischenzeitlich befüllt wurden, ist das nicht automatisch der Fall) —
  im Zweifel ist die Wiederherstellung aus dem Backup der verlässlichere
  Weg.

```bash
# nur falls obiger Hinweis zur destruktiven Migration zutrifft UND die
# downgrade()-Funktion für den konkreten Fall geprüft als verlustfrei gilt
# (gleicher Aufruf wie im Entrypoint, docker/entrypoint.sh):
docker compose exec mdi python -m alembic downgrade <ziel-revision>
```

## 5. Migrationskette (Referenz, `alembic history`, neueste zuerst)

| Revision | Vorgänger | Beschreibung | Art |
|---|---|---|---|
| `f1a2b3c4d5e6` | `9715d620a279` | `matches.name_match_fingerprint` → `match_input_signature` umbenannt (methodenneutral) | Spalte umbenannt (Daten bleiben erhalten) |
| `9715d620a279` | `ccc90ce7aecb` | TMDb-Felder auf `media` | additiv |
| `ccc90ce7aecb` | `a3f6c9d1e204` | Tabelle `schedules` + `jobs.triggered_by_schedule_id` | additiv |
| `a3f6c9d1e204` | `e091a69b5777` | Tabelle `fingerprints` (Phase D) | additiv |
| `e091a69b5777` | `80c4b2cfed8d` | fehlende Cascade-Delete-Indizes (`matches.right_file_id`, `group_members.file_id`) | additiv (nur Index) |
| `80c4b2cfed8d` | `ff3cd3e6eb96` | `matches.name_match_fingerprint` (ursprünglich) | additiv |
| `ff3cd3e6eb96` | `30191dd68173` | `matches.name_score` | additiv |
| `30191dd68173` | `c1f32bd4486d` | Titel-/Jahr-/Edition-/Episodenfelder auf `media` | additiv |
| `c1f32bd4486d` | `b421925849ff` | Tabelle `media` (Phase B, Slice 1) | additiv |
| `b421925849ff` | *(Basis)* | Initiales Schema (Phase A) | — |

Die einzige nicht rein additive Migration ist `f1a2b3c4d5e6` (reine
Umbenennung, keine Datenverluste) — alle anderen sind ausschließlich
`add_column`/`create_table`/neuer Index. Reiner Image-Rollback ist nach
heutigem Stand also für jede bisherige Migration sicher, solange das neue
Image nicht bereits selbst inkompatible Annahmen über umbenannte Spalten
trifft (dann gilt Abschnitt 4, "destruktiv").

## 6. Bewusst außerhalb dieses Dokuments

- Backup-Zeitplan/-Rotation auf dem Host (Cron, Unraid-Backup-Plugin) —
  Betreiber-Entscheidung, keine App-Funktion.
- PostgreSQL-Migration (docs/06, Phase E: "optional, falls tatsächlich
  nötig") — eigenes, noch nicht begonnenes Vorhaben.
- Root-Mapping-Assistent für die Ersteinrichtung — eigenes, noch nicht
  begonnenes Phase-E-Teilstück.
