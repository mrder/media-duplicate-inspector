# 02 — Erkennung, Metadaten, Qualität

## 1. Evidenz statt einer magischen Prozentzahl
Drei unabhängige Achsen:
- **Evidenz der Identität:** exakte Bytes, Hash, Werk/Recording-ID, semantisch, perzeptuell, Name. Art, Quellen, Konflikte, Messwerte, Zeit und Algorithmusversion speichern.
- **Ähnlichkeitsindex:** 0–100 skalierte Heuristik pro Vergleichsart, keine statistische Sicherheit; unbekannt = null. 100 Namenpunkte sind nicht 100 % identischer Inhalt.
- **Qualität und Varianten:** technische Merkmale und Präferenzen; andere Fassungen können gleichwertig sein.

Darstellung: "Dateiinhalt identisch (vollständig verglichen)" einziges echtes 100%-Identitätslabel. Voller SHA-256 gleich: "Vollhash identisch", praktisch sehr starke Evidenz, nicht gleichbedeutend mit unabhängigem Bytevergleich. Gleiche IMDb/TMDb-ID: "Gleiches Filmwerk laut Metadaten", keine Aussage über Frames, Schnitt, Tonsprache oder Qualität. Gleiche Tags/Codec/Laufzeit allein reichen nicht. Bei widersprechenden IDs trotz gleichen Namens Konflikt. Fehlende ID ist kein Gegenbeweis.

## 2. Schrittweiser Scan
### Stufe 0: Inventar
Reguläre Dateien streamend entdecken, stat (size, mtime_ns, ctime soweit sinnvoll, dev/inode/nlink soweit zuverlässig), erweiterte Dateityperkennung bei Bedarf; kein Lesen großer Dateien im Schnellprofil. Cache-Key enthält root/relative Pfad, Stat-Signatur, Analyseversion. Vor/nach Analyse stat prüfen; veränderte Dateien erneut einplanen. Manuelle Erzwingung bei ungewöhnlich unveränderten Timestamps. Fehler pro Datei, nicht gesamter Scanabbruch.

### Stufe 1: Kandidaten
- Exakte Duplikate: gleiche Größe; leere Dateien separat kennzeichnen. Bei Kandidaten SHA-256-Teilhash über erste/letzte z. B. 64 KiB (für kleine Dateien nicht doppelt); gleicher Teilhash ist nur Kandidat. Anschließend SHA-256 über gesamten Inhalt streamen. Bei Bedarf vollständigen Paar-Bytevergleich hinzufügen. Fehler/Timeout nie als Hashgleichheit bewerten.
- Titel normalisieren via Unicode NFKC, casefold, Trennzeichen, Umlaute/Diakritika als alternative Suchform; Rohname immer erhalten. Jahr mit Vorsicht (z. B. Filmtitel "1917", "2001") erkennen, bevorzugt strukturierte Klammern/NFO. Release-Tokens (1080p, 2160p, WEB-DL, BluRay, HDR, x265, German, DL, Gruppenkennung) nur aus klaren Release-Segmenten/Ende entfernen; keine beliebigen Zahlen, Roman Numerals, Fortsetzungen, Titelwörter oder Editionsmarker abschneiden. Extrahierte Edition/Ton/Qualität als zunächst unbestätigt getrennt speichern. Elternordner als weitere Titelhypothese, nicht blind übernehmen.
- Indizes: normalisierter Titel, Token/TRIGRAM (z. B. SQLite FTS5 falls verfügbar oder invertierter Tokenindex), Jahrband, Medienart, Provider-ID, Dauerbucket; Kandidaten begrenzen, Top-K pro Datei konfigurierbar, Limits in UI berichten. Kein globaler O(n²)-Vergleich.
- Namen per RapidFuzz z. B. Ratio + Token-Sort/Set als getrennte Features. Reihenfolge/kurze Titel/Fortsetzungen beachten, kein token_set-only Vergleich; "Film" vs. "Film 2" negativ gewichten.
- Vorab-Einstellung: Namensscore ab 70 Kandidat, ab 90 starker Hinweis. Nie alleine Werkidentität bestätigen. Konflikte von Jahr (wenn zuverlässig), Medienart, Episodennummer, Provider-ID, Edition und Dauer explizit abwerten oder eigene Fassungs-Klasse.
- Serien: Staffel/Episode aus SxxEyy bzw. xx×yy und NFO/Provider ermitteln; Mehrfachepisoden, absolute Anime-Nummerierung, Specials als unsicher getrennt. Nur gleiche Serien-ID + gleiche eindeutige Episode stark; Film- und Serien-Crossmatches nicht automatisch.

