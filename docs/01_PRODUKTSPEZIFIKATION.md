# 01 — Produktspezifikation

## Problem und Ziel
Medien können doppelt vorliegen: byteidentische Kopien, Filme mit unterschiedlichen Release-Namen und Codierungen, Fotos in unterschiedlichen Auflösungen und Songs als MP3/FLAC. Ein reiner Dateinamen- oder Größenvergleich reicht nicht. Nutzer möchte große, heterogene Unraid-Speicher durchsuchen, gefilterte Treffer ansehen, Qualität vergleichen und Speicherpotenzial erkennen. V1 verändert keine Mediendatei.

## Nutzerrollen
- Admin: Scan-Wurzeln innerhalb vorhandener Docker-Mappings wählen, Einstellungen, APIs, Jobs, Trefferbewertung und Berichte.
- Viewer: erlaubte Ergebnisse ansehen/exportieren; keine Änderungen an Einstellungen, Scan-Wurzeln oder Jobs.
- Lokaler Betrieb, ein Admin genügt im MVP. Pfadzugriffe und Exporte authentifizieren. UI legt keine Host-Mounts selbst an.

## Suchprofile
| Profil | Umfang | Belastung |
|---|---|---|
| Inventar | Name, Größe, Zeit, Typ; inkrementelle DB | Niedrig |
| Schnell / Namen | Inventar + normalisierte Titel und Kandidaten; keine vollständigen Medienreads | Niedrig |
| Exakte Duplikate | Größencluster + Teilhash + Vollhash; optional Bytevergleich | Variabel, HDD-leselastig |
| Metadaten | Dateitags, technische Streams, lokale NFOs, optionale Jellyfin-Daten | Moderat |
| Inhaltsvergleich | Bilder-pHash, Video-Frames, Audio-Fingerprints auf Kandidaten; optionale erweiterte Suche | Hoch, bewusst aktivieren |

Profile kombinierbar. Automatische vertiefte Analyse nur innerhalb konfigurierter Budgets und explizit gewähltem Profil; Job kann aus der Vergleichsansicht für einzelne Kandidaten gestartet werden.

## Scan-Wurzeln
- Beliebig viele freigegebene Verzeichnisse (Filme, Serien, Fotos, Musik, Dokumente, Downloads, externe Laufwerke) via Docker-Mappings unter /scan.
- Benutzer wählt eine oder mehrere Wurzeln und optional Unterordner; rekursiv an/aus, Include/Exclude-Globs, Erweiterungen, Größen- und Zeitfilter, Auswahl pro Scan-Profil.
- Vorschau: Verfügbarkeit, realer Containerpfad, Benutzerhinweis auf Hostpfad, geschätzte Dateianzahl soweit bekannt.
- Gleiche Wurzel nicht zweimal scannen; überlappende Wurzeln erkennen, Unraid-Alias-Regel prüfen.
- Per Scan Inventar aktualisieren statt gesamten Bestand bei jeder Suche neu einzulesen.
- Standard-Ausschlüsse: appdata, system, domains, VM-Images, .git, Papierkorb, temporäre Dateien und incomplete; Wurzel-Capability/Policy prüfen, auch bei individuell benannten Docker/VM-Pfaden. Archive nicht entpacken und Disk-Images nicht mounten. Backup-Wurzeln standardmäßig separater Vergleichsbereich; doppelte Sicherungen können absichtlich sein.

## Unterstützte Typen
- Allgemein: beliebige reguläre Dateien (Hash und Name), auch unbekannte Dateiendung. Keine Inhaltsausführung.
- Film/Video: MKV, MP4/M4V, AVI, MOV, WEBM, TS; bekannte weitere Typen als erweiterbare Allowlist.
- Serien: zusätzlich Serienname, Staffel, Episode(n), Mehrteiler, Specials; verschiedene Episoden nicht als Duplikate klassifizieren.
- Bilder: JPEG, PNG, WebP, TIFF, BMP; HEIC/RAW/GIF/AVIF abhängig von Decoder und Format, animierte Dateien ausdrücklich unterscheiden.
- Musik/Audio: MP3, FLAC, AAC/M4A, OGG/OPUS, WAV, ALAC; Tags, Dauer, technische Streams und später Fingerprints.
- Dokumente und Archive: allgemeiner Dateivergleich; optische Dokumentanalyse nicht V1.

## Ergebnisarten (separate Facetten)
1. Byteidentisch verifiziert.
2. Vollhashgleich (starker Hinweis auf identische Bytes).
3. Gleiches Werk / gleiche Aufnahme (Provider-ID bzw. starke semantische Evidenz).
4. Wahrscheinlich gleiches Werk (Titel, Jahr, Laufzeit, Tags).
5. Ähnlicher Inhalt (perzeptuelle Analyse), ggf. nur Teiltreffer.
6. Unsichere Namensähnlichkeit.
7. Konflikt / bewusst unterschiedliche Fassung.
8. Derselbe physische Dateieintrag (Hardlink oder belegter Alias), kein Platzpotenzial als zusätzliche Kopie.

Ein Paar darf mehrere Evidenzen haben. Mismatch sichtbar, keine künstliche Prozentaddition. Ein Remake, ein anderes Album, eine andere Episode oder ein Director's Cut sind relevant verschiedene Werke bzw. Fassungen; nicht pauschal als überflüssig werten.

## Kernnutzerablauf
1. Login, Dashboard mit Indexstand und fehlenden Quellen.
2. Scan anlegen: Wurzeln, Typen, Profil, Schwellen, Ressourcenlimits; Quelle nur lesend.
3. Live-Fortschritt: Dateien/Bytes, aktuelle Phase, Fehler/Timeouts, Pausieren/Fortsetzen/Abbrechen.
4. Gruppen- oder Paarliste; filterbar nach Typ, Evidenz, Score, Pfad, ID, Qualität, Größe, Status.
5. Gruppe öffnen, Merkmale nebeneinander anschauen; vorhandene Datei- und Metadatenkonflikte sehen.
6. Kandidaten einzeln nachanalysieren und als geprüft, absichtliche Variante, kein Duplikat oder offen markieren; Notiz. Keine Löschbuttons.
7. Gefilterten Bericht als CSV/HTML, optional JSON exportieren. Nur für geprüfte Auswahl geschätzte Speicherersparnis ausweisen.
8. Nächster Scan übernimmt Dateiindex, aktualisiert veränderte Dateien, prüft alte Bewertungen auf Änderung.

## Optional und später
- Terminierung, Berichtsverlauf, Benachrichtigung über neue Treffer.
- Jellyfin, Radarr, Sonarr, externe Filmdatenbank, MusicBrainz.
- Visueller Medienvergleich und Fingerprints, optionale Bild-/Audio-Qualitätsmessung.
- API für eigene Automationen; lokal gespeicherte Filtersets/Presets.
- Optionaler lokaler Worker für Embeddings nur nach Bedarf, niemals Voraussetzung. Keine externe KI-Pflicht.
- Keine Quarantäne/Löschung in V1; eine solche Funktion braucht separate Sicherheits- und UX-Spezifikation.
