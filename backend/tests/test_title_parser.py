from __future__ import annotations

from app.title_parser import normalize_title, parse_filename


def test_normalize_title_unifies_separators_and_case():
    assert normalize_title("Interstellar.2014.German") == "interstellar 2014 german"
    assert normalize_title("Mädchen_gewünscht") == "mädchen gewünscht"


def test_parse_simple_movie_with_loose_year_and_release_tokens():
    p = parse_filename("Interstellar.2014.German.DL.1080p.BluRay.x264-GROUP.mkv")
    assert p.title_guess == "interstellar"
    assert p.year_guess == 2014
    assert p.year_confident is False
    assert p.season is None
    assert p.episode is None


def test_parse_movie_with_bracketed_year_is_confident():
    p = parse_filename("Movie (2015) 1080p.mkv")
    assert p.title_guess == "movie"
    assert p.year_guess == 2015
    assert p.year_confident is True


def test_ambiguous_numeric_title_does_not_guess_wrong_year():
    # "1917" ist selbst ein Filmtitel - docs/02 verlangt hier Vorsicht.
    p = parse_filename("1917.2019.1080p.BluRay.x264-GROUP.mkv")
    assert p.year_guess is None
    assert 1917 in p.conflicting_years
    assert 2019 in p.conflicting_years


def test_standalone_numeric_title_without_release_tokens_stays_unguessed():
    p = parse_filename("2001.mkv")
    assert p.year_guess is None


def test_series_season_episode_extraction():
    p = parse_filename("The.Mandalorian.S02E05.1080p.WEB-DL.DDP5.1.H.264-GROUP.mkv")
    assert p.title_guess == "the mandalorian"
    assert p.season == 2
    assert p.episode == 5
    assert p.episode_is_absolute is False


def test_series_x_notation():
    p = parse_filename("Breaking Bad 3x07 720p.mkv")
    assert p.season == 3
    assert p.episode == 7


def test_edition_is_extracted_separately_not_stripped_as_noise():
    p = parse_filename("Blade Runner Final Cut 1080p.mkv")
    assert p.edition_raw == "final cut"


def test_sequel_number_is_not_stripped():
    p = parse_filename("Film 2.mkv")
    assert p.title_guess == "film 2"


def test_release_group_only_stripped_after_known_release_token():
    p = parse_filename("Some.Movie.Title.GROUPXYZ.mkv")
    # "GROUPXYZ" folgt keinem erkannten Release-Token -> bleibt Teil des Titels
    assert "groupxyz" in p.title_guess


def test_parent_folder_fallback_when_filename_has_no_usable_title():
    p = parse_filename("S01E01.mkv", parent_folder="Die Simpsons Staffel 1")
    assert p.title_guess_source == "parent_folder"
    assert p.title_guess == "die simpsons staffel 1"


def test_unknown_extension_is_kept_as_part_of_stem():
    p = parse_filename("random.xyz")
    assert p.title_guess == "random xyz"


def test_whatsapp_video_autoname_has_no_title_guess():
    p = parse_filename("VID-20220910-WA0000.mp4", parent_folder="WhatsApp Video")
    assert p.title_guess is None
    # Kein Fallback auf den (für tausende Dateien identischen) Ordnernamen.
    assert p.title_guess_source == "filename"


def test_android_camera_autoname_has_no_title_guess():
    p = parse_filename("VID_20220910_193012.mp4", parent_folder="Camera")
    assert p.title_guess is None


def test_pixel_camera_autoname_has_no_title_guess():
    p = parse_filename("PXL_20230101_120000.mp4")
    assert p.title_guess is None


def test_real_title_with_numbers_is_not_treated_as_autoname():
    p = parse_filename("Spider Man 2.mkv")
    assert p.title_guess == "spider man 2"


def test_single_numeric_token_is_not_treated_as_autoname():
    # Nur ein Token -> _looks_like_capture_dump greift bewusst nicht
    # (siehe test_standalone_numeric_title_without_release_tokens_stays_unguessed).
    p = parse_filename("2001.mkv")
    assert p.title_guess == "2001"


def test_bare_timestamp_camera_filename_without_prefix_has_no_title_guess():
    # Reale Nutzerdaten: Kamera ohne Geräte-Präfix, nur "Datum_Uhrzeit" -
    # zwei unabhängige Videos vom selben Tag wurden sonst fälschlich als
    # 80 % namensähnlich gemeldet (bugfix 31.12.2026).
    p = parse_filename("20131206_230416.mp4")
    assert p.title_guess is None


def test_two_short_numeric_tokens_still_treated_as_possible_title():
    # Abgrenzung zur obigen Lücke: kurze (<=4-stellige) Zahlen wie bei
    # "1917.2019...BluRay..." bleiben ein möglicher echter Titel (Jahr im
    # Filmtitel + Erscheinungsjahr), werden NICHT als Zeitstempel-Dump
    # behandelt.
    p = parse_filename("1917.2019.1080p.BluRay.x264-GROUP.mkv")
    assert p.title_guess == "1917 2019"
