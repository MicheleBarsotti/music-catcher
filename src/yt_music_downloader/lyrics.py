"""Lyrics/LRC retrieval helpers (LRCLIB-based, no login, no paid APIs)."""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "yt-music-downloader/0.1.0 (local desktop app; https://lrclib.net)"
LRCLIB_BASE = "https://lrclib.net"
TIMEOUT = 15


@dataclass
class LyricsResult:
    status: str  # "lrc", "testo_semplice", "non_trovato", "errore", "non_richiesto"
    path: str = ""
    message: str = ""


def _http_get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    if params:
        q = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
        url = f"{url}?{q}" if q else url
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        data = resp.read().decode("utf-8", errors="replace")
    return json.loads(data)


def _pick_best(records: list[dict[str, Any]], duration: int | None = None) -> dict[str, Any] | None:
    if not records:
        return None
    # Prefer synced lyrics, then plain lyrics, and closer duration if provided
    def score(r: dict[str, Any]) -> tuple[int, int, int]:
        synced = 1 if r.get("syncedLyrics") else 0
        plain = 1 if r.get("plainLyrics") else 0
        dur_score = 0
        if duration and isinstance(r.get("duration"), (int, float)):
            diff = abs(int(r["duration"]) - int(duration))
            # closer duration => higher score bucket
            dur_score = max(0, 120 - diff)
        return (synced, plain, dur_score)

    return sorted(records, key=score, reverse=True)[0]


def fetch_lyrics_record(track_name: str, artist_name: str = "", album_name: str = "", duration: int | None = None) -> dict[str, Any] | None:
    """Try to fetch a lyrics record from LRCLIB; return None if not found."""
    # 1) precise get when we have enough info
    if track_name and artist_name:
        params = {
            "track_name": track_name,
            "artist_name": artist_name,
            "album_name": album_name or None,
            "duration": int(duration) if duration else None,
        }
        try:
            rec = _http_get_json(f"{LRCLIB_BASE}/api/get", params)
            if isinstance(rec, dict) and (rec.get("syncedLyrics") or rec.get("plainLyrics")):
                return rec
        except Exception:
            # fall through to search
            pass

    # 2) search fallback
    try:
        q = " ".join([p for p in [artist_name, track_name] if p]).strip() or track_name
        params = {"q": q} if q else {"track_name": track_name}
        if artist_name:
            params["artist_name"] = artist_name
        results = _http_get_json(f"{LRCLIB_BASE}/api/search", params)
        if isinstance(results, list):
            return _pick_best([r for r in results if isinstance(r, dict)], duration=duration)
    except Exception:
        return None
    return None


def save_lyrics_for_track(
    target_base_path: Path,
    track_name: str,
    artist_name: str = "",
    album_name: str = "",
    duration: int | None = None,
    logger: logging.Logger | None = None,
) -> LyricsResult:
    """Fetch and save .lrc or .txt next to the target audio base path.

    *target_base_path* is the intended audio file path (e.g. /dest/Song.mp3).
    The lyrics file will share the same stem in the same directory.
    """
    log = logger or logging.getLogger(__name__)
    base = Path(target_base_path)
    lrc_path = base.with_suffix(".lrc")
    txt_path = base.with_suffix(".txt")

    if not track_name:
        return LyricsResult("non_trovato", "", "Titolo traccia non disponibile per ricerca testo")

    try:
        rec = fetch_lyrics_record(track_name=track_name, artist_name=artist_name, album_name=album_name, duration=duration)
    except Exception as e:
        log.warning("Errore recupero testo per '%s': %s", track_name, e)
        return LyricsResult("errore", "", f"Errore ricerca testo: {e}")

    if not rec:
        return LyricsResult("non_trovato", "", "testo non trovato")

    synced = rec.get("syncedLyrics")
    plain = rec.get("plainLyrics")
    try:
        if synced:
            lrc_path.write_text(str(synced), encoding="utf-8")
            return LyricsResult("lrc", str(lrc_path), "LRC sincronizzato salvato")
        if plain:
            txt_path.write_text(str(plain), encoding="utf-8")
            return LyricsResult("testo_semplice", str(txt_path), "testo semplice salvato")
    except Exception as e:
        log.warning("Errore salvataggio testo per '%s': %s", track_name, e)
        return LyricsResult("errore", "", f"Errore salvataggio testo: {e}")

    return LyricsResult("non_trovato", "", "testo non trovato")