### Stufe 2: Technische und semantische Metadaten
| Typ | Technische Merkmale | Semantische Merkmale |
|---|---|---|
| Video | Dauer, Container, Auflösung, DAR, FPS, Codec, Bitrate (Quelle/Einheit), Bitdepth, Farbraum/Transfer, HDR-Hinweise, Audio-/Untertitelstreams, Sprache, Kanalzahl, Disposition | Titel, Jahr, Edition, Serie/Staffel/Episode, IMDb/TMDb/TVDb-IDs |
| Bild | Pixelmaße nach EXIF-Orientierung, Format, Bitdepth soweit vorhanden, ICC, Alpha, Animation, Dateigröße | EXIF Zeit/Modell (optional), XMP/IPTC, Titel, ggf. Aufnahme-IDs |
| Audio | Dauer, Codec, Sample Rate, Bitdepth soweit vorhanden, Kanäle, Bitrate, verlustfrei/verlustbehaftet/unklar, Tags | Titel, Interpret, Album, Track/Disc, ISRC, MusicBrainz Recording-/Release-ID |
| Sonstige | Dateityp, Größe, Zeit, Hash | Dateiname, Pfad; keine abgeleiteten Medienwerte |

ffprobe JSON (format+streams, bounded time/output) für Audio/Video, Pillow für Bilder inkl. Größenlimits, optional ExifTool lesend für tiefere Tags. Lokale .nfo neben Datei bzw. Filmordner mit sicherem XML-Parser ohne XXE/DTD/Netz. Keine beliebigen HTML-Skripte aus Metadaten rendern. NFO/Tags/Name können falsch oder widersprüchlich sein. Quellenwerte getrennt aufbewahren. Berechnete Bitrate kennzeichnen (Dateigröße/Dauer ist Gesamtbitrate mit Overhead, nicht automatisch Videobitrate). HDR anhand Transfer/Metadaten erkennen, Dolby Vision nur bei belegtem Signal; unbekannt statt erfunden. Coverbild-Streams nicht als primäres Video interpretieren.
- Jellyfin: Items read-only paginieren; ProviderIds, Pfade, Laufzeit/Dauer, MediaSources/MediaStreams soweit API liefert. Eindeutige Übersetzung zwischen Jellyfin-Containerpfad und Scan-Wurzel; kein Match nur über Basename. Alle unterschiedlichen MediaSources berücksichtigen, nicht remote stream/Transcode-URLs. Provider-Namespace + Entity-Typ + ID normalisieren (TMDb Film ≠ TV, Recording ≠ Release). Mehrere IDs derselben Filmdatei können von unterschiedlichen Quellen widersprechen.
- Optional: Radarr/Sonarr-Film-/Episoden-ID und Pfadmapping, TMDb für nicht identifizierte Titel, MusicBrainz für Musik. Suche mit minimal erforderlichen Metadaten und aktivierter Zustimmung. Kandidaten bei Mehrdeutigkeit manuell bestätigen; keine aggressive automatische Zuweisung. Cache, Rate-Limits, Timeouts, Retry/Backoff, offline weiter nutzbar. Keine Posts/Deletes.

