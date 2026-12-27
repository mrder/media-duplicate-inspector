# 05 — Webinterface und Bedienung

**V1.1:** Die verbindliche Detailvorgabe für die primäre Dateitabelle, Vergleichsmatrix und Spaltenkonfiguration steht in docs/08_TABELLENVERGLEICH_UND_UX.md. Karten bleiben als alternative Vergleichsansicht. Der mitgelieferte Mockup ist nur eine lokale Designreferenz.

## Gestaltungsziel
Eigenständige, professionelle NAS-/Media-Management-Oberfläche mit hoher Informationsdichte. Dunkelmodus als Default (Anthrazit/Navy, dezente Cyan-Akzente), heller Modus, klare Typografie, gut lesbare Tabellen; keine Kopie eines bestehenden Interfaces. Deutsch als Standard; i18n-fähige Texte. Farbcodes konsistent und zusätzlich Text/Icon, nicht nur Farbe. Keine unnötigen Banner, dekorativen Statistiken oder Fake-Daten. Mobil nutzbar für Status und Prüfung, Desktop für größere Vergleiche.

## Hauptnavigation
- Übersicht
- Scans
- Dateien
- Treffer
- Berichte
- Einstellungen

## Übersicht
Zeigt aus echten Indexdaten: indexierte Dateien, logische Datenmenge, Treffergruppen (nach Kategorie), zuletzt vollständige Scans, offene Reviews, geschätztes logisches Platzpotenzial (nur wenn konkrete Behaltensauswahl vorliegt), Root-/Connector-Status, aktiver Scan. Klare Datumsangaben und Abdeckung. Bei erster Verwendung nur Setup-CTA und leere Zustände; nicht "0 Duplikate" suggerieren, bevor ein Scan abgeschlossen ist.
Ein Speicherchart kann nach Medienart und Wurzel aufschlüsseln, keine doppelte Summierung über überlappende Gruppen.

## Scan-Seite
Linker Bereich Wurzeln, Profil (Inventar, Namen, exakt, Metadaten, Inhalte), Dateitypen, Recursion, Min/Max Size, Ausschlüsse, Schwellen. Root-Browser nur erlaubte Mounts. Rechts Zusammenfassung/Budget und Start-Button. Lastprofil "schonend" voreingestellt. Jobliste mit Stufe, aktiver Root, Dauer, Fortschritt, Fehler, Pause/Fortsetzen/Abbrechen. Warnung bei Vollhash/Videoanalyse und zu erwartender HDD-Last. Fehlender Mount oder RO-Konflikt sichtbar; niemals als leere Bibliothek behandeln.

## Dateien
Serverseitig paginierte Tabelle. Suchfeld für Pfad oder Name, Filter nach Typ, Root, Zeit, Größe, Metadata vorhanden, Fehler, Analysezustand. Spalten Name, Root/relative Pfad, Größe, Typ, technische Kurzmerkmale, letzte Analyse. Klick zeigt Metadaten-Quellen, vollständige Streamdetails, Fingerprintstatus und zugehörige Treffer. Keine Datei direkt öffnen oder herunterladen in V1; Pfad kopieren möglich. Für Bilder optional später lokal generierte, sicher ausgelieferte Miniaturen.

## Treffer — zentrale Seite
Filterleiste mit:
- Medienart (Alle/Filme/Serien/Videos/Bilder/Audio/Sonstige)
- Evidenzklasse (byteidentisch, Hash, Werk-ID, wahrscheinlich, ähnlich, Konflikt, Alias)
- Score und Scoreverfahren (Sliders pro Methode, kein gemischter Schwellenwert)
- Wurzeln / Pfadteil / Dateiname / Jahr
- Mindestgröße, Auflösung, Codec, Ton-/Untertitelsprache, Laufzeit
- Review-Status (Offen, geprüft, absichtliche Variante, kein Duplikat)
- potenzielles logisches Sparvolumen, Datenaktualität
- Nur gleiche Werk-ID, Nur widersprüchliche Metadaten, Suche in ausgewählten Wurzeln
- Optional gespeicherte Filter, Reset, Export mit aktiven Filtern.

