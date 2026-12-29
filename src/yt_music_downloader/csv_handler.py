"""CSV parsing and validation for download jobs."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .file_utils import is_supported_url, sanitize_filename

REQUIRED_HEADERS = ["url", "tipo", "nome_traccia", "testo"]
ALLOWED_TIPI = {"audioonly", "video"}
ALLOWED_TESTO = {"si", "no"}


@dataclass
class DownloadJob:
    index: int
    url: str
    tipo: str
    nome_traccia: str
    testo: str
    status: str = "in attesa"
    generated_file: str = ""
    message: str = ""
    row_number: int = 0
    raw: dict[str, Any] = field(default_factory=dict)
    full_row: dict[str, str] = field(default_factory=dict)

    @property
    def wants_lyrics(self) -> bool:
        # Attempt lyrics when requested; saved next to generated media file (same stem)
        return self.testo == "si"

    def sync_full_row(self) -> None:
        """Update full_row required fields from current job values."""
        if not self.full_row:
            self.full_row = {}
        # Update using canonical keys if present, else try to find case-insensitively
        def set_key(canon: str, value: str) -> None:
            # prefer existing key matching canon ignoring case
            for k in list(self.full_row.keys()):
                if _normalize_header(k) == canon:
                    self.full_row[k] = value
                    return
            self.full_row[canon] = value

        set_key("url", self.url)
        set_key("tipo", self.tipo)
        set_key("nome_traccia", self.nome_traccia)
        set_key("testo", self.testo)


def _normalize_header(h: str) -> str:
    return (h or "").strip().lstrip("\ufeff").lower()


def _normalize_row(row: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (row or {}).items():
        key = _normalize_header(str(k))
        if not key:
            continue
        if v is None:
            val = ""
        else:
            val = str(v)
        out[key] = val.strip()
    return out


def _full_row_from_reader(raw: dict[str, Any], fieldnames: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k in fieldnames:
        v = (raw or {}).get(k, "")
        if v is None:
            v = ""
        out[str(k)] = str(v).strip()
    # include any extra keys not in fieldnames
    for k, v in (raw or {}).items():
        if k is None:
            continue
        ks = str(k)
        if ks not in out:
            out[ks] = "" if v is None else str(v).strip()
    return out


def validate_job_fields(url: str, tipo: str, nome_traccia: str, testo: str) -> tuple[bool, str, dict[str, str]]:
    errors = []
    norm_url = (url or "").strip()
    norm_tipo = (tipo or "").strip().lower()
    norm_nome = sanitize_filename((nome_traccia or "").strip(), fallback="") if (nome_traccia or "").strip() else ""
    norm_testo = (testo or "").strip().lower()

    if not norm_url:
        errors.append("URL mancante")
    elif not is_supported_url(norm_url):
        errors.append("URL non valido (deve iniziare con http:// o https://)")

    if norm_tipo not in ALLOWED_TIPI:
        errors.append("tipo non valido (usa 'audioonly' o 'video')")

    if norm_testo not in ALLOWED_TESTO:
        errors.append("testo non valido (usa 'si' o 'no')")

    normalized = {
        "url": norm_url,
        "tipo": norm_tipo if norm_tipo in ALLOWED_TIPI else norm_tipo,
        "nome_traccia": norm_nome,
        "testo": norm_testo if norm_testo in ALLOWED_TESTO else norm_testo,
    }
    if errors:
        return False, "; ".join(errors), normalized
    return True, "", normalized


def load_csv(csv_path: str | Path) -> tuple[list[str], list[DownloadJob]]:
    """Read CSV returning (headers, jobs), preserving extra columns/rows data."""
    path = Path(csv_path)
    if not path.exists():
        raise ValueError(f"File CSV non trovato: {path}")

    jobs: list[DownloadJob] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("CSV vuoto o intestazione mancante")
        headers = [str(h) for h in reader.fieldnames]
        norm_headers = [_normalize_header(h) for h in headers]
        missing = [h for h in REQUIRED_HEADERS if h not in norm_headers]
        if missing:
            raise ValueError(
                "Intestazione CSV non valida. Richiesta esatta: "
                + ",".join(REQUIRED_HEADERS)
                + f" (mancanti: {', '.join(missing)})"
            )

        idx = 0
        for row_number, raw in enumerate(reader, start=2):
            norm = _normalize_row(raw)
            if not any((norm.get(h) or "").strip() for h in REQUIRED_HEADERS):
                continue
            idx += 1
            ok, msg, fields = validate_job_fields(
                norm.get("url", ""),
                norm.get("tipo", ""),
                norm.get("nome_traccia", ""),
                norm.get("testo", ""),
            )
            full_row = _full_row_from_reader(raw, headers)
            job = DownloadJob(
                index=idx,
                row_number=row_number,
                url=fields["url"],
                tipo=fields["tipo"],
                nome_traccia=fields["nome_traccia"],
                testo=fields["testo"],
                status="in attesa" if ok else "errore",
                message=msg,
                raw=norm,
                full_row=full_row,
            )
            jobs.append(job)
    return headers, jobs


def read_jobs(csv_path: str | Path) -> list[DownloadJob]:
    """Read and validate jobs from CSV file (compat wrapper)."""
    _, jobs = load_csv(csv_path)
    return jobs


def save_csv(csv_path: str | Path, headers: list[str], jobs: list[DownloadJob]) -> None:
    """Save jobs to CSV, preserving headers/extra columns."""
    path = Path(csv_path)
    headers = [str(h) for h in (headers or REQUIRED_HEADERS.copy())]
    norm_headers = [_normalize_header(h) for h in headers]
    # ensure required headers exist
    for req in REQUIRED_HEADERS:
        if req not in norm_headers:
            headers.append(req)
            norm_headers.append(req)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for job in jobs:
            job.sync_full_row()
            row = {h: "" for h in headers}
            # start from full_row values
            for k, v in (job.full_row or {}).items():
                if k in row:
                    row[k] = v
                else:
                    # try case-insensitive match to header
                    nk = _normalize_header(k)
                    for h in headers:
                        if _normalize_header(h) == nk:
                            row[h] = v
                            break
            # enforce canonical required fields by header name match
            for canon, value in (("url", job.url), ("tipo", job.tipo), ("nome_traccia", job.nome_traccia), ("testo", job.testo)):
                placed = False
                for h in headers:
                    if _normalize_header(h) == canon:
                        row[h] = value
                        placed = True
                        break
                if not placed:
                    row[canon] = value
            writer.writerow(row)


def jobs_to_table_rows(jobs: list[DownloadJob]) -> list[dict[str, str]]:
    return [
        {
            "url": j.url,
            "tipo": j.tipo,
            "nome_traccia": j.nome_traccia,
            "testo": j.testo,
            "stato": j.status,
            "file_generato": j.generated_file,
            "messaggio": j.message,
        }
        for j in jobs
    ]
