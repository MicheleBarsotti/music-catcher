"""Filesystem and filename utilities."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

_INVALID_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_filename(name: str, fallback: str = "download") -> str:
    """Return a Linux-safe filename while preserving accents when possible."""
    if name is None:
        name = ""
    name = unicodedata.normalize("NFC", str(name))
    name = name.replace("\u200b", "").strip()
    name = _INVALID_CHARS_RE.sub("_", name)
    name = _WHITESPACE_RE.sub(" ", name).strip()
    name = name.strip(" .")
    if not name or set(name) <= {"."}:
        name = fallback
    if len(name) > 180:
        name = name[:180].rstrip(" .") or fallback
    return name


def target_path_for(directory: Path, base_name: str, ext: str) -> Path:
    """Build target path for *base_name* with extension *ext*."""
    ext = ext if ext.startswith(".") else f".{ext}"
    return Path(directory) / f"{base_name}{ext}"


def file_exists(path: Path) -> bool:
    try:
        return Path(path).exists()
    except Exception:
        return False


def load_json(path: Path, default: Any) -> Any:
    try:
        if not Path(path).exists():
            return default
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def is_supported_url(url: str) -> bool:
    """Return True for any http(s) URL (yt-dlp supports many sites)."""
    if not url or not isinstance(url, str):
        return False
    u = url.strip().lower()
    return u.startswith("http://") or u.startswith("https://")


def is_playlist_url(url: str) -> bool:
    """Heuristic detection of playlist/channel URLs (mainly YouTube)."""
    if not is_supported_url(url):
        return False
    u = url.strip().lower()
    return any(k in u for k in ("list=", "/playlist", "/channel/", "/user/", "/@"))


def is_youtube_url(url: str) -> bool:
    """Basic validation for YouTube/YouTube Music/playlist URLs."""
    if not url or not isinstance(url, str):
        return False
    u = url.strip().lower()
    if not (u.startswith("http://") or u.startswith("https://")):
        return False
    return any(
        host in u
        for host in (
            "youtube.com/",
            "www.youtube.com/",
            "m.youtube.com/",
            "music.youtube.com/",
            "youtu.be/",
        )
    )
