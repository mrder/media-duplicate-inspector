"""Zentrale Versionsangabe der App — einzige Quelle fuer Backend und Frontend.

APP_VERSION folgt SemVer (MAJOR.MINOR.PATCH): MINOR fuer neue Phasen/Slices,
PATCH fuer kleinere Fixes/Vorlagenaenderungen. APP_BUILD ist bewusst kein
fortlaufender Zaehler, sondern Monat.Jahr des letzten Releases (Konvention aus
anderen Projekten des Betreibers) - ein schneller Blick, ob der laufende
Container "aktuell" wirkt, ohne SemVer lesen zu muessen.
"""

APP_VERSION = "1.3.0"
APP_BUILD = "12.26"
RELEASE_DATE = "2026-12-28"
