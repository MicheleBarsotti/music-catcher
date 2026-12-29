"""Configuration and runtime paths for yt-music-downloader."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_NAME = "yt-music-downloader"
DEFAULT_AUDIO_FORMAT = "mp3"
RECENT_CSV_LIMIT = 15
JS_RUNTIMES = ("deno", "node", "quickjs", "bun")


def project_dir() -> Path:
    """Return the project root directory (folder containing pyproject.toml)."""
    return Path(__file__).resolve().parents[2]


def default_app_config_path() -> Path:
    return project_dir() / "app_config.json"


@dataclass
class AppConfig:
    """Persisted application preferences stored inside the project folder."""

    recent_csvs: list[str] = field(default_factory=list)
    last_destination: str = ""
    ffmpeg_location: str = ""  # empty => auto-detect from PATH
    cookies_from_browser: str = ""  # e.g. firefox, chrome, chromium:Profile 1

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        path = path or default_app_config_path()
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return cls()
        recent = data.get("recent_csvs") or []
        if not isinstance(recent, list):
            recent = []
        return cls(
            recent_csvs=[str(p) for p in recent if isinstance(p, str)],
            last_destination=str(data.get("last_destination") or ""),
            ffmpeg_location=str(data.get("ffmpeg_location") or ""),
            cookies_from_browser=str(data.get("cookies_from_browser") or ""),
        )

    def save(self, path: Path | None = None) -> None:
        path = path or default_app_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "recent_csvs": self.recent_csvs[:RECENT_CSV_LIMIT],
            "last_destination": self.last_destination,
            "ffmpeg_location": self.ffmpeg_location,
            "cookies_from_browser": self.cookies_from_browser,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def add_recent_csv(self, csv_path: str) -> None:
        csv_path = str(Path(csv_path))
        self.recent_csvs = [p for p in self.recent_csvs if p != csv_path]
        self.recent_csvs.insert(0, csv_path)
        self.recent_csvs = self.recent_csvs[:RECENT_CSV_LIMIT]


def detect_ffmpeg(configured: str = "") -> str | None:
    """Return ffmpeg executable path/location if available, else None.

    If *configured* is provided, it may be a path to the ffmpeg binary or a
    directory containing ffmpeg/ffprobe. yt-dlp accepts the directory form.
    """
    if configured:
        p = Path(configured).expanduser()
        if p.is_dir():
            cand = p / "ffmpeg"
            if cand.exists() and os.access(cand, os.X_OK):
                return str(p)
            if shutil.which("ffmpeg", path=str(p)):
                return str(p)
        if p.exists() and os.access(p, os.X_OK):
            return str(p)
        # fall through to PATH detection
    found = shutil.which("ffmpeg")
    if not found:
        return None
    return str(Path(found).parent)


def detect_js_runtime() -> str | None:
    """Return the first available JS runtime supported by yt-dlp EJS."""
    for name in JS_RUNTIMES:
        if shutil.which(name):
            return name
    return None


def yt_dlp_cache_dir() -> Path:
    """Keep yt-dlp cache inside the project folder."""
    return project_dir() / ".yt-dlp-cache"


def ffmpeg_install_hint() -> str:
    return (
        "FFmpeg non trovato nel PATH. Su Ubuntu installalo con: "
        "sudo apt update && sudo apt install -y ffmpeg"
    )


def get_log_path(destination: str | Path | None) -> Path:
    """Return log file path, preferring destination folder when provided."""
    if destination:
        try:
            dest = Path(destination)
            if dest.exists() and dest.is_dir():
                return dest / "yt_music_downloader.log"
        except Exception:
            pass
    return project_dir() / "yt_music_downloader.log"


def get_state_path(destination: str | Path) -> Path:
    """Return download state file path inside destination folder."""
    return Path(destination) / "download_state.json"
