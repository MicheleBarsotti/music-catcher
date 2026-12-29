"""Download orchestration using yt-dlp and FFmpeg."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yt_dlp

from .config import detect_js_runtime, yt_dlp_cache_dir
from .csv_handler import DownloadJob
from .file_utils import is_youtube_url, sanitize_filename, target_path_for
from .lyrics import save_lyrics_for_track

ProgressCallback = Callable[[DownloadJob, dict[str, Any]], None]
LogCallback = Callable[[str], None]


class DownloadCancelled(Exception):
    """Raised when a download is cancelled by the user."""


# Player clients to try when YouTube's default extraction yields no usable media.
# Some videos only expose streams to specific clients (e.g. android -> 360p mp4).
_YOUTUBE_FALLBACK_CLIENTS = [
    "default",
    "android",
    "ios",
    "web_safari",
    "mweb",
    "web_embedded",
    "tv",
]


def is_rate_limit_error(text: str) -> bool:
    """Detect YouTube/IP rate-limit messages worth backing off from."""
    low = (text or "").lower()
    return any(k in low for k in ("rate-limited", "rate limit", "too many requests", "http error 429"))


def _apply_youtube_fallback(opts: dict[str, Any]) -> None:
    opts["extractor_args"] = {"youtube": {"player_client": list(_YOUTUBE_FALLBACK_CLIENTS)}}


@dataclass
class JobResult:
    status: str
    generated_files: list[str] = field(default_factory=list)
    message: str = ""


def _is_cancelled(cancel_event: threading.Event | None) -> bool:
    return bool(cancel_event and cancel_event.is_set())


def _progress_hook(job: DownloadJob, cancel_event: threading.Event | None, cb: ProgressCallback | None):
    def hook(d: dict[str, Any]) -> None:
        if _is_cancelled(cancel_event):
            raise DownloadCancelled("Interrotto dall'utente")
        if cb:
            try:
                cb(job, d)
            except Exception:
                pass
    return hook


def _apply_cookies_opt(opts: dict[str, Any], cookies_from_browser: str | None) -> None:
    """Apply cookies-from-browser spec or cookies file path to yt-dlp options."""
    if not cookies_from_browser or not str(cookies_from_browser).strip():
        return
    spec = str(cookies_from_browser).strip()
    # If it's a cookies file path, use cookiefile (Netscape cookies.txt)
    try:
        p = Path(spec).expanduser()
        if p.is_file() or spec.endswith('.txt') or '/' in spec or spec.startswith('~'):
            opts["cookiefile"] = str(p)
            return
    except Exception:
        pass

    # Format: BROWSER[+KEYRING][:PROFILE][::CONTAINER]
    s = spec
    browser = profile = keyring = container = None
    if "::" in s:
        s, container = s.rsplit("::", 1)
    if ":" in s:
        bpart, profile = s.split(":", 1)
    else:
        bpart = s
    if "+" in bpart:
        browser, keyring = bpart.split("+", 1)
    else:
        browser = bpart
    browser = (browser or "").strip() or None
    profile = (profile or "").strip() or None
    keyring = (keyring or "").strip() or None
    container = (container or "").strip() or None
    if not browser:
        return
    result = [browser, profile, keyring, container]
    while len(result) > 1 and result[-1] is None:
        result.pop()
    opts["cookiesfrombrowser"] = tuple(result)


def _base_ydl_opts(destination: Path, ffmpeg_location: str | None, logger: logging.Logger,
                   cookies_from_browser: str | None = None) -> dict[str, Any]:
    dest = str(Path(destination).expanduser().resolve())
    opts: dict[str, Any] = {
        "outtmpl": {"default": "%(title)s.%(ext)s"},
        "noplaylist": False,  # we handle playlist URLs by allowing extraction of entries
        "ignoreerrors": False,  # we handle per-job/entry ourselves
        "quiet": True,
        "no_warnings": True,
        "overwrites": False,
        "continuedl": True,
        "windowsfilenames": False,
        "restrictfilenames": False,
        "logger": logger,
        "paths": {"home": dest},
    }
    if ffmpeg_location:
        opts["ffmpeg_location"] = ffmpeg_location
    runtime = detect_js_runtime()
    if runtime:
        opts["js_runtimes"] = {runtime: {}}
    opts["cache_dir"] = str(yt_dlp_cache_dir())
    opts["sleep_requests"] = 0.75
    opts["sleep_interval"] = 3
    opts["max_sleep_interval"] = 6
    _apply_cookies_opt(opts, cookies_from_browser)
    return opts


def _make_audio_opts(destination: Path, base_name: str, ffmpeg_location: str | None, logger: logging.Logger,
                     job: DownloadJob, cancel_event: threading.Event | None, progress_cb: ProgressCallback | None,
                     cookies_from_browser: str | None = None) -> dict[str, Any]:
    opts = _base_ydl_opts(destination, ffmpeg_location, logger, cookies_from_browser=cookies_from_browser)
    opts.update(
        {
            "format": "bestaudio/best",
            "outtmpl": {"default": f"{base_name}.%(ext)s"},
            "noplaylist": False,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail"},
            ],
            "writethumbnail": True,
            "progress_hooks": [_progress_hook(job, cancel_event, progress_cb)],
        }
    )
    return opts


def _make_video_opts(destination: Path, base_name: str, ffmpeg_location: str | None, logger: logging.Logger,
                     job: DownloadJob, cancel_event: threading.Event | None, progress_cb: ProgressCallback | None,
                     cookies_from_browser: str | None = None) -> dict[str, Any]:
    opts = _base_ydl_opts(destination, ffmpeg_location, logger, cookies_from_browser=cookies_from_browser)
    opts.update(
        {
            "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "merge_output_format": "mp4",
            "outtmpl": {"default": f"{base_name}.%(ext)s"},
            "noplaylist": False,
            "postprocessors": [
                {"key": "FFmpegMetadata"},
            ],
            "progress_hooks": [_progress_hook(job, cancel_event, progress_cb)],
        }
    )
    return opts


def _extract_entries(info: dict[str, Any]) -> list[dict[str, Any]]:
    if not info:
        return []
    if info.get("_type") == "playlist" or "entries" in info:
        entries = [e for e in (info.get("entries") or []) if e]
        return entries
    return [info]


def _entry_title(entry: dict[str, Any]) -> str:
    for key in ("title", "track", "alt_title"):
        val = entry.get(key)
        if val:
            return str(val)
    return str(entry.get("id") or "download")


def _safe_base_for_entry(job: DownloadJob, entry: dict[str, Any], idx: int, total: int) -> str:
    if job.nome_traccia:
        if total <= 1:
            return sanitize_filename(job.nome_traccia, fallback="download")
        return sanitize_filename(f"{job.nome_traccia} - {idx:02d} - {_entry_title(entry)}", fallback=f"download-{idx:02d}")
    # no provided name: use title, for playlists add index to reduce collisions
    title = sanitize_filename(_entry_title(entry), fallback=f"download-{idx:02d}")
    if total > 1:
        return sanitize_filename(f"{idx:02d} - {title}", fallback=f"download-{idx:02d}")
    return title


def _find_media_output(destination: Path, base_name: str, ext: str) -> Path | None:
    """Return an existing media output for *base_name*, ignoring temp/cover files."""
    candidates = []
    for path in destination.glob(f"{base_name}.*"):
        name = path.name.lower()
        if name.endswith(".temp" + ext.lower()) or name.endswith((".jpg", ".jpeg", ".png", ".webp", ".part", ".ytdl")):
            continue
        try:
            if path.is_file() and path.stat().st_size > 0:
                candidates.append(path)
        except OSError:
            continue
    if not candidates:
        return None
    preferred = [p for p in candidates if p.suffix.lower() == ext.lower()]
    return sorted(preferred or candidates)[0]


def _download_single_entry(
    entry_url: str,
    destination: Path,
    base_name: str,
    job: DownloadJob,
    ffmpeg_location: str | None,
    logger: logging.Logger,
    cancel_event: threading.Event | None,
    progress_cb: ProgressCallback | None,
    cookies_from_browser: str | None = None,
) -> tuple[str, str, str]:
    """Download one non-playlist entry. Returns (status, file_path, message)."""
    ext = ".mp3" if job.tipo == "audioonly" else ".mp4"
    target = target_path_for(destination, base_name, ext)
    if target.exists():
        return "saltato", str(target), "già presente"

    if job.tipo == "audioonly":
        opts = _make_audio_opts(destination, base_name, ffmpeg_location, logger, job, cancel_event, progress_cb,
                                cookies_from_browser=cookies_from_browser)
    else:
        opts = _make_video_opts(destination, base_name, ffmpeg_location, logger, job, cancel_event, progress_cb,
                                cookies_from_browser=cookies_from_browser)

    # Ensure this call targets the specific entry
    opts["noplaylist"] = True

    attempts: list[str | None] = [None]
    if is_youtube_url(entry_url):
        attempts.append("fallback")

    last_error: Exception | None = None
    for attempt in attempts:
        attempt_opts = dict(opts)
        if attempt == "fallback":
            _apply_youtube_fallback(attempt_opts)
        try:
            with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                info = ydl.extract_info(entry_url, download=True)
                # try to determine final filename
                final_path = None
                try:
                    if info:
                        req = info.get("requested_downloads") or []
                        if req and req[0].get("filepath"):
                            final_path = req[0]["filepath"]
                    if not final_path:
                        final_path = str(target)
                except Exception:
                    final_path = str(target)
            # Post-check: target or any file with same stem/ext
            if Path(final_path).exists():
                return "completato", str(Path(final_path)), "download completato"
            if target.exists():
                return "completato", str(target), "download completato"
            matches = sorted(destination.glob(f"{base_name}.*"))
            if matches:
                return "completato", str(matches[0]), "download completato"
            last_error = RuntimeError("file di output non trovato dopo il download")
        except DownloadCancelled:
            raise
        except yt_dlp.utils.DownloadError as e:
            existing = _find_media_output(destination, base_name, ext)
            if existing:
                return "completato", str(existing), "download completato (post-processing parziale)"
            last_error = e
        except Exception as e:
            existing = _find_media_output(destination, base_name, ext)
            if existing:
                return "completato", str(existing), "download completato (post-processing parziale)"
            last_error = e
        if is_rate_limit_error(str(last_error)):
            log.warning("Rate limit YouTube rilevato: interrompo i retry del job")
            break

    if isinstance(last_error, yt_dlp.utils.DownloadError):
        return "errore", "", f"errore download: {last_error}"
    return "errore", "", f"errore inatteso: {last_error}"


def fetch_playlist_entries(
    url: str,
    *,
    cookies_from_browser: str | None = None,
    logger: logging.Logger | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Return (playlist_title, entries) for *url* without downloading.

    Works for playlists, channels and single videos. Each entry dict contains
    ``title``, ``url``, ``duration`` and ``id``.
    """
    log = logger or logging.getLogger(__name__)
    opts = _base_ydl_opts(Path("."), None, log, cookies_from_browser=cookies_from_browser)
    opts.update({"extract_flat": "in_playlist", "skip_download": True, "quiet": True})

    attempts: list[str | None] = [None]
    if is_youtube_url(url):
        attempts.append("fallback")

    info: dict[str, Any] | None = None
    last_error: Exception | None = None
    for attempt in attempts:
        attempt_opts = dict(opts)
        if attempt == "fallback":
            _apply_youtube_fallback(attempt_opts)
        try:
            with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                info = ydl.extract_info(url, download=False)
            break
        except Exception as e:
            last_error = e
            info = None

    if info is None:
        raise RuntimeError(f"Impossibile leggere la playlist: {last_error}")

    if info.get("_type") == "playlist" or "entries" in info:
        raw_entries = [e for e in (info.get("entries") or []) if e]
    else:
        raw_entries = [info]

    entries: list[dict[str, Any]] = []
    for e in raw_entries:
        entry_url = e.get("webpage_url") or e.get("url")
        if not entry_url or not str(entry_url).startswith("http"):
            vid = e.get("id")
            if vid and is_youtube_url(url):
                entry_url = f"https://www.youtube.com/watch?v={vid}"
            else:
                entry_url = None
        if not entry_url:
            continue
        entries.append(
            {
                "title": _entry_title(e),
                "url": str(entry_url),
                "duration": e.get("duration"),
                "id": e.get("id"),
            }
        )

    title = str(info.get("title") or "playlist")
    return title, entries


