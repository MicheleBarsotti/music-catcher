# music-catcher

A desktop application for downloading **audio (MP3)** and **video (MP4)** from YouTube and other sites supported by [`yt-dlp`](https://github.com/yt-dlp/yt-dlp). Use it either from a CSV job list or by pasting a link directly ("catcher" workflow), with a dedicated dialog that turns playlists into CSV jobs.

> The repository is `music-catcher`; the Python package and console scripts keep the `yt-music-downloader` / `ytdl-run` names.

![Music Catcher GUI](docs/images/gui.png)
*The desktop interface: quick-paste bar, CSV queue, destination and cookie settings, progress and logs.*

> **Legal notice:** use this tool only for content you own, that is under a free license, or that you are explicitly authorized to download. Downloading or redistributing copyrighted music, video, or lyrics may violate copyright law and platform terms of service. Lyrics (`.lrc` / `.txt`) are copyrighted too: only keep material you have rights to.

## Features

- **Desktop GUI** (Tkinter/ttk) with downloads running in a background thread, live progress, timestamped logs, and clean cooperative cancellation.
- **Two input modes**: batch CSV (`url,tipo,nome_traccia,testo`) or quick paste of any `http(s)` link.
- **Playlist → CSV dialog**: paste a playlist/channel link and get a window to select entries, edit output names, choose type/lyrics, and save or load the resulting CSV immediately.
- **MP3 audio** (`audioonly`): best audio converted with FFmpeg at high quality, with metadata and cover art embedded when available (via `mutagen`).
- **MP4 video** (`video`): best reasonable video+audio merged into MP4.
- **Multi-site support** via `yt-dlp`, plus automatic multi-client fallback for YouTube when the default client cannot expose streams.
- **YouTube EJS support**: `yt-dlp-ejs` is bundled and the app auto-detects `deno` / `node` / `quickjs` / `bun`.
- **Optional lyrics** via [LRCLIB](https://lrclib.net) (public community source, no login or API key): synchronized `.lrc`, plain `.txt`, or "not found" — never fabricated.
- **Safe filenames** (Linux-friendly, preserves accented characters), no overwrites (existing files are skipped).
- **Resume support**: `download_state.json` in the destination folder lets you skip already completed jobs for the same CSV + destination.
- **Rate-limit friendly**: small polite delays between requests/downloads; the queue stops on `rate-limited` / `429` instead of hammering every item.

## How it works

![User workflow](docs/images/workflow.png)
*From a pasted link or CSV to MP3/MP4 output, including the playlist-to-CSV step and the rate-limit safeguard.*

## Requirements

| Requirement | Purpose | Notes |
| --- | --- | --- |
| **Python 3.12** | Runtime | Pinned in `.python-version`; `pyproject.toml` allows `>=3.10` |
| **[uv](https://docs.astral.sh/uv/)** | Dependency and environment manager | No global `pip`, no manual venv activation |
| **FFmpeg** | Audio conversion, merge, metadata | Required for MP3/MP4 output |
| **Tkinter** (`python3-tk`) | GUI | Usually bundled with system Python on Ubuntu |
| **JS runtime** (`deno` or `node`) | YouTube EJS challenge solving | Auto-detected; `yt-dlp-ejs` is installed by `uv sync` |

On Ubuntu / Debian:

```bash
sudo apt update
sudo apt install -y ffmpeg python3-tk nodejs
```

Install `uv` if needed (see https://docs.astral.sh/uv/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## Quick start on a new machine

```bash
git clone git@github.com:MicheleBarsotti/music-catcher.git
cd music-catcher
uv sync
uv run ytdl-run --check
uv run ytdl-run
```

- `uv sync` creates `.venv` and installs the exact locked dependencies from `uv.lock`.
- `ytdl-run --check` verifies `yt-dlp`, FFmpeg, and the JavaScript runtime (exit code 0 means ready).
- `ytdl-run` (also `ytdl-gui`, `yt-music-downloader`) launches the GUI. You can also run `./run.sh`.

No downloaded media, local configuration, or cookies are transferred with the repository; set your destination and preferences in the GUI on first launch.

## Using the GUI

The interface is in Italian. Here is a quick label guide:

| UI label | Meaning |
| --- | --- |
| `Incolla link` / `Incolla` | Paste link field / paste from clipboard |
| `Accoda` | Add link to the queue |
| `Accoda e scarica` | Add link and start downloading |
| `Playlist → CSV` | Open the playlist-to-CSV dialog |
| `Avvia download` / `Interrompi` | Start downloads / stop |
| `Salva pref.` | Save preferences (`app_config.json`) |
| `Cookie browser/file` | Optional browser profile or Netscape `cookies.txt` |
| `Cartella destinazione` | Output folder |

### Quick paste (catcher mode)

1. Paste a URL into **Incolla link** (or click **Incolla** to read the clipboard).
2. Choose `video` or `audioonly`.
3. Click **Accoda** to enqueue, or **Accoda e scarica** to start immediately.
4. If no destination is set yet, the app asks for one and creates `download_rapidi.csv` in that folder when starting without a CSV.
5. If the link is a playlist (or contains `list=`), the **Playlist → CSV** dialog opens automatically.

### Playlist → CSV dialog

- Fetches playlist/channel entries without downloading anything.
- Toggle individual entries in the **incl.** column (double-click), double-click **nome_traccia** to set a custom filename, or use **Seleziona tutti** / **Deseleziona tutti** / **Inverti** / **Imposta nome...** (`Space` toggles selected rows).
- Pick `tipo` (`audioonly` or `video`) and `testo` (`si` or `no`) for all generated rows.
- **Crea CSV...** saves the CSV; **Crea CSV e carica** saves it and loads it straight into the download queue.

### CSV batch mode

Exact header:

```csv
url,tipo,nome_traccia,testo
```

| Column | Values | Description |
| --- | --- | --- |
| `url` | any `http(s)` URL | Video or playlist URL supported by `yt-dlp` |
| `tipo` | `audioonly` \| `video` | MP3 audio or MP4 video |
| `nome_traccia` | string (may be empty) | Output filename without extension; empty uses the sanitized video title |
| `testo` | `si` \| `no` | Attempt lyrics lookup (audio only) |

Example (`examples/brani_esempio.csv` is included):

```csv
url,tipo,nome_traccia,testo
https://www.youtube.com/watch?v=VIDEO_ID,audioonly,My Song,si
https://www.youtube.com/watch?v=VIDEO_ID,video,My Video,no
```

Blank lines are ignored, UTF-8 and accented characters are handled, and invalid rows are reported individually without blocking the rest of the queue.

### Cookies and authentication

Cookies are **optional and off by default** — the app does not read your browser cookies unless you explicitly configure it. In **Cookie browser/file** you can put:

- a dedicated browser profile, e.g. `chrome:Profile 2` (format `BROWSER[+KEYRING][:PROFILE][::CONTAINER]`), or
- the absolute path to a Netscape-format `cookies.txt` exported from that profile.

Use a separate profile/account rather than your main or work browser profile. Close the browser when using direct browser-cookie access. The setting is saved only in `app_config.json`, which is gitignored, and `cookies.txt` is also gitignored.

## How downloads work

- `audioonly` → best audio → **MP3** (`libmp3lame`, high quality), metadata and cover art when available → `<name>.mp3`.
- `video` → best video+audio → **MP4** → `<name>.mp4`.
- `testo=si` → LRCLIB lookup → `<name>.lrc` (synchronized), otherwise `<name>.txt` (plain text), otherwise "testo non trovato".
- Existing target files are never overwritten (`saltato` / "già presente").
- Playlist URLs are expanded into individual entries and downloaded into the same destination folder.
- Per-job errors are isolated; the remaining jobs continue unless a rate limit is detected.
- `download_state.json` in the destination enables resuming/skipping completed jobs for the same CSV + destination.
- YouTube extraction uses a multi-client fallback and the detected JS runtime (`yt-dlp-ejs`), with polite delays (`sleep_requests=0.75`, `sleep_interval=3`, `max_sleep_interval=6`). On `rate-limited` / `429`, the queue stops so you can wait (~1 hour) instead of extending the block.

## Local files and version control

Versioned: source code, tests, docs, `pyproject.toml`, `uv.lock`, helper scripts, and `examples/`.

Ignored by `.gitignore`: `.venv/`, `.uv-cache/`, `.yt-dlp-cache/`, `.cache/`, `.config/`, Python/pytest caches, `e2e_output/` and downloaded media (`.mp3`, `.mp4`, `.m4a`, `.webm`, ...), lyrics (`.lrc`, `.srt`), logs, `app_config.json`, `download_state.json`, local CSVs, `cookies.txt`, and secrets.

## Optional: global shell command

`./install-global-command.sh` **only generates** `bashrc-snippet-ytdl.txt` inside the project and prints it; it does not modify files outside the repo. If you choose to apply it manually, add/replace the `# YTDL CONFIG ... # END YTDL CONFIG` block in `~/.bashrc` to get `ytdl-run` from any directory.

## Development

```bash
uv sync
uv run pytest
uv run ytdl-run --check
uv lock --check
```

Unit tests mock `yt_dlp` and network calls — no real downloads are performed.

![Architecture](docs/images/architecture.png)
*Module overview: GUI and playlist dialog feed the downloader, which coordinates `yt-dlp`/EJS, FFmpeg, LRCLIB, state and logs.*


| Path | Responsibility |
| --- | --- |
| `src/yt_music_downloader/main.py` | CLI entry point (`--version`, `--check`, GUI launch) |
| `src/yt_music_downloader/config.py` | Paths, `AppConfig`, FFmpeg/JS-runtime detection |
| `src/yt_music_downloader/gui.py` | Tkinter app, thread-safe queue, state/resume, logs |
| `src/yt_music_downloader/downloader.py` | `yt-dlp` orchestration, clients, EJS, cookies, rate-limit handling |
| `src/yt_music_downloader/playlist_dialog.py` | Playlist fetch and CSV builder window |
| `src/yt_music_downloader/csv_handler.py` | CSV parsing, validation, saving |
| `src/yt_music_downloader/lyrics.py` | LRCLIB client and lyric file writing |
| `src/yt_music_downloader/file_utils.py` | URL checks and filename helpers |
| `tests/` | `pytest` suite (24 tests) |

## Contributing

Contributions are welcome. To keep the project easy to maintain:

1. Branch from `main` in your own checkout (or a separate git worktree) and keep changes focused.
2. Follow the existing Python 3.12 conventions: type hints, `from __future__ import annotations`, small helpers, consistent formatting (`.editorconfig`).
3. Add or update offline unit tests in `tests/` for any behavior change; keep tests mocked and deterministic.
4. Before opening a pull request, run `uv run pytest`, `uv run ytdl-run --check`, and `uv lock --check` (after dependency changes).
5. Never commit downloaded media, lyrics, logs, `app_config.json`, `download_state.json`, `cookies.txt`, or credentials — `.gitignore` already excludes them.
6. In the PR description, state what changed, why, how you verified it, and any `yt-dlp` / YouTube caveats.
7. When bumping `yt-dlp` or `yt-dlp-ejs`, update `uv.lock` and re-verify EJS extraction on a real URL.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `No supported JavaScript runtime`, `Signature solving failed`, `n challenge failed`, `SABR-only` | Missing JS runtime or outdated `yt-dlp` | Install `deno` or `nodejs`, run `uv run ytdl-run --check`, then `uv lock --upgrade-package yt-dlp && uv sync` |
| `The current session has been rate-limited` / `429` | YouTube throttled the IP/session | The queue stops automatically; wait about an hour, reduce batch size, consider a dedicated cookie profile |
| `This video is not available` | Client/SABR issue, region lock, members-only, or DRM | Check runtime and cookies, update `yt-dlp`; some content remains unavailable |
| `ffmpeg: NON TROVATO` | FFmpeg not on `PATH` | `sudo apt install -y ffmpeg`, or set its path in the GUI |
| GUI fails to start (`Tkinter`) | `python3-tk` missing | `sudo apt install -y python3-tk` |

## Stack

[`yt-dlp`](https://github.com/yt-dlp/yt-dlp) · `yt-dlp-ejs` · FFmpeg · `mutagen` · [LRCLIB](https://lrclib.net) · Tkinter · [`uv`](https://docs.astral.sh/uv/)
