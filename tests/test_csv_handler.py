from pathlib import Path

import pytest

from yt_music_downloader.csv_handler import read_jobs, validate_job_fields


def write_csv(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "brani.csv"
    p.write_text(content, encoding="utf-8")
    return p


def test_read_jobs_valid_and_normalization(tmp_path: Path):
    csv = write_csv(
        tmp_path,
        "url,tipo,nome_traccia,testo\n"
        " https://www.youtube.com/watch?v=abc , audioonly ,  Canzone bella  , SI \n"
        "https://youtu.be/def,video,Video càfé,no\n",
    )
    jobs = read_jobs(csv)
    assert len(jobs) == 2
    assert jobs[0].url == "https://www.youtube.com/watch?v=abc"
    assert jobs[0].tipo == "audioonly"
    assert jobs[0].testo == "si"
    assert jobs[0].status == "in attesa"
    assert jobs[1].nome_traccia == "Video càfé"
    assert jobs[1].tipo == "video"


def test_read_jobs_skips_empty_rows_and_reports_invalid(tmp_path: Path):
    csv = write_csv(
        tmp_path,
        "url,tipo,nome_traccia,testo\n"
        "\n"
        "ftp://example.com/notyt,audioonly,Brano,si\n"
        "https://www.youtube.com/watch?v=abc,invalid,Brano,forse\n",
    )
    jobs = read_jobs(csv)
    assert len(jobs) == 2
    assert jobs[0].status == "errore"
    assert "URL non valido" in jobs[0].message
    assert jobs[1].status == "errore"
    assert "tipo" in jobs[1].message or "testo" in jobs[1].message


def test_invalid_header_raises(tmp_path: Path):
    csv = write_csv(tmp_path, "url,tipo,nome\nhttps://www.youtube.com/watch?v=1,audioonly,x\n")
    with pytest.raises(ValueError):
        read_jobs(csv)


def test_validate_job_fields():
    ok, msg, norm = validate_job_fields("https://www.youtube.com/watch?v=1", "video", "", "no")
    assert ok
    assert msg == ""
    assert norm["nome_traccia"] == ""
    # Any http(s) URL is accepted (yt-dlp supports many sites)
    ok, msg, _ = validate_job_fields("https://vimeo.com/76979871", "video", "", "no")
    assert ok and msg == ""
    ok, msg, _ = validate_job_fields("notaurl", "audioonly", "A", "si")
    assert not ok
    assert msg
