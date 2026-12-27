# 08 — Tabellenvergleich und Bedienkonzept (Erweiterung V1.1)

Dieses Dokument ergänzt 05_WEBINTERFACE.md verbindlich. Die Tabellenansicht ist kein optionales späteres Extra, sondern eine primäre Arbeitsansicht. Die Kartenansicht bleibt erhalten. Der beiliegende HTML-Prototyp ist eine interaktive lokale Designreferenz mit fiktiven Daten, keine fertige Anwendung und kein Implementierungscode für Backend/Authentifizierung.

## Zwei unterschiedliche Tabellen für unterschiedliche Aufgaben

### A. Trefferliste / Dateiübersicht (Dateien als Zeilen)
Standardansicht: Treffergruppen als aufklappbare Kopfzeile, unter jeder Gruppe einzelne Dateien. Im Gruppenkopf Klassifikation, Evidenz, Konflikte, Anzahl, Summe logischer Bytes, Review-Status und Potenzial, sofern eine Behaltensauswahl vorliegt. Keine Gruppenmetrik als Dateimetadatum ausgeben. Option "Flache Liste" für alle Dateien bzw. ausgewählte Gruppe; Filter auf Datei- und Gruppenebene unterscheiden. Wenn eine Datei zu einem Filter passt, ist der Modus "nur passende Dateien" oder "passende Gruppen vollständig" explizit wählbar. Kein Verschleiern weiterer Varianten.

| Spaltengruppe | Spalten (Auswahl) |
|---|---|
| Auswahl und Identität | Checkbox, Dateiname vollständig, normalisierter Titel, Medienart, Erweiterung, Jahr, Werk/Album/Serie/Staffel/Episode, Edition |
| Speicher | Root / Freigabe, vollständiger relativer Pfad, optional angegebener Host-Pfad, Größe logisch, belegte Bytes soweit verlässlich, Erstell-/Änderungsdatum, Hardlink/Alias-Indikator |
| Technische Qualität Video | Auflösung, FPS, Codec, Bitrate, HDR/SDR, Bitdepth, Dauer, Tonsprachen, Audio-Codec und Kanäle, Untertitelsprachen |
| Technische Qualität Bild | orientierte Pixelbreite/-höhe, Format, Bitdepth, Alpha, Animation, Schärfe-/Belichtungsindikatoren soweit gemessen |
| Technische Qualität Audio | Codec, Lossless/Lossy/Unbekannt, Bitrate, Sample Rate, Bitdepth, Kanäle, Dauer, gemessene Lautheit/Clipping, Analyseumfang |
| Semantische Metadaten | Titel, Jahr, IMDb/TMDb/TVDb (mit Entity-Typ), Artist, Album, Track, MusicBrainz Recording-/Release-ID, Quelle(n), Konfliktstatus |
| Trefferbelege | Evidenzklasse, Namensscore, Inhaltsfingerprint-Score je Verfahren, Hash-/Bytegleichheit, Score-Abdeckung, letzte Analyse, Status/stale |
| Bewertung | Offen/geprüft/absichtlich/kein Duplikat, hypothetisch bevorzugte Datei(en), Notiz |

Standardspalten (Desktop): Dateiname, Speicherort, Qualität/Format (typspezifisch), Größe, Metadaten-Kurzinfo, Trefferbeleg, Review. Checkbox und Dateiname beim horizontalen Scrollen nach Möglichkeit fixiert. Pfade niemals nur unlesbar abgeschnitten: Tooltip mit vollständigem Pfad, Klick zum Kopieren, Detailansicht; keine Ausführung des Pfads. Lange Werte visuell kürzen, vollständige Werte in Details/Export. Zahlen rechtsbündig und mit konsistenten Einheiten. "Unbekannt", "Nicht analysiert", "Nicht anwendbar" und "Fehler" voneinander unterscheiden.

### B. Vergleichsmatrix (Merkmale als Zeilen, ausgewählte Dateien als Spalten)
Aus mindestens zwei ausgewählten Dateien (auch gruppenübergreifend, wenn Benutzer dies bewusst will) eine Vergleichsmatrix öffnen. 2–6 Dateien gleichzeitig als Richtwert; scrollbare Spalten, fixierte Merkmalsspalte und Dateikopf. Bei unterschiedlichen Medienarten nur gemeinsame Merkmale plus gruppierte typspezifische Sektionen; unpassende Werte als nicht anwendbar. Kartenmodus bleibt als Alternative verfügbar. Kein automatischer Gewinner aus einer einzigen Eigenschaft.

Matrix-Sektionen:
1. Identität: Titel, Jahr/Aufnahme, Locale/Edition, Provider-ID und Ursprung.
2. Speicher: Root, Pfad, Name, Dateigröße, belegte Bytes falls zuverlässig, Zeit.
3. Technische Eigenschaften: Medienart-spezifische Felder aus obiger Liste.
4. Metadatenquellen: lokale Tags/NFO, Jellyfin, externe Anbieter, Rohwerte bei Bedarf. Herkunft per Zelle einsehbar.
5. Evidenz: direkter Paarvergleich zum gewählten Referenzeintrag; Score, Hash, Fingerprint, Konflikte, unsichere/fehlende Werte, letzter Analysezeitpunkt. Keine Gruppen- oder Referenzwerte als scheinbar individuelle Gewissheit darstellen.
6. Bewertung: Vergleichsprofil, Begründung und Präferenzen, hypothetische Mehrfachauswahl "behalten".

