from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import yt_dlp

from yt_music_downloader.csv_handler import DownloadJob
from yt_music_downloader.downloader import process_job


class FakeYDL:
    def __init__(self, opts, info):
        self.opts = opts
        self._info = info
        self.downloaded = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def extract_info(self, url, download=False):
        if download:
            self.downloaded = True
            # simulate output file creation for non-playlist audio
            outtmpl = self.opts.get("outtmpl", "")
            if "%(ext)s" in outtmpl:
                # best effort: create expected file for simple cases
                pass
        return self._info


def make_job(**kwargs):
    data = dict(
        index=1,
        row_number=2,
        url="https://www.youtube.com/watch?v=abc",
        tipo="audioonly",
        nome_traccia="Brano",
        testo="no",
        status="in attesa",
    )
    data.update(kwargs)
    return DownloadJob(**data)


def test_process_job_skips_existing_audio(tmp_path: Path):
    existing = tmp_path / "Brano.mp3"
    existing.write_text("data", encoding="utf-8")
    job = make_job(tipo="audioonly", nome_traccia="Brano", testo="no")

    probe_info = {"id": "abc", "title": "Brano", "webpage_url": job.url}
    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL") as mock_ydl:
        # first call probe (extract_flat), second would be download but should be skipped
        mock_ydl.return_value.__enter__.return_value.extract_info.return_value = probe_info
        mock_ydl.return_value.__exit__.return_value = False
        res = process_job(job, tmp_path, ffmpeg_location=None)
    assert res.status == "saltato"
    assert any("già presente" in res.message for _ in [0])


def test_process_job_audio_builds_expected_flow(tmp_path: Path):
    job = make_job(tipo="audioonly", nome_traccia="Brano", testo="no")
    probe_info = {"id": "abc", "title": "Titolo", "webpage_url": job.url}
    final_path = tmp_path / "Brano.mp3"

    def ydl_factory(opts):
        m = MagicMock()
        m.__enter__.return_value = m
        m.__exit__.return_value = False

        def extract_info(url, download=False):
            if download:
                final_path.write_text("audio", encoding="utf-8")
                return {"id": "abc", "requested_downloads": [{"filepath": str(final_path)}]}
            return probe_info

        m.extract_info.side_effect = extract_info
        m._opts = opts
        ydl_factory.last_opts = opts
        return m

    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL", side_effect=ydl_factory):
        res = process_job(job, tmp_path, ffmpeg_location="/usr/bin")
    assert res.status == "completato"
    assert str(final_path) in (res.generated_files[0] if res.generated_files else "")
    # last_opts corresponds to download call; ensure ffmpeg_location and postprocessors were set
    # Note: side_effect called twice (probe then download); ydl_factory.last_opts holds last
    assert ydl_factory.last_opts.get("ffmpeg_location") == "/usr/bin"


def test_process_job_video_target_mp4(tmp_path: Path):
    job = make_job(tipo="video", nome_traccia="Video", testo="no")
    probe_info = {"id": "abc", "title": "Titolo", "webpage_url": job.url}
    final_path = tmp_path / "Video.mp4"

    def ydl_factory(opts):
        m = MagicMock()
        m.__enter__.return_value = m
        m.__exit__.return_value = False

        def extract_info(url, download=False):
            if download:
                final_path.write_text("video", encoding="utf-8")
                return {"id": "abc", "requested_downloads": [{"filepath": str(final_path)}]}
            return probe_info

        m.extract_info.side_effect = extract_info
        ydl_factory.last_opts = opts
        return m

    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL", side_effect=ydl_factory):
        res = process_job(job, tmp_path)
    assert res.status == "completato"
    assert ydl_factory.last_opts.get("merge_output_format") == "mp4"


def test_process_job_invalid_type():
    job = make_job(tipo="audio", status="in attesa")
    res = process_job(job, Path("/tmp"))
    assert res.status == "errore"


