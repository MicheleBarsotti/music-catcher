import subprocess
import sys
from pathlib import Path

from yt_music_downloader.main import build_parser, main


def test_build_parser_help():
    parser = build_parser()
    help_text = parser.format_help()
    assert "ytdl-run" in help_text or "yt-music-downloader" in help_text or "GUI" in help_text


def test_main_help_exits_zero(capsys):
    try:
        main(["--help"])
    except SystemExit as e:
        assert e.code == 0
    out = capsys.readouterr().out
    assert "--check" in out


def test_module_entry_help():
    # Run as module to ensure package importability from src layout in project context
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-c", "import sys; sys.path.insert(0, 'src'); from yt_music_downloader.main import main; raise SystemExit(main(['--help']))"]
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    assert proc.returncode == 0
    assert "--check" in (proc.stdout + proc.stderr)
