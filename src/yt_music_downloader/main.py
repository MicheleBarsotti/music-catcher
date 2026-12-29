"""Application entry point (CLI/GUI)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import detect_ffmpeg, detect_js_runtime, ffmpeg_install_hint


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ytdl-run",
        description="GUI per scaricare audio/video da YouTube e altri siti supportati da yt-dlp (CSV o link diretto).",
    )
    p.add_argument("--version", action="version", version="yt-music-downloader 0.2.1")
    p.add_argument(
        "--check",
        action="store_true",
        help="Esegue controlli rapidi dell'ambiente (ffmpeg/yt-dlp) ed esce.",
    )
    return p


def setup_basic_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def run_checks() -> int:
    ok = True
    try:
        import yt_dlp  # noqa: F401
        print("yt-dlp: OK")
    except Exception as e:
        print(f"yt-dlp: ERRORE ({e})")
        ok = False
    ff = detect_ffmpeg()
    if ff:
        print(f"ffmpeg: OK ({ff})")
    else:
        print(f"ffmpeg: NON TROVATO - {ffmpeg_install_hint()}")
        ok = False
    rt = detect_js_runtime()
    if rt:
        print(f"js runtime: OK ({rt})")
    else:
        print("js runtime: NON TROVATO (installare deno o nodejs per YouTube EJS)")
        ok = False
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.check:
        return run_checks()

    # Lazy import GUI so --help/--check work even without display libs issues
    setup_basic_logging()
    try:
        from .gui import run_app
    except Exception as e:
        logging.exception("Impossibile avviare l'interfaccia grafica")
        print(f"Errore avvio GUI: {e}", file=sys.stderr)
        return 1
    try:
        run_app()
        return 0
    except Exception as e:
        logging.exception("Errore durante l'esecuzione dell'app")
        print(f"Errore: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