Tabelle/Gruppe:
| Titel/Gruppe | Trefferart | Belege | Dateien | Summe | Potenzial | Qualität | Status |
|---|---|---|---|---|---|---|---|
| Interstellar (2014) | Gleiches Werk | Film-ID + Name; Hash verschieden | 2 | 30 GiB | erst nach Auswahl | Variante | Offen |

Sortierung nach logischem Potenzial (unbekannte separat), Name, Größe, Gruppenanzahl, Datum, Score je Verfahren. Fuzzy-Gruppen kompakt; Details zeigen Paarbelege. Bei vielen Kandidaten Hinweis auf Limit, keine vermeintliche vollständige Abdeckung. Kontrastreiche Konfliktanzeige.

## Vergleichsansicht (Detaildrawer oder eigene Seite)
- Oben Titel/Gruppe, Evidenzstatus, direkte Belege und Konflikte, Indexzeit/Analyseversion.
- Darunter pro Datei sehr lesbare Kartenspalten (2–4 auf Desktop, horizontal scrollen bei mehr, mobil untereinander).
- Dateipfad, Größe, Dateityp, Jahr, Titel, Quelle und bestätigte IDs; Unterschiede deutlich hervorheben.
- Technischer Vergleich typabhängig: Video (Auflösung, Codec, HDR/SDR, FPS, Bitrate, Dauer, Sprache, Audio-Kanäle, Untertitel, Edition); Bild (Pixel, Format, Schärfe-/Belichtungsindikatoren soweit vorhanden, EXIF optional); Musik (Artist, Album, Track, Lossless, Bitrate, Kanäle, Sample Rate, Fingerprint).
- Jede Zeile zeigt Quelle oder "Unbekannt" und ob gemessen, aus Tags oder aus Name geschätzt.
- Behaltensprofil wählbar: maximale Qualität, Speicher sparen, kompatible Wiedergabe, benutzerdefiniert. Empfehlungen nur wenn entscheidbare Merkmale vorhanden, sonst "nicht eindeutig".
- Hypothetische Auswahl "Diese Version bevorzugen" (eine oder mehrere behalten). Summe und logisches Sparpotenzial neu berechnen. Bei Hardlink/Alias/physischem Unwissen klar kennzeichnen. Keine Medienaktion auslösen.
- Aktionen: "Als geprüft markieren", "Absichtliche Variante", "Kein Duplikat", "Notiz speichern", "Metadaten erneut analysieren", "Inhaltsprobe vergleichen" (wenn Phase implementiert). Nur Änderungen im App-Index.
- Keine Schaltfläche für Löschen, Verschieben oder automatische Bereinigung.

## Einstellungen
Scan-Wurzeln, Limits, Default-Excludes, Jobplanung (später), Fuzzy-Schwellen/Algorithmen, Qualitätsprofile, Jellyfin/Pfad-Mapping, spätere Connectoren, Sprache/Theme, Benutzer, Appdata/Cache-Status. Connector testet nur konfigurierte URL. Secrets-Felder Write-only, nach Speichern maskiert. Bei ausgehenden Metadaten-Requests explizite Aufklärung/Aktivierung.
Einstellung für Schätzung: GiB/TiB oder dezimale GB/TB, Labels konsistent.

## Berichte
Letzte Scans, Fehler und Trefferänderungen. Aktive Filter exportieren; optional Summary plus Detailzeilen. Export zeigt Datum/Root/Version und ob Analyse abgeschlossen. Status bzw. Notizen erhalten. Keine sensitive GPS-EXIF- oder Schlüsselwerte im Standardexport. Preview für HTML/CSV, Datei lokal herunterladen (nur Report).
## Tests der Bedienung
Keyboard-Navigation, Fokus, Labels, ausreichender Kontrast, responsive Tabellen, Fehler/Loading/Empty; nachvollziehbare Scoring-Texte; prüfen, dass UI tatsächlich API ruft und keine Demo-Zahlen im Livebetrieb ausgibt.
