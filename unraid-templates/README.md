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

### Weg B: Community-Applications-Plugin „Template Repositories" (falls installiert)
1. Unraid-WebUI → **Docker**-Tab → **„Template Repositories"**
   (unten auf der Docker-Seite, nur sichtbar mit installiertem
   Community-Applications-Plugin).
2. URL eintragen:
   ```
   https://github.com/mrder/media-duplicate-inspector
   ```
3. Speichern. Unraid liest `unraid-templates/*.xml` aus diesem
   öffentlichen Repo automatisch ein, genau wie bei Weg A.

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
funktioniert aber genauso wie eine CA-App, sobald das Template-Repository
hinterlegt ist. Eine echte CA-Listung wäre ein eigener, späterer Schritt
(Phase E laut `docs/06_ROADMAP_UND_TESTS.md`).