def process_job(
    job: DownloadJob,
    destination: str | Path,
    ffmpeg_location: str | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    logger: logging.Logger | None = None,
    cookies_from_browser: str | None = None,
) -> JobResult:
    """Process a single CSV job (may expand to multiple files for playlists)."""
    log = logger or logging.getLogger(__name__)
    dest = Path(destination).expanduser().resolve()

    if _is_cancelled(cancel_event):
        return JobResult("errore", [], "interrotto dall'utente")

    # Re-check required fields (allow retry of previous runtime errors)
    if not job.url or job.tipo not in {"audioonly", "video"} or job.testo not in {"si", "no"}:
        return JobResult("errore", [], job.message or "riga CSV non valida")

    try:
        dest.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        return JobResult("errore", [], f"impossibile creare cartella destinazione: {e}")

    # Probe/expand playlist entries without downloading (with YouTube client fallback)
    flat_opts = _base_ydl_opts(dest, ffmpeg_location, log, cookies_from_browser=cookies_from_browser)
    flat_opts.update({"extract_flat": "in_playlist", "skip_download": True, "quiet": True})
    probe_attempts: list[str | None] = [None]
    if is_youtube_url(job.url):
        probe_attempts.append("fallback")
    info = None
    last_probe_error: Exception | None = None
    for attempt in probe_attempts:
        attempt_opts = dict(flat_opts)
        if attempt == "fallback":
            _apply_youtube_fallback(attempt_opts)
        try:
            with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                info = ydl.extract_info(job.url, download=False)
            break
        except Exception as e:
            last_probe_error = e
            info = None
            if is_rate_limit_error(str(e)):
                break
    if is_rate_limit_error(str(last_probe_error)):
        return JobResult("errore", [], f"Rate limit YouTube: attendi circa 1 ora prima di riprovare ({last_probe_error})")
    if info is None and last_probe_error is not None:
        # Probe can fail transiently on YouTube (SABR/client experiments) while a
        # direct download still works. For non-playlist URLs, try a direct entry.
        looks_like_playlist = any(k in job.url for k in ("list=", "/playlist", "/channel/", "/@", "/user/"))
        if looks_like_playlist:
            return JobResult("errore", [], f"URL non valido o non accessibile: {last_probe_error}")
        log.warning("Probe fallito (%s); provo download diretto dell'URL", last_probe_error)
        info = {"id": job.url, "title": job.nome_traccia or "download", "webpage_url": job.url}

    entries = _extract_entries(info or {})
    if not entries:
        return JobResult("errore", [], "nessun contenuto trovato per l'URL")

    total = len(entries)
    results_files: list[str] = []
    statuses: list[str] = []
    messages: list[str] = []

    for i, entry in enumerate(entries, start=1):
        if _is_cancelled(cancel_event):
            raise DownloadCancelled("Interrotto dall'utente")
        entry_url = entry.get("webpage_url") or entry.get("url") or (job.url if total == 1 else None)
        if not entry_url:
            statuses.append("errore")
            messages.append(f"entry {i}: URL mancante")
            continue
        # If flat extraction gave non-absolute id/url, prefer webpage_url; yt-dlp can resolve with ie_key context sometimes,
        # but better to skip if unusable
        if entry_url and not str(entry_url).startswith("http"):
            # try reconstructing from id
            vid = entry.get("id")
            if vid:
                entry_url = f"https://www.youtube.com/watch?v={vid}"
            else:
                statuses.append("errore")
                messages.append(f"entry {i}: URL entry non valido")
                continue

        base_name = _safe_base_for_entry(job, entry, i, total)
        status, fpath, msg = _download_single_entry(
            entry_url, dest, base_name, job, ffmpeg_location, log, cancel_event, progress_cb,
            cookies_from_browser=cookies_from_browser
        )
        statuses.append(status)
        if fpath:
            results_files.append(fpath)
            # Lyrics when requested; one lyrics file per generated media (same stem)
            if job.wants_lyrics and status in {"completato", "saltato"} and Path(fpath).suffix.lower() in {".mp3", ".mp4"}:
                track_name = _entry_title(entry) or base_name
                artist_name = str(entry.get("artist") or entry.get("uploader") or "")
                album_name = str(entry.get("album") or "")
                duration = entry.get("duration")
                try:
                    lres = save_lyrics_for_track(
                        Path(fpath), track_name=track_name, artist_name=artist_name,
                        album_name=album_name, duration=duration if isinstance(duration, int) else None,
                        logger=log,
                    )
                    if lres.message:
                        msg = f"{msg}; {lres.message}"
                except Exception as e:
                    msg = f"{msg}; errore testo: {e}"
        if msg:
            messages.append(msg if total == 1 else f"[{i}/{total}] {msg}")

    # Aggregate
    ok = sum(1 for s in statuses if s == "completato")
    skipped = sum(1 for s in statuses if s == "saltato")
    errs = sum(1 for s in statuses if s == "errore")
    parts = []
    if ok:
        parts.append(f"{ok} completati")
    if skipped:
        parts.append(f"{skipped} saltati")
    if errs:
        parts.append(f"{errs} errori")
    summary = ", ".join(parts) if parts else "nessuna operazione"
    detail = " | ".join(messages[:5])
    if len(messages) > 5:
        detail += f" | (+{len(messages)-5} altri)"

    if errs and ok == 0 and skipped == 0:
        overall = "errore"
    elif errs:
        overall = "completato" if ok or skipped else "errore"
    elif skipped and ok == 0:
        overall = "saltato"
    else:
        overall = "completato"

    # If user asked for lyrics and we only managed plain text, reflect it clearly
    if job.wants_lyrics and total == 1 and "testo semplice salvato" in detail and "LRC sincronizzato salvato" not in detail:
        if overall == "completato":
            pass  # keep completed but message indicates plain text
        detail = detail or "testo semplice salvato"

    final_msg = summary + (f" - {detail}" if detail else "")
    return JobResult(overall, results_files, final_msg)