### Stufe 3: Inhaltsfingerprints (vertieft und optional)
- Bilder: EXIF-Orientierung berücksichtigen, standardisiert verkleinern; pHash/dHash, Hamming-Distanz, Algorithmus/Parameter speichern. Varianten (Resize, JPEG) gut, Crops/Rotation/farbverschobene Bilder schwieriger. Bild-ID nicht aus EXIF-Datum ableiten. Mehrseiten/Animation gesondert markieren; ein Frame belegt nicht gesamten Inhalt. Optional später robustere Crop- und Featureanalyse.
- Video: FFmpeg lokale Frames mit z. B. 8–16 gleichmäßig verteilten Zeitfenstern entnehmen, Start/Ende/Schwarzbilder/Letterbox prüfen, pHash pro verwertbarem Frame. Vergleich relativ zur Laufzeit plus optionale Zeitversatzsuche, genügend passende Fenster und Verteilung verlangen. Decoderlimits, Threadlimit, Timeout, Abbruch. Vorspann, Trailer, gemeinsame Szenen/Intros und unterschiedlich geschnittene Versionen können Teiltreffer sein. Keine Behauptung bytegenauer Identität. Sampling-Parameter in Resultat anzeigen; bei stärker abweichender Laufzeit separate Variantengruppe. Vollständiger dekodierter Vergleich nur extra, teuer, ebenfalls kein Bytevergleich.
- Audio: Chromaprint/fpcalc lokal für Identifikation weitgehend gleicher Aufnahmen; Länge der analysierten Passage dokumentieren, Segment-/Offsetabgleich implementieren und empirisch testen. Tag-, Fingerprint- und Laufzeitkonflikte anzeigen. Remaster/Live/Remix/anderes Mastering können abweichen; dieselbe Aufnahme ist keine identische Datei. Keine Fingerprint-Uploads ohne ausdrückliche Option.
- Ähnlichkeitssuche ohne Namenshinweis: optional indexierte pHash-Distanzen (BK-Tree/Mehrband-Index), Dauerbuckets/Frame-/Audio-Fingerprint-Kandidaten; hohe Belastung bewusst starten. Test Recall an synthetischen Veränderungen; keine all-pairs über gesamte Bibliothek.
- Keine Medieninhalte an externe KI zur Analyse übertragen. Optional lokale ML-Erweiterung nur später, mit Modellname/Version und eigenen Ressourcenlimits.

## 3. Scoring-Startwerte (zu kalibrieren)
Unabhängige Belege nicht künstlich hochaddieren. Ein exemplarischer Kandidatenscore für Film ohne zuverlässige ID: 0.60 Titel + 0.20 Jahr + 0.20 Dauer. Jahr 100 bei gleichem bestätigtem Jahr, 50 bei ±1 Jahr, sonst Konflikt; Dauer 100 bei ≤2 % Abweichung, 60 bei ≤5 %, sonst ggf. Fassung/Teiltreffer. Nur über vorhandene Features normieren und tatsächliche Evidenzabdeckung 0–100 gesondert zeigen; fehlen Jahr und Dauer, bleibt Kategorie "Namenshinweis". Ähnlichkeitsindex nicht als Wahrscheinlichkeit darstellen. Edition/ID/Episode-Konflikte überschreiben automatische starke Einstufung; gleiche vertrauenswürdige ID begründet Werk, nicht Byteidentität. Perzeptuelle Scores pro Algorithmus getrennt und nicht direkt mit Namensscores vergleichen. Schwellen pro Medienart konfigurierbar, Versionierung.
Gruppen über exakte Hashes oder eindeutige IDs stabil bilden. Fuzzy-Gruppen nicht blind transitiv vereinigen (A≈B, B≈C, A≠C); jedes Mitglied braucht Beleg zum Referenzeintrag oder getrennte Kandidatenpaare.

## 4. Qualitätsbewertung — messbar vs. geschätzt
Qualität beschreibt Nutzwert, nicht Identität. Keine einzelne absolute Rangfolge für alle Typen. Mehrere konfigurierbare Behaltensprofile mit Kriterien; fehlende Werte führen zu "nicht vergleichbar" für das jeweilige Kriterium. Zeige Vor-/Nachteile pro Datei und warum sie ggf. bevorzugt wird.

