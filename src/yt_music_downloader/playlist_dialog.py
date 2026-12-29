"""Dialog to turn a playlist link into a CSV of download jobs."""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Callable

from .config import project_dir
from .csv_handler import DownloadJob, save_csv
from .downloader import fetch_playlist_entries
from .file_utils import sanitize_filename

CSV_HEADERS = ["url", "tipo", "nome_traccia", "testo"]


def _fmt_duration(seconds) -> str:
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return ""
    if total < 0:
        return ""
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


class PlaylistCsvDialog(tk.Toplevel):
    """Fetch playlist entries and let the user save a CSV."""

    def __init__(
        self,
        parent: tk.Misc,
        url: str,
        *,
        cookies: str = "",
        initialdir: str = "",
        logger: logging.Logger | None = None,
        on_load: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Playlist → CSV")
        self.geometry("1080x620")
        self.minsize(760, 420)
        self.url = url
        self.cookies = cookies or None
        self.initialdir = initialdir or str(project_dir())
        self.logger = logger or logging.getLogger(__name__)
        self.on_load = on_load
        self.entries: list[dict] = []
        self.playlist_title = "playlist"
        self.queue: "queue.Queue[tuple]" = queue.Queue()

        self._build_ui()
        self._start_fetch()
        self.after(120, self._poll_queue)

        try:
            self.transient(parent)
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(top, text="Playlist:").pack(side="left")
        ttk.Label(top, text=self.url, foreground="#555").pack(side="left", padx=6)
        self.status_var = tk.StringVar(value="Recupero elementi...")
        ttk.Label(top, textvariable=self.status_var).pack(side="right")

        opts = ttk.Frame(self)
        opts.pack(fill="x", padx=10, pady=2)
        self.tipo_var = tk.StringVar(value="audioonly")
        self.testo_var = tk.StringVar(value="no")
        ttk.Label(opts, text="tipo:").pack(side="left")
        ttk.Combobox(opts, textvariable=self.tipo_var, values=["audioonly", "video"], state="readonly", width=11).pack(side="left", padx=4)
        ttk.Label(opts, text="testo:").pack(side="left")
        ttk.Combobox(opts, textvariable=self.testo_var, values=["si", "no"], state="readonly", width=5).pack(side="left", padx=4)
        ttk.Separator(opts, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Button(opts, text="Seleziona tutti", command=lambda: self._set_all(True)).pack(side="left", padx=2)
        ttk.Button(opts, text="Deseleziona tutti", command=lambda: self._set_all(False)).pack(side="left", padx=2)
        ttk.Button(opts, text="Inverti", command=self._invert_all).pack(side="left", padx=2)
        ttk.Button(opts, text="Imposta nome...", command=self._edit_selected_name).pack(side="left", padx=8)

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        columns = ("inc", "idx", "titolo", "nome", "durata", "url")
        self.tree = ttk.Treeview(mid, columns=columns, show="headings", selectmode="extended")
        headings = {
            "inc": "incl.",
            "idx": "#",
            "titolo": "titolo",
            "nome": "nome_traccia",
            "durata": "durata",
            "url": "URL",
        }
        widths = {"inc": 50, "idx": 40, "titolo": 340, "nome": 220, "durata": 70, "url": 300}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="w", stretch=col in {"titolo", "url"})
        vsb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<space>", lambda _e: self._toggle_selected())

        hint = ttk.Label(
            self,
            text="Doppio clic su 'incl.' per includere/escludere; doppio clic su 'nome_traccia' per modificare il nome file. Spazio inverte le righe selezionate.",
        )
        hint.pack(fill="x", padx=10)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=8)
        ttk.Button(bottom, text="Crea CSV...", command=lambda: self._write_csv(False)).pack(side="left", padx=2)
        ttk.Button(bottom, text="Crea CSV e carica", command=lambda: self._write_csv(True)).pack(side="left", padx=2)
        ttk.Button(bottom, text="Ricarica", command=self._reload).pack(side="left", padx=2)
        ttk.Button(bottom, text="Chiudi", command=self.destroy).pack(side="right", padx=2)

    # --------------------------------------------------------------- fetch
    def _start_fetch(self) -> None:
        self.status_var.set("Recupero elementi...")

        def work() -> None:
            try:
                title, entries = fetch_playlist_entries(
                    self.url,
                    cookies_from_browser=self.cookies,
                    logger=self.logger,
                )
                self.queue.put(("ok", title, entries))
            except Exception as exc:  # noqa: BLE001 - shown in the dialog
                self.queue.put(("err", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _poll_queue(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                if item[0] == "ok":
                    self._load_entries(item[1], item[2])
                elif item[0] == "err":
                    self.status_var.set("Errore")
                    messagebox.showerror(
                        "Playlist",
                        f"Impossibile leggere la playlist:\n{item[1]}",
                        parent=self,
                    )
        except queue.Empty:
            pass
        except Exception:
            return
        try:
            if self.winfo_exists():
                self.after(120, self._poll_queue)
        except Exception:
            pass

    def _reload(self) -> None:
        self.entries = []
        self._populate()
        self._start_fetch()

    def _load_entries(self, title: str, entries: list[dict]) -> None:
        self.playlist_title = title or "playlist"
        self.entries = []
        for entry in entries:
            self.entries.append(
                {
                    "include": True,
                    "title": entry.get("title") or "Senza titolo",
                    "url": entry.get("url") or "",
                    "duration": entry.get("duration"),
                    "nome_traccia": "",
                }
            )
        self._populate()
        self.status_var.set(f"{len(self.entries)} elementi — {self.playlist_title}")

    def _populate(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, entry in enumerate(self.entries):
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    "si" if entry["include"] else "no",
                    i + 1,
                    entry["title"],
                    entry["nome_traccia"],
                    _fmt_duration(entry["duration"]),
                    entry["url"],
                ),
            )

    def _refresh_row(self, i: int) -> None:
        if not (0 <= i < len(self.entries)):
            return
        iid = str(i)
        if not self.tree.exists(iid):
            return
        entry = self.entries[i]
        self.tree.item(
            iid,
            values=(
                "si" if entry["include"] else "no",
                i + 1,
                entry["title"],
                entry["nome_traccia"],
                _fmt_duration(entry["duration"]),
                entry["url"],
            ),
        )

    # ------------------------------------------------------------- editing
    def _row_index_from_event(self, event) -> int | None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return None
        try:
            return int(iid)
        except ValueError:
            return None

    def _on_double_click(self, event) -> None:
        i = self._row_index_from_event(event)
        if i is None:
            return
        column = self.tree.identify_column(event.x)
        if column == "#1":
            self.entries[i]["include"] = not self.entries[i]["include"]
            self._refresh_row(i)
        elif column == "#4":
            self._edit_name(i)

    def _edit_name(self, i: int) -> None:
        current = self.entries[i]["nome_traccia"]
        value = simpledialog.askstring(
            "Nome file",
            "nome_traccia (vuoto = titolo automatico):",
            initialvalue=current,
            parent=self,
        )
        if value is None:
            return
        self.entries[i]["nome_traccia"] = value.strip()
        self._refresh_row(i)

    def _edit_selected_name(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Nome file", "Seleziona una o più righe.", parent=self)
            return
        value = simpledialog.askstring(
            "Nome file",
            "nome_traccia per le righe selezionate (vuoto = titolo automatico):",
            parent=self,
        )
        if value is None:
            return
        for iid in selected:
            try:
                i = int(iid)
            except ValueError:
                continue
            self.entries[i]["nome_traccia"] = value.strip()
            self._refresh_row(i)

    def _toggle_selected(self) -> None:
        for iid in self.tree.selection():
            try:
                i = int(iid)
            except ValueError:
                continue
            self.entries[i]["include"] = not self.entries[i]["include"]
            self._refresh_row(i)

    def _set_all(self, value: bool) -> None:
        for i, entry in enumerate(self.entries):
            entry["include"] = value
            self._refresh_row(i)

    def _invert_all(self) -> None:
        for i, entry in enumerate(self.entries):
            entry["include"] = not entry["include"]
            self._refresh_row(i)

    # --------------------------------------------------------------- export
    def _write_csv(self, load_after: bool) -> None:
        rows = [entry for entry in self.entries if entry["include"] and entry["url"]]
        if not rows:
            messagebox.showinfo("Nessun elemento", "Seleziona almeno un elemento.", parent=self)
            return

        default_name = "playlist_" + sanitize_filename(self.playlist_title, fallback="playlist") + ".csv"
        initialdir = self.initialdir
        session_title = self.playlist_title

        path = filedialog.asksaveasfilename(
            parent=self,
            title="Salva CSV playlist",
            defaultextension=".csv",
            initialdir=initialdir if Path(initialdir).is_dir() else str(project_dir()),
            initialfile=default_name,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return

        tipo = self.tipo_var.get() or "audioonly"
        testo = self.testo_var.get() or "no"
        jobs: list[DownloadJob] = []
        for idx, entry in enumerate(rows, start=1):
            nome = entry.get("nome_traccia", "")
            job = DownloadJob(
                index=idx,
                row_number=idx + 1,
                url=entry["url"],
                tipo=tipo,
                nome_traccia=nome,
                testo=testo,
                status="in attesa",
                raw={"url": entry["url"], "tipo": tipo, "nome_traccia": nome, "testo": testo},
                full_row={"url": entry["url"], "tipo": tipo, "nome_traccia": nome, "testo": testo},
            )
            jobs.append(job)

        try:
            save_csv(path, CSV_HEADERS, jobs)
        except Exception as exc:  # noqa: BLE001 - shown in the dialog
            messagebox.showerror("CSV", f"Errore salvataggio CSV:\n{exc}", parent=self)
            return

        self.status_var.set(f"CSV salvato: {path}")
        if load_after:
            if self.on_load:
                self.on_load(path)
            messagebox.showinfo("CSV creato", f"CSV creato e caricato:\n{path} ({session_title})", parent=self)
            self.destroy()
        else:
            messagebox.showinfo("CSV creato", f"CSV salvato in:\n{path}", parent=self)
