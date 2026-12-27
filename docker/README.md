# Docker — lokaler Probelauf (Entwicklung/Test)

Dieses Verzeichnis enthält den Build für das Produktions-/Testimage
(`Dockerfile`) und ein Entwicklungs-Setup zum lokalen Ausprobieren.
`examples/compose.example.yml` im Repo-Root bleibt die Unraid-Vorlage
("NICHT direkt startfähig") — für echte Freigaben/PUID/PGID siehe dort
und `docs/03_ARCHITEKTUR_UND_UNRAID.md`.

## Lokaler Testlauf (auf einem Host mit Docker)

```bash
# 1) Synthetische Testdateien anlegen (keine echten Mediendateien,
#    siehe AGENTS.md "Testmedien synthetisch generieren")
./docker/dev/generate_fixtures.sh

# 2) Bauen und starten. MDI_UID/MDI_GID an den aufrufenden Host-User
#    anpassen, sonst kann der Container evtl. nicht nach
#    docker/dev-data/config schreiben (Appdata-Volume).
MDI_UID=$(id -u) MDI_GID=$(id -g) docker compose up --build
```

Danach:
- UI/API unter http://localhost:8788
- Einmaliger Setup-Token: `docker/dev-data/config/secrets/bootstrap_token`
- Scan-Wurzel im UI anlegen, Container-Pfad `/scan/filme` (read-only
  gemountet aus `docker/dev-data/scan/filme`)

`docker compose down` stoppt den Container wieder; `docker/dev-data/`
ist in `.gitignore` ausgeschlossen (enthält DB/Secrets/Testdateien).

## Sicherheitsrelevante Defaults (siehe AGENTS.md Abschnitt 2)

- Nicht-root-User im Image (`MDI_UID`/`MDI_GID`, Default 1000:100).
- `read_only: true` + `/tmp` als begrenztes `tmpfs` im Compose-Setup.
- `cap_drop: ALL`, `no-new-privileges:true`.
- Kein Docker-Socket, kein Gerätezugriff, kein privilegierter Modus.
- Quell-Mounts (`/scan/...`) immer `:ro`.
- `alembic upgrade head` läuft beim Containerstart (Entrypoint), bevor
  der API-Prozess startet; kein manuelles Schema-Setup nötig.

## Bekannter Stand / Einschränkung

Der Docker-Build und -Startprobe (`docker build` / `docker compose up`)
wurden **in dieser Entwicklungsumgebung nicht ausgeführt**: Hier steht
keine Docker-CLI zur Verfügung (`docker --version` → command not
found). Dockerfile und Compose-Dateien wurden sorgfältig gegen die
tatsächliche Backend-/Frontend-Struktur und die getesteten
Abhängigkeitsversionen geprüft, aber ein echter Build/Start auf einem
Docker-fähigen Host (z. B. dem Unraid-Server oder einer lokalen Docker-
Installation) steht noch aus und sollte vor einem Release nachgeholt
werden. Siehe PROJEKTSTATUS.md.