**Video:** Auflösung, Bildrate, Codec, zuverlässige Bitrate, HDR/SDR, Bitdepth, Tonsprachen, Audio-Codec/-Kanäle, Untertitel, Laufzeit/Edition. 4K ist nicht zwingend besser als sauberer 1080p-Encode; höhere Bitrate ist über Codecs hinweg nicht direkt vergleichbar. Fehlende bevorzugte Tonsprache oder falscher Schnitt kann Qualitätsempfehlung überstimmen. Optional auf Stichproben Schwarzbild-/Unschärfe-/Artefaktindikatoren, als Heuristik markieren. VMAF/SSIM nur mit sinnvoll ausgerichteter echter Referenz und validiertem Verfahren, nicht als absoluter Qualitätswert ohne Original.

**Bilder:** orientierte Pixelzahl, tatsächliches Format, ggf. Kompression/Bitdepth, Transparenz, EXIF-Erhalt. Optional normalisierte Schärfe (Varianz Laplace), Belichtung/Clipping, Rauschindikator für Vergleich ähnlicher Bilder. Upscaling, künstlerische Unschärfe und künstliche Schärfung können täuschen. Keine automatische "beste Aufnahme".

**Audio:** Lossless/Lossy-Format, Sample Rate, Kanäle, Bitdepth soweit verfügbar, Bitrate; FLAC ist nicht Beweis für lossless Quelle (MP3→FLAC möglich). Optional gemessene Lautheit LUFS, True Peak, Clipping und Dynamik-Indikatoren aus lokal decodierten Samples (Messumfang kennzeichnen); lauter ist nicht besser. ReplayGain/R128-Tags von gemessenen Werten trennen. Unterschiede von Mastering/Edition berücksichtigen.

Beispielprofile: maximale technische Ausstattung, Speicher sparen (mit Mindestauflösung/Sprachregeln), kompatible Wiedergabe (bevorzugte Codecs), Originaldatei/Verlustfreiheit. Standardprofil zeigt Vergleich ohne Gewinnerzwang. Manuelle Prioritäten, keine automatischen Dateimaßnahmen.

## 5. Speicher
- Bruttogröße = Summe logischer Bytes der ausgewählten Dateieinträge (Kennzeichnung wenn Alias/Hardlinks).
- Potenzial = logische Summe nicht ausgewählter Varianten, nur tatsächlich in einer Gruppe gewählte Kandidaten einmal zählen; kein Summieren über überlappende Gruppen. Hardlink mit verbleibendem Link spart keine zusätzlichen Datenblöcke; alias nur einmal zählen. Sparse, Reflink, BTRFS-Kompression und Unraid-ShFS können physische Allokation unklar machen; ggf. st_blocks als getrennte Schätzung, nicht garantierte Freigabe.
- Variante mit anderer Sprache/Edition nicht als eindeutig entbehrlich. Absichtliche Backups nicht zu Bereinigungspotenzial zählen.
- Ergebnis berechnet immer auf dem aktuellen Indexstand, veraltete/veränderte Dateien markieren.

## 6. Beispieltreffer
Datei A: Interstellar (2014) German DL 1080p BluRay.mkv, 8,4 GiB.
Datei B: Interstellar.2014.German.2160p.HEVC.mkv, 21,6 GiB.
Illustrative Größen und Namen. In echt z. B. bestätigte gemeinsame TMDb-ID → gleiches Werk laut Metadaten; unterschiedliche technische Auflösung → Medienvariante; Hash ungleich → nicht identische Datei. 30 GiB logische Gesamtgröße; falls B behalten wird, max. 8,4 GiB logisches Potenzial (kein Garant für physisch befreiten Platz). Wenn nur Namen vorliegen: lediglich Kandidat.