Unterschiede mit Hintergrund/Marker plus Text (barrierearm), keine automatische Rot-Grün-Bewertung: abweichend ≠ schlechter. Schalter "Nur Unterschiede" blendet identische Merkmale aus, lässt aber kritische Konflikte und unbekannte Werte sichtbar. Referenzdatei explizit wählbar. Einzelne Qualitäten nebeneinander; Up-/Downscaling und Sprache/Edition nicht als Gewinner erfinden. Sortierung der Vergleichsspalten durch Nutzer. Beispiel: 4K gegen 1080p führt zu Auflösungsunterschied; wenn beide gleiche Film-ID haben, ist dies eine Variante, kein exakter Duplikatbeweis.

## Filter, Spalten und Nutzung großer Tabellen
- Globale Suche über sichtbare und ausgeblendete indizierte Textfelder (Name, Titel, Pfad, ID, Interpret); Suchbegriff, aktive Filter und Trefferanzahl sichtbar.
- Facetten für Medienart, Wurzel/Speicherort, Trefferart, Review-Status, unterschiedliche Qualitätsstufen, Größe (min/max), Jahr, Auflösung, Video-/Audiocodec, Sprache, Analysezustand. Optional Größe pro Datei vs. Gruppe ausdrücklich getrennt. Namens- und Fingerprint-Score werden je Verfahren gefiltert, nicht ungeprüft vermischt.
- Sortieren nach Name, Pfad, numerischer Größe/Auflösung/Laufzeit, Filmjahr, Score je Verfahren, Datum, Review, logischem Gruppenpotenzial; stabile Sortierung und Nullwerte ans Ende. Gruppenreihenfolge und Dateireihenfolge getrennt.
- Spaltenauswahl: vorgefertigte Ansichten Standard, Technisch, Metadaten, Speicher, Vollständig; individuelle sichtbare Spalten, Reihenfolge, Breite, Dichte, bevorzugte Ansicht lokal pro Benutzer speichern. Reset verfügbar. Tastaturzugängliche Alternative zu Drag-and-drop.
- Auswahl: einzelne Datei, alle aktuell sichtbaren Dateien einer Gruppe oder Seite. Auswahl über Filter/Pagination hinweg sichtbar; ausdrücklich unterscheiden "Seite auswählen" vs. "alle gefilterten Ergebnisse". Keine automatisch versteckten Kandidaten. Servervalidierte Datei-IDs; bei stale Daten vor Hypothese/Export sichtbar warnen.
- Für große Bestände serverseitige Pagination, Cursor/stabile Sortierung, ggf. virtualisierte Zeilen. Keine 100.000 Zeilen im Browser laden. Gruppenköpfe lazy expandieren, Zähler korrekt aus API. Für mobilen Bildschirm Fokus auf Name/Größe/Evidenz und horizontal scrollbare technische Details.
- Exporte: aktuelle Filter und Auswahl (nicht nur gerade geladene Seite), optional sichtbare Spalten oder vollständige strukturierte Details. CSV pro Datei (group_id + file_id + Evidenz), Paarvergleich/Matrix als eigener HTML/CSV/JSON-Bericht. Keine Doppelzählung. Exporte enthalten Zeit/Indexstand und kennzeichnen unbekannte Werte. Excel-Sicherheit aus 04 beachten.
- Nächste/letzte geprüfte Gruppe und Review-Historie zur effizienten Bereinigung im Kopf (keine Medienlöschung).

## Primärer Arbeitsablauf
1. Trefferseite → Filter auf Filme und gewünschte Freigaben.
2. Gruppe ausklappen → Dateinamen, Pfade, Qualität, Größe und IDs sehen.
3. Zwei oder mehr Dateien auswählen → Vergleichsmatrix öffnen.
4. "Nur Unterschiede" aktivieren, optional Referenz und Qualitätsprofil setzen.
5. Metadatenquelle/Evidenz prüfen, einzelne fehlende Werte gezielt analysieren.
6. Hypothetisch behalten oder als absichtliche Variante / Fehlzuordnung markieren. Potenzial wird logisch berechnet, reviewed vs. offen getrennt.
7. Exportieren, nächste Gruppe. Keine Dateiänderung durch einen Klick.

## Akzeptanztests (zusätzlich zu 06)
- Primäre Tabellenansicht zeigt die tatsächlichen API-Daten, keine statischen Demo-Werte.
- Sortierung 2 GiB vor 10 GiB numerisch; Filter/sortierte Pagination ohne doppelte oder fehlende Zeilen.
- Spaltenauswahl, Reset und gespeicherte Präferenzen funktionieren, vollständiger Pfad bleibt erreichbar.
- Zwei aus einer Gruppe und optional drei oder mehr Dateien vergleichen; wechselnde Referenz und Differenzfilter korrekt. Unterschiedliche Typen, unbekannte/conflicting Werte klar.
- Tastatur: Navigation, Filter, Spaltenauswahl, Aufklappen, Vergleich, Fokus und Schließen. Mobil: kein globaler Seitenscroll durch breite Tabelle; Tabelle hat eigenen horizontalen Scroll.
- Kontrollierte Review-Aktion bleibt hypothetisch; App verändert keine Mediendatei.
- Filter-Export enthält alle gefilterten Treffer (nicht allein eine Seite), Auswahl exakt, Quelle/Zeit nachvollziehbar.
- Realistische leere, ladende, Fehler- und stale-Zustände sowie sehr große Gruppen testen; Demo ausdrücklich getrennt halten.

## Designreferenz
prototype/MDI_Tabellenansicht_Mockup.html lässt sich ohne Server im Browser öffnen. Sie demonstriert Filterung, ausklappbare Gruppen, Spaltenpresets, Sortierung, Auswahl, Detailmatrix und einen Unterschiede-Schalter an synthetischen Beispielen. Das Layout ist eine Vorlage, keine pixelgenaue Designpflicht. Implementierung soll responsive, zugänglich, schnell, vollständig API-gestützt und ohne Demo im Livebetrieb sein.
