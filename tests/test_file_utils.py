from pathlib import Path

from yt_music_downloader.file_utils import (
    file_exists,
    is_playlist_url,
    is_supported_url,
    is_youtube_url,
    sanitize_filename,
    target_path_for,
)


def test_sanitize_filename_preserves_accents_and_cleans():
    assert sanitize_filename("Canzone càfé è già") == "Canzone càfé è già"
    name = sanitize_filename('a/b:c*?"<>|z')
    assert "/" not in name and ":" not in name and "*" not in name
    assert name.strip() != ""


def test_sanitize_filename_empty_fallback():
    assert sanitize_filename("   ", fallback="download") == "download"
    assert sanitize_filename('...') == "download"


def test_target_path_and_exists(tmp_path: Path):
    p = target_path_for(tmp_path, "Brano", ".mp3")
    assert p.name == "Brano.mp3"
    assert not file_exists(p)
    p.write_text("x", encoding="utf-8")
    assert file_exists(p)


def test_is_youtube_url():
    assert is_youtube_url("https://www.youtube.com/watch?v=abc")
    assert is_youtube_url("https://youtu.be/abc")
    assert is_youtube_url("https://www.youtube.com/playlist?list=PL123")
    assert not is_youtube_url("https://example.com/watch?v=abc")
    assert not is_youtube_url("not a url")


def test_is_supported_url_accepts_other_sites():
    assert is_supported_url("https://vimeo.com/76979871")
    assert is_supported_url("http://example.com/video")
    assert not is_supported_url("ftp://example.com/video")
    assert not is_supported_url("not a url")


def test_is_playlist_url():
    assert is_playlist_url("https://www.youtube.com/playlist?list=PL123")
    assert is_playlist_url("https://www.youtube.com/@canale")
    assert is_playlist_url("https://www.youtube.com/channel/UC123")
    assert is_playlist_url("https://www.youtube.com/watch?v=abc&list=PL123")
    assert not is_playlist_url("https://www.youtube.com/watch?v=abc")
    assert not is_playlist_url("https://vimeo.com/76979871")
    assert not is_playlist_url("not a url")