def test_process_job_retries_with_youtube_clients(tmp_path: Path):
    job = make_job(tipo="video", nome_traccia="Video", testo="no")
    probe_info = {"id": "abc", "title": "Titolo", "webpage_url": job.url}
    final_path = tmp_path / "Video.mp4"
    download_opts = []

    class FlakyYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            if not download:
                return probe_info
            download_opts.append(self.opts)
            if len(download_opts) == 1:
                raise yt_dlp.utils.DownloadError("This video is not available")
            final_path.write_text("video", encoding="utf-8")
            return {"id": "abc", "requested_downloads": [{"filepath": str(final_path)}]}

    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL", FlakyYDL):
        res = process_job(job, tmp_path)

    assert res.status == "completato"
    assert len(download_opts) == 2
    assert "extractor_args" not in download_opts[0]
    assert download_opts[1]["extractor_args"]["youtube"]["player_client"]


def test_audio_opts_use_mp3(tmp_path: Path):
    from yt_music_downloader.downloader import _make_audio_opts
    job = make_job(tipo="audioonly", nome_traccia="Brano", testo="no")
    opts = _make_audio_opts(tmp_path, "Brano", "/usr/bin", __import__("logging").getLogger("t"), job, None, None)
    extract = opts["postprocessors"][0]
    assert extract["key"] == "FFmpegExtractAudio"
    assert extract["preferredcodec"] == "mp3"


def test_fetch_playlist_entries_normalizes_youtube_ids():
    from yt_music_downloader.downloader import fetch_playlist_entries

    info = {
        "title": "La mia playlist",
        "entries": [
            {"id": "a1", "title": "Uno", "duration": 61},
            {"id": "b2", "title": "Due", "url": "https://www.youtube.com/watch?v=b2", "duration": 125},
            None,
        ],
    }
    seen = []

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts
            seen.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            return info

    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL", FakeYDL):
        title, entries = fetch_playlist_entries("https://www.youtube.com/playlist?list=PL1")

    assert title == "La mia playlist"
    assert seen[0]["extract_flat"] == "in_playlist"
    assert seen[0]["skip_download"] is True
    assert entries[0]["url"] == "https://www.youtube.com/watch?v=a1"
    assert entries[0]["duration"] == 61
    assert entries[1]["url"] == "https://www.youtube.com/watch?v=b2"
    assert len(entries) == 2


def test_fetch_playlist_entries_retries_with_youtube_fallback():
    from yt_music_downloader.downloader import fetch_playlist_entries

    info = {"title": "Playlist", "entries": [{"id": "a1", "title": "Uno"}]}
    seen = []

    class FlakyYDL:
        def __init__(self, opts):
            self.opts = opts
            seen.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            if len(seen) == 1:
                raise yt_dlp.utils.DownloadError("This video is not available")
            return info

    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL", FlakyYDL):
        title, entries = fetch_playlist_entries("https://www.youtube.com/playlist?list=PL1")

    assert title == "Playlist"
    assert len(entries) == 1
    assert len(seen) == 2
    assert "extractor_args" not in seen[0]
    assert seen[1]["extractor_args"]["youtube"]["player_client"]


def test_is_rate_limit_error():
    from yt_music_downloader.downloader import is_rate_limit_error
    assert is_rate_limit_error("The current session has been rate-limited by YouTube")
    assert is_rate_limit_error("HTTP Error 429: Too Many Requests")
    assert not is_rate_limit_error("This video is not available")


def test_base_opts_enable_js_runtime_and_sleep():
    from yt_music_downloader.downloader import _base_ydl_opts
    with patch("yt_music_downloader.downloader.detect_js_runtime", return_value="node"):
        opts = _base_ydl_opts(Path("."), None, __import__("logging").getLogger("t"))
    assert opts["js_runtimes"] == {"node": {}}
    assert opts["sleep_requests"] > 0
    assert opts["sleep_interval"] > 0
    assert opts["cache_dir"].endswith(".yt-dlp-cache")


def test_rate_limit_stops_probe_fallback(tmp_path: Path):
    job = make_job(tipo="audioonly", nome_traccia="Brano", testo="no")
    with patch("yt_music_downloader.downloader.yt_dlp.YoutubeDL") as mock_ydl:
        mock_ydl.return_value.__enter__.return_value.extract_info.side_effect = yt_dlp.utils.DownloadError(
            "The current session has been rate-limited by YouTube"
        )
        res = process_job(job, tmp_path)
    assert res.status == "errore"
    assert "Rate limit" in res.message
    assert mock_ydl.call_count == 1
