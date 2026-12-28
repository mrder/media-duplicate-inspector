# Unraid-Vorlage (Template Repository)

`media-duplicate-inspector.xml` ist eine fertig ausgefüllte Unraid-
Docker-Vorlage (Repository, Port, Pfade, Variable, `ExtraParams` für
die Sicherheits-Flags aus AGENTS.md: nicht-root, read-only Root-FS,
`cap-drop=ALL`, `no-new-privileges`).

**Einmalig einrichten** — zwei Wege, je nachdem was auf deinem Unraid
läuft:

### Weg A: Direkt ins Docker-Manager-Verzeichnis legen (immer verfügbar, kein Plugin nötig)
Dein Unraid nutzt laut generiertem Befehl bereits den eingebauten
„dockerMan" (`-l net.unraid.docker.managed=dockerman`) — der liest
eigene Vorlagen aus `/boot/config/plugins/dockerMan/templates-user/`.

**Wichtig:** dockerMan erwartet den Dateinamen zwingend als
`my-<Name>.xml` (mit `my-`-Präfix), nicht nur `<Name>.xml` — sonst
wird die Datei ignoriert bzw. eine ältere, automatisch gespeicherte
Vorlage gleichen Namens weiter verwendet. Per SSH:
```bash
curl -L -o /boot/config/plugins/dockerMan/templates-user/my-media-duplicate-inspector.xml \
  https://raw.githubusercontent.com/mrder/media-duplicate-inspector/main/unraid-templates/media-duplicate-inspector.xml
```
Danach die **Add Container**-Seite im Browser neu laden (F5, nicht nur
zurückklicken — die Vorlagenliste wird sonst nicht neu eingelesen) und
unter „Vorlage"/„Template" `media-duplicate-inspector` auswählen —
alle Felder sind vorausgefüllt.

### Weg B: Community-Applications-Plugin „Template Repositories" — entfällt
Unraid hat die Einstellung „Template Repositories" (eine eigene
Repo-URL in Community Applications hinterlegen) **seit Version 6.10.0
komplett entfernt**. Auf aktuellen Unraid-Versionen (getestet: 6.12.x)
gibt es diesen Menüpunkt nicht mehr — nur noch Weg A (direkte
XML-Datei) oder eine echte Listung in der offiziellen Community-
Applications-Liste (siehe unten, „Vorlagen-Update für einen bereits
laufenden Container").

**Vor dem ersten Start trotzdem noch von Hand prüfen/anpassen:**
- Den Beispiel-Scan-Pfad (`/mnt/user/CHANGE_ME_Filme`) auf eine echte,
  read-only gemountete Freigabe ändern.
- Weitere Freigaben (Serien, Fotos, Musik, ...) über „Add another
  Path" nach demselben Muster ergänzen (`/scan/<name>`, Zugriffsmodus
  `Read Only`).
- Appdata-Ordner vorher anlegen und ggf. `chown -R 99:100` setzen,
  passend zu `--user 99:100` in `ExtraParams`.

Voraussetzung: Das Image muss unter `ghcr.io/mrder/media-duplicate-inspector:latest`
öffentlich abrufbar sein (siehe `docker/README.md`, Abschnitt „Fertiges
Image statt lokalem Build").

Das ist eine **eigene, nicht in der offiziellen Unraid Community
Applications gelistete** Vorlage — kein offizielles CA-Review nötig,
dafür aber auch kein automatischer Hinweis auf neue Vorlagenfelder
(siehe nächster Abschnitt). Eine echte CA-Listung wäre ein eigener,
späterer Schritt (Phase E laut `docs/06_ROADMAP_UND_TESTS.md`).

## Vorlagen-Update für einen bereits laufenden Container

Unraid trennt strikt zwischen **Image-Update** (neue Software-Version,
per „Container aktualisieren"/„Check for Updates" erkannt) und
**Vorlagen-Update** (neue/geänderte Felder wie Icon, zusätzliche
optionale Pfade). Ein Image-Update holt **nie** automatisch eine neue
Vorlage nach — Unraid liest beim Bearbeiten eines bestehenden
Containers immer die lokal unter `templates-user/` gespeicherte Kopie,
nicht die aktuelle Version aus diesem Repo. Das ist eine
Unraid-Eigenheit, keine Einschränkung dieser App.

**Um die lokale Vorlage eines bereits laufenden Containers
aufzufrischen** (z. B. nachdem hier ein Icon oder neue optionale Felder
ergänzt wurden), auf dem Unraid-Host per SSH/Terminal denselben Befehl
wie beim Ersteinrichten erneut ausführen (überschreibt nur die lokale
Kopie, keine Auswirkung auf laufenden Container/Daten):
```bash
curl -L -o /boot/config/plugins/dockerMan/templates-user/my-media-duplicate-inspector.xml \
  https://raw.githubusercontent.com/mrder/media-duplicate-inspector/main/unraid-templates/media-duplicate-inspector.xml
```
Danach **Docker-Tab → Container anklicken → „Bearbeiten"** (nicht „Add
Container") öffnen — die neuen Felder sind jetzt da. Einmal unten auf
„Anwenden"/„Apply" klicken, damit auch das Icon in der Container-Liste
übernommen wird (das legt den Container mit denselben Einstellungen
neu an, kein Datenverlust, da Datenbank/Scan-Pfade als Bind-Mounts
außerhalb des Containers liegen).

Erst eine echte Listung in der offiziellen Community-Applications-Liste
würde das vollständig automatisieren (CA zeigt dann auch
Vorlagen-Updates separat von Image-Updates an) — das ist ein bewusst
späterer Schritt, kein Ersatz für dieses manuelle Vorgehen heute.
