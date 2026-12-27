# Initialauftrag für den Coding-Agenten

Entwickle **Media Duplicate Inspector** als lokal gehostete, Docker-fähige Webanwendung für Unraid. Lies zuerst AGENTS.md und die verlinkten Projektdokumente vollständig. Nutze das Repo als einzige technische Arbeitsgrundlage und verwende die Roadmap.

Beginne mit Phase A aus docs/06: lauffähiges Grundgerüst, Authentifizierung, konfigurierbare Scan-Wurzeln, read-only Dateiinventar, SQLite-Migrationen, asynchroner Scanner, exakte Duplikate (Größe → Teilhash → Vollhash), nachvollziehbare Resultate, Filter und CSV-Export. Implementiere außerdem eine einfache normalisierte Namenssuche, wenn die Phase A abgenommen wurde (Phase B). Alle weiteren Medienfunktionen schrittweise.

Prioritäten:
1. Kein Schreibzugriff auf Medien. Teste das gegen read-only Volumes.
2. Für meinen Unraid mit 30+ Containern und mehreren Pools darf der Scan andere Dienste nicht unnötig belasten. Inkrementell, pausierbar, begrenzte Parallelität.
3. Professionelles, deutschsprachiges Webinterface; keine bloßen Mockups. Implementiere die primäre Tabellenansicht und Vergleichsmatrix gemäß docs/08. Öffne prototype/MDI_Tabellenansicht_Mockup.html als interaktive Designreferenz; baue die Oberfläche mit echten API-Daten, serverseitiger Pagination/Filterung und den definierten Abnahmetests. Ein klarer Vergleich von Treffern, darunter Belege, Dateigröße, Format, Qualität und geschätzter Platz.
4. Identische Daten vs. gleiches Werk vs. ähnliche Inhalte eindeutig trennen.
5. In Phase B/C Jellyfin- und lokale Metadaten, später optionale weitere Anbieter. Keine API-Schlüssel im Code.
6. Bilder, Videos und Musik sollen neben Dateiname/Tags durch technische und später perzeptuelle Analysen bewertet werden. Ergebnisqualität nachvollziehbar, niemals automatisch löschen.

Erstelle zuerst einen konkreten Umsetzungsplan mit den Files und Tests, dann setze Phase A vollständig um. Prüfe, welche Abhängigkeiten installiert sind, und nutze geeignete aktuelle stabile Versionen. Abweichungen zur vorgeschlagenen Architektur erläutern. Nutze ausschließlich fiktive oder synthetische Testdateien. Erzeuge erst nach erfolgreicher Abnahme eine Docker-Startanleitung und später eine Unraid-Container-Vorlage; Beispiele im Paket sind noch nicht lauffähig. Pflege PROJEKTSTATUS.md bei jedem Meilenstein.

Führe keine Aktionen am echten Unraid-Server aus. Frag mich nach konkreten Pfaden und API-Konfiguration erst, wenn ich die fertige Anwendung deploye; bis dahin nutze Testmounts. Keine automatische Löschung, kein Array-Stopp, kein globaler Rechte-Reset.
