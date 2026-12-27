# 07 — Technische Referenzen

Bei Implementierung Versionen und Verhalten anhand der tatsächlichen verfügbaren Software prüfen. Links dienen als technische Grundlage; dieses Projekt ist unabhängig von den genannten Anbietern. Keine API-Funktionen erfinden oder unbestätigt als kompatibel ausgeben.

| Quelle | Einsatz |
|---|---|
| https://ffmpeg.org/ffprobe.html | Medienstreams, Format, Tags und JSON-Ausgabe |
| https://ffmpeg.org/ffmpeg.html | lokales Sample-Decoding und Filter |
| https://exiftool.org/ | optionale erweiterte Bild-/Medienmetadaten, lesend |
| https://pillow.readthedocs.io/ | Bildverarbeitung und Decoder-Sicherheitsgrenzen |
| https://github.com/JohannesBuchner/imagehash | perzeptuelle Bildhashes und Vergleich |
| https://github.com/acoustid/chromaprint | lokale Audiofingerprints; geeignet für weitgehend identische Aufnahmen, kein Universalabgleich |
| https://rapidfuzz.github.io/RapidFuzz/ | unscharfer Namensvergleich |
| https://api.jellyfin.org/ | API-Schema; zusätzlich OpenAPI des tatsächlich installierten Servers prüfen |
| https://github.com/jellyfin/jellyfin | Implementierung und DTOs zur Kompatibilitätsprüfung |
| https://jellyfin.org/docs/general/server/media/movies/ | alternative Versionen und Medienbenennung |
| https://developer.themoviedb.org/docs/finding-data | Titel, alternative/übersetzte Titel und externe IDs |
| https://musicbrainz.org/doc/MusicBrainz_API | Musikanbieter, Recording/Release-IDs |
| https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting | User-Agent, Rate-Limit, Backoff |
| https://radarr.video/docs/api/ | spätere Radarr-Integration, nur lesend |
| https://sonarr.tv/docs/api/ | spätere Sonarr-Integration, nur lesend |
| https://docs.unraid.net/go/shares/ | logische User-Shares und physische Datenträger |
| https://docs.docker.com/engine/storage/bind-mounts/ | RO-Mappings |
| https://www.sqlite.org/wal.html | WAL, Voraussetzungen, Grenzen |
| https://www.sqlite.org/backup.html | konsistente DB-Sicherung |
| https://fastapi.tiangolo.com/ | REST/OpenAPI |
| https://docs.sqlalchemy.org/ | Datenbankmodell |
| https://alembic.sqlalchemy.org/ | Migrationen |

Kernprinzipien aus diesen Technologien: ffprobe/Tags geben technische Merkmale, keine Garantie der subjektiven Bild/Tonqualität; Fingerprints sind Näherungen; Metadaten-ID identifiziert eine Katalogentität, nicht Bytes; Unraid-Share ist eine zusammengeführte Ansicht. Die konkreten Projektalgorithmen, Schwellenwerte und UX sind eigene Entwurfsentscheidungen und werden durch Tests kalibriert.
