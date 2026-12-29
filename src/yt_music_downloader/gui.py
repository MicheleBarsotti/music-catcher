"""Tkinter GUI for yt-music-downloader."""

from __future__ import annotations

import logging
import queue
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk

from .config import AppConfig, detect_ffmpeg, detect_js_runtime, ffmpeg_install_hint, get_log_path, get_state_path
from .csv_handler import DownloadJob, load_csv, save_csv, validate_job_fields
from .downloader import DownloadCancelled, is_rate_limit_error, process_job
from .file_utils import is_playlist_url, load_json, save_json
from .playlist_dialog import PlaylistCsvDialog


def _ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class DownloadApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("yt-downloader - YouTube + altri siti")
        self.root.geometry("1200x760")

        self.app_config = AppConfig.load()
        self.csv_path_var = tk.StringVar(value="")
        self.dest_path_var = tk.StringVar(value=self.app_config.last_destination or "")
        self.ffmpeg_var = tk.StringVar(value=self.app_config.ffmpeg_location or "")
        self.cookies_var = tk.StringVar(value=getattr(self.app_config, "cookies_from_browser", "") or "")
        self.progress_var = tk.StringVar(value="0/0 completati")
        self.recent_csv_var = tk.StringVar(value="")
        self.quick_url_var = tk.StringVar(value="")
        self.quick_tipo_var = tk.StringVar(value="video")
        self.playlist_dialog: PlaylistCsvDialog | None = None

        self.csv_headers: list[str] = ["url", "tipo", "nome_traccia", "testo"]
        self.jobs: list[DownloadJob] = []
        self.ui_queue: "queue.Queue[tuple]" = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.cancel_event = threading.Event()
        self.is_running = False
        self.logger = logging.getLogger("yt_music_downloader")
        self._file_handler: logging.Handler | None = None

        self._build_ui()
        self._refresh_recent_csv_combo()
        self._poll_ui_queue()

        if not detect_ffmpeg(self.ffmpeg_var.get().strip()):
            self.log(f"ATTENZIONE: {ffmpeg_install_hint()}")
        if not detect_js_runtime():
            self.log("ATTENZIONE: nessun JS runtime (deno/node) trovato: YouTube EJS potrebbe fallire.")

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)

        row1 = ttk.Frame(top)
        row1.pack(fill="x", pady=2)
        ttk.Button(row1, text="Seleziona CSV", command=self.select_csv).pack(side="left")
        ttk.Entry(row1, textvariable=self.csv_path_var, state="readonly").pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(row1, text="Recenti:").pack(side="left")
        self.recent_combo = ttk.Combobox(row1, textvariable=self.recent_csv_var, state="readonly", width=40)
        self.recent_combo.pack(side="left", padx=4)
        ttk.Button(row1, text="Riapri CSV", command=self.open_recent_csv).pack(side="left")

        row2 = ttk.Frame(top)
        row2.pack(fill="x", pady=2)
        ttk.Button(row2, text="Seleziona cartella di destinazione", command=self.select_destination).pack(side="left")
        ttk.Entry(row2, textvariable=self.dest_path_var, state="readonly").pack(side="left", fill="x", expand=True, padx=6)

        row3 = ttk.Frame(top)
        row3.pack(fill="x", pady=2)
        ttk.Label(row3, text="FFmpeg (opzionale):").pack(side="left")
        ttk.Entry(row3, textvariable=self.ffmpeg_var, width=28).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(row3, text="Cookie browser/file:").pack(side="left")
        ttk.Entry(row3, textvariable=self.cookies_var, width=22).pack(side="left", padx=6)
        ttk.Button(row3, text="Salva pref.", command=self.save_preferences).pack(side="left", padx=2)
        self.start_btn = ttk.Button(row3, text="Avvia download", command=self.start_downloads)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(row3, text="Interrompi", command=self.stop_downloads, state="disabled")
        self.stop_btn.pack(side="left")

        row4 = ttk.Frame(top)
        row4.pack(fill="x", pady=2)
        ttk.Label(row4, textvariable=self.progress_var).pack(side="left")
        self.overall_pb = ttk.Progressbar(row4, mode="determinate")
        self.overall_pb.pack(side="left", fill="x", expand=True, padx=8)

        row5 = ttk.Frame(top)
        row5.pack(fill="x", pady=2)
        ttk.Label(row5, text="Incolla link:").pack(side="left")
        ttk.Entry(row5, textvariable=self.quick_url_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Combobox(row5, textvariable=self.quick_tipo_var, values=["video", "audioonly"], state="readonly", width=10).pack(side="left")
        ttk.Button(row5, text="Incolla", command=self.paste_to_quick).pack(side="left", padx=2)
        ttk.Button(row5, text="Accoda", command=self.quick_add).pack(side="left", padx=2)
        ttk.Button(row5, text="Accoda e scarica", command=self.quick_add_and_start).pack(side="left", padx=2)
        ttk.Button(row5, text="Playlist → CSV", command=self.open_playlist_dialog).pack(side="left", padx=2)

        mid = ttk.Frame(self.root)
        mid.pack(fill="both", expand=True, **pad)
        columns = ("url", "tipo", "nome_traccia", "testo", "stato", "file_generato", "messaggio")
        self.tree = ttk.Treeview(mid, columns=columns, show="headings")
        headings = {
            "url": "URL", "tipo": "tipo", "nome_traccia": "nome_traccia", "testo": "testo",
            "stato": "stato", "file_generato": "file generato", "messaggio": "messaggio",
        }
        widths = {"url": 280, "tipo": 80, "nome_traccia": 170, "testo": 50, "stato": 110, "file_generato": 220, "messaggio": 260}
        for c in columns:
            self.tree.heading(c, text=headings[c])
            self.tree.column(c, width=widths[c], anchor="w", stretch=True)
        vsb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(mid, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        mid.rowconfigure(0, weight=1)
        mid.columnconfigure(0, weight=1)

        edit_frame = ttk.LabelFrame(self.root, text="Modifica riga CSV")
        edit_frame.pack(fill="x", **pad)
        self.edit_url = tk.StringVar()
        self.edit_tipo = tk.StringVar(value="audioonly")
        self.edit_nome = tk.StringVar()
        self.edit_testo = tk.StringVar(value="no")

        r = ttk.Frame(edit_frame)
        r.pack(fill="x", padx=6, pady=3)
        ttk.Label(r, text="URL:").grid(row=0, column=0, sticky="w")
        ttk.Entry(r, textvariable=self.edit_url, width=80).grid(row=0, column=1, columnspan=5, sticky="ew", padx=4)
        ttk.Label(r, text="tipo:").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(r, textvariable=self.edit_tipo, values=["audioonly", "video"], state="readonly", width=12).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(r, text="nome_traccia:").grid(row=1, column=2, sticky="w")
        ttk.Entry(r, textvariable=self.edit_nome, width=30).grid(row=1, column=3, sticky="w", padx=4)
        ttk.Label(r, text="testo:").grid(row=1, column=4, sticky="w")
        ttk.Combobox(r, textvariable=self.edit_testo, values=["si", "no"], state="readonly", width=6).grid(row=1, column=5, sticky="w", padx=4)
        r.columnconfigure(1, weight=1)

        b = ttk.Frame(edit_frame)
        b.pack(fill="x", padx=6, pady=3)
        self.btn_new = ttk.Button(b, text="Nuova riga", command=self.add_row)
        self.btn_new.pack(side="left", padx=2)
        self.btn_update = ttk.Button(b, text="Aggiorna riga selezionata", command=self.update_selected_row)
        self.btn_update.pack(side="left", padx=2)
        self.btn_delete = ttk.Button(b, text="Elimina riga", command=self.delete_selected_row)
        self.btn_delete.pack(side="left", padx=2)
        self.btn_save = ttk.Button(b, text="Salva CSV", command=self.save_csv_file)
        self.btn_save.pack(side="left", padx=2)
        self.btn_save_as = ttk.Button(b, text="Salva CSV come...", command=self.save_csv_as)
        self.btn_save_as.pack(side="left", padx=2)
        self.btn_reload = ttk.Button(b, text="Ricarica CSV", command=self.reload_csv)
        self.btn_reload.pack(side="left", padx=2)

        self.tree.bind("<<TreeviewSelect>>", self.on_row_select)

        bottom = ttk.LabelFrame(self.root, text="Log")
        bottom.pack(fill="both", expand=False, **pad)
        self.log_text = tk.Text(bottom, height=9, wrap="word", state="disabled")
        log_vsb = ttk.Scrollbar(bottom, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_vsb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_vsb.pack(side="right", fill="y")

    def _refresh_recent_csv_combo(self) -> None:
        existing = [p for p in self.app_config.recent_csvs if Path(p).exists()]
        self.app_config.recent_csvs = existing
        self.recent_combo["values"] = existing
        if existing and not self.recent_csv_var.get():
            self.recent_csv_var.set(existing[0])

    def save_preferences(self) -> None:
        self.app_config.ffmpeg_location = self.ffmpeg_var.get().strip()
        self.app_config.cookies_from_browser = self.cookies_var.get().strip()
        if self.dest_path_var.get().strip():
            self.app_config.last_destination = self.dest_path_var.get().strip()
        self.app_config.save()
        self.log("Preferenze salvate in app_config.json")

    def select_csv(self) -> None:
        path = filedialog.askopenfilename(title="Seleziona CSV", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if path:
            self.load_csv(path)

    def open_recent_csv(self) -> None:
        path = self.recent_csv_var.get().strip()
        if not path:
            messagebox.showinfo("CSV recenti", "Nessun CSV recente selezionato.")
            return
        if not Path(path).exists():
            messagebox.showerror("CSV recenti", "Il file CSV selezionato non esiste più.")
            self._refresh_recent_csv_combo()
            return
        self.load_csv(path)

    def load_csv(self, path: str) -> None:
        try:
            headers, jobs = load_csv(path)
        except Exception as e:
            messagebox.showerror("Errore CSV", str(e))
            self.log(f"Errore lettura CSV: {e}")
            return
        self.csv_path_var.set(path)
        self.csv_headers = headers or ["url", "tipo", "nome_traccia", "testo"]
        self.jobs = jobs
        self.app_config.add_recent_csv(path)
        self.app_config.save()
        self._refresh_recent_csv_combo()
        self._populate_table()
        self._update_progress()
        self.log(f"CSV caricato: {path} ({len(jobs)} righe)")

    def reload_csv(self) -> None:
        path = self.csv_path_var.get().strip()
        if not path:
            messagebox.showinfo("Ricarica CSV", "Nessun CSV selezionato.")
            return
        if self.is_running:
            messagebox.showwarning("Ricarica CSV", "Impossibile ricaricare durante il download.")
            return
        self.load_csv(path)

    def select_destination(self) -> None:
        path = filedialog.askdirectory(title="Seleziona cartella di destinazione")
        if path:
            self.dest_path_var.set(path)
            self.app_config.last_destination = path
            self.app_config.save()
            self.log(f"Cartella destinazione: {path}")

    def _populate_table(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for job in self.jobs:
            self.tree.insert("", "end", iid=str(job.index), values=(
                job.url, job.tipo, job.nome_traccia, job.testo, job.status, job.generated_file, job.message
            ))

    def _update_job_row(self, job: DownloadJob) -> None:
        iid = str(job.index)
        if self.tree.exists(iid):
            self.tree.item(iid, values=(
                job.url, job.tipo, job.nome_traccia, job.testo, job.status, job.generated_file, job.message
            ))

    def _update_progress(self) -> None:
        total = len(self.jobs)
        done = sum(1 for j in self.jobs if j.status in {"completato", "saltato", "errore"})
        completed_count = sum(1 for j in self.jobs if j.status == "completato")
        self.progress_var.set(f"{done}/{total} completati")
        self.overall_pb["maximum"] = max(total, 1)
        self.overall_pb["value"] = done
        self.root.title(f"yt-downloader - {done}/{total} (ok: {completed_count})")

    def log(self, msg: str) -> None:
        line = f"[{_ts()}] {msg}\n"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        try:
            self.logger.info(msg)
        except Exception:
            pass

    def _setup_file_logging(self, destination: Path) -> None:
        log_path = get_log_path(destination)
        try:
            if self._file_handler:
                self.logger.removeHandler(self._file_handler)
                self._file_handler.close()
            handler = logging.FileHandler(log_path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self.logger.setLevel(logging.INFO)
            self.logger.addHandler(handler)
            self._file_handler = handler
            self.log(f"Log file: {log_path}")
        except Exception as e:
            self.log(f"Impossibile configurare log file: {e}")

    def _selected_job(self) -> DownloadJob | None:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            idx = int(sel[0])
        except Exception:
            return None
        for j in self.jobs:
            if j.index == idx:
                return j
        return None

    def on_row_select(self, _event=None) -> None:
        job = self._selected_job()
        if not job:
            return
        self.edit_url.set(job.url)
        self.edit_tipo.set(job.tipo if job.tipo in {"audioonly", "video"} else "audioonly")
        self.edit_nome.set(job.nome_traccia)
        self.edit_testo.set(job.testo if job.testo in {"si", "no"} else "no")

    def _ensure_editable(self) -> bool:
        if self.is_running:
            messagebox.showwarning("Modifica CSV", "Interrompi il download prima di modificare il CSV.")
            return False
        return True

    def _reindex_jobs(self) -> None:
        for i, j in enumerate(self.jobs, start=1):
            j.index = i

    def add_row(self) -> None:
        if not self._ensure_editable():
            return
        url = self.edit_url.get().strip()
        tipo = self.edit_tipo.get().strip().lower() or "audioonly"
        nome = self.edit_nome.get().strip()
        testo = self.edit_testo.get().strip().lower() or "no"
        ok, msg, fields = validate_job_fields(url, tipo, nome, testo)
        job = DownloadJob(
            index=len(self.jobs) + 1,
            row_number=0,
            url=fields["url"], tipo=fields["tipo"], nome_traccia=fields["nome_traccia"], testo=fields["testo"],
            status="in attesa" if ok else "errore",
            message=msg,
            raw={"url": fields["url"], "tipo": fields["tipo"], "nome_traccia": fields["nome_traccia"], "testo": fields["testo"]},
            full_row={"url": fields["url"], "tipo": fields["tipo"], "nome_traccia": fields["nome_traccia"], "testo": fields["testo"]},
        )
        self.jobs.append(job)
        self._populate_table()
        self._update_progress()
        self.log(f"Riga aggiunta ({'valida' if ok else 'con errori: ' + msg})")

    def update_selected_row(self) -> None:
        if not self._ensure_editable():
            return
        job = self._selected_job()
        if not job:
            messagebox.showinfo("Modifica riga", "Seleziona una riga dalla tabella.")
            return
        url = self.edit_url.get().strip()
        tipo = self.edit_tipo.get().strip().lower()
        nome = self.edit_nome.get().strip()
        testo = self.edit_testo.get().strip().lower()
        ok, msg, fields = validate_job_fields(url, tipo, nome, testo)
        job.url = fields["url"]
        job.tipo = fields["tipo"]
        job.nome_traccia = fields["nome_traccia"]
        job.testo = fields["testo"]
        job.status = "in attesa" if ok else "errore"
        job.message = msg
        job.generated_file = ""
        job.raw.update({"url": job.url, "tipo": job.tipo, "nome_traccia": job.nome_traccia, "testo": job.testo})
        job.sync_full_row()
        self._update_job_row(job)
        self._update_progress()
        self.log(f"Riga {job.index} aggiornata" + ("" if ok else f" (errori: {msg})"))

    def delete_selected_row(self) -> None:
        if not self._ensure_editable():
            return
        job = self._selected_job()
        if not job:
            messagebox.showinfo("Elimina riga", "Seleziona una riga dalla tabella.")
            return
        if not messagebox.askyesno("Elimina riga", "Eliminare la riga selezionata dal CSV corrente?"):
            return
        self.jobs = [j for j in self.jobs if j.index != job.index]
        self._reindex_jobs()
        self._populate_table()
        self._update_progress()
        self.log("Riga eliminata")

    def save_csv_file(self) -> None:
        if not self._ensure_editable():
            return
        path = self.csv_path_var.get().strip()
        if not path:
            self.save_csv_as()
            return
        try:
            save_csv(path, self.csv_headers, self.jobs)
            self.log(f"CSV salvato: {path}")
            messagebox.showinfo("Salva CSV", f"CSV salvato in:\n{path}")
        except Exception as e:
            messagebox.showerror("Salva CSV", f"Errore salvataggio CSV: {e}")
            self.log(f"Errore salvataggio CSV: {e}")

    def save_csv_as(self) -> None:
        if not self._ensure_editable():
            return
        initial = self.csv_path_var.get().strip() or "brani.csv"
        path = filedialog.asksaveasfilename(
            title="Salva CSV come",
            defaultextension=".csv",
            initialfile=Path(initial).name,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            save_csv(path, self.csv_headers, self.jobs)
            self.csv_path_var.set(path)
            self.app_config.add_recent_csv(path)
            self.app_config.save()
            self._refresh_recent_csv_combo()
            self.log(f"CSV salvato: {path}")
            messagebox.showinfo("Salva CSV", f"CSV salvato in:\n{path}")
        except Exception as e:
            messagebox.showerror("Salva CSV", f"Errore salvataggio CSV: {e}")
            self.log(f"Errore salvataggio CSV: {e}")

    # Quick paste/direct download (yt-dlp supports many sites, not only YouTube)
    def open_playlist_dialog(self, url: str | None = None) -> None:
        if self.is_running:
            messagebox.showwarning("Playlist", "Interrompi il download prima di creare o caricare un CSV.")
            return
        if url is None:
            url = self.quick_url_var.get().strip()
        if not url:
            try:
                url = self.root.clipboard_get().strip().splitlines()[0].strip()
            except Exception:
                url = ""
        if not url:
            messagebox.showinfo("Playlist", "Inserisci o incolla un link di playlist.")
            return
        if not url.startswith(("http://", "https://")):
            messagebox.showinfo("Playlist", "Inserisci un link valido (http/https).")
            return
        if self.playlist_dialog is not None and self.playlist_dialog.winfo_exists():
            self.playlist_dialog.lift()
            self.playlist_dialog.focus_force()
            return
        initialdir = self.dest_path_var.get().strip() or ""
        self.playlist_dialog = PlaylistCsvDialog(
            self.root,
            url,
            cookies=self.cookies_var.get().strip(),
            initialdir=initialdir,
            logger=self.logger,
            on_load=self._on_playlist_csv_created,
        )

    def _on_playlist_csv_created(self, path: str) -> None:
        self.load_csv(path)
        self.log(f"CSV playlist caricato: {path}")

    def paste_to_quick(self) -> None:
        try:
            text = self.root.clipboard_get().strip()
        except Exception:
            text = ""
        if not text:
            self.log("Appunti vuoti: copia prima un link.")
            return
        self.quick_url_var.set(text.splitlines()[0].strip())
        if is_playlist_url(self.quick_url_var.get()):
            self.open_playlist_dialog(self.quick_url_var.get())

    def _quick_add_job(self) -> DownloadJob | None:
        url = self.quick_url_var.get().strip()
        if not url:
            try:
                url = self.root.clipboard_get().strip().splitlines()[0]
            except Exception:
                url = ""
        if is_playlist_url(url):
            self.open_playlist_dialog(url)
            return None
        tipo = self.quick_tipo_var.get().strip().lower() or "video"
        ok, msg, fields = validate_job_fields(url, tipo, "", "no")
        if not ok:
            messagebox.showinfo("Link rapido", msg or "Inserisci un link valido.")
            return None
        job = DownloadJob(
            index=len(self.jobs) + 1,
            row_number=0,
            url=fields["url"], tipo=fields["tipo"], nome_traccia="", testo="no",
            status="in attesa", message="",
            raw={"url": fields["url"], "tipo": fields["tipo"], "nome_traccia": "", "testo": "no"},
            full_row={"url": fields["url"], "tipo": fields["tipo"], "nome_traccia": "", "testo": "no"},
        )
        self.jobs.append(job)
        self.quick_url_var.set("")
        self._populate_table()
        self._update_progress()
        self.log(f"Link accodato: {fields['url']} ({fields['tipo']})")
        return job

    def quick_add(self) -> None:
        if not self._ensure_editable():
            return
        self._quick_add_job()

    def quick_add_and_start(self) -> None:
        if not self._ensure_editable():
            return
        job = self._quick_add_job()
        if job is None:
            return
        if not self.dest_path_var.get().strip():
            self.select_destination()
            if not self.dest_path_var.get().strip():
                return
        self.start_downloads()

    # Download control
    def start_downloads(self) -> None:
        if self.is_running:
            return
        csv_path = self.csv_path_var.get().strip()
        dest = self.dest_path_var.get().strip()
        if not dest:
            messagebox.showerror("Errore", "Seleziona una cartella di destinazione.")
            return
        dest_path = Path(dest).expanduser()
        try:
            dest_path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile usare la cartella di destinazione: {e}")
            return

        if not self.jobs:
            if csv_path and Path(csv_path).exists():
                self.load_csv(csv_path)
            if not self.jobs:
                messagebox.showerror("Errore", "Aggiungi almeno un link o carica un CSV.")
                return

        # When there is no CSV on disk (quick links), create one in the destination
        if not csv_path or not Path(csv_path).exists():
            csv_path = str(dest_path / "download_rapidi.csv")
            try:
                save_csv(csv_path, self.csv_headers, self.jobs)
            except Exception as e:
                messagebox.showerror("Errore", f"Impossibile creare il CSV: {e}")
                return
            self.csv_path_var.set(csv_path)
            self.app_config.add_recent_csv(csv_path)
            self._refresh_recent_csv_combo()

        ff = detect_ffmpeg(self.ffmpeg_var.get().strip())
        if not ff:
            self.log(f"ATTENZIONE: {ffmpeg_install_hint()}")

        self._setup_file_logging(dest_path)
        self.app_config.last_destination = dest
        self.app_config.ffmpeg_location = self.ffmpeg_var.get().strip()
        self.app_config.cookies_from_browser = self.cookies_var.get().strip()
        self.app_config.add_recent_csv(csv_path)
        self.app_config.save()
        cookies = self.app_config.cookies_from_browser or None
        if cookies:
            kind = "file" if Path(cookies).expanduser().is_file() else "browser"
            self.log(f"Uso cookie ({kind}): {cookies}" + (" (il browser potrebbe dover essere chiuso)" if kind == "browser" else ""))

        # Reset retryable errored jobs so they can be attempted again
        for job in self.jobs:
            if job.status == "errore":
                ok, msg, fields = validate_job_fields(job.url, job.tipo, job.nome_traccia, job.testo)
                if ok:
                    job.status = "in attesa"
                    job.message = ""
                    job.generated_file = ""
                    job.url, job.tipo, job.nome_traccia, job.testo = fields["url"], fields["tipo"], fields["nome_traccia"], fields["testo"]
                else:
                    job.message = msg
        self._populate_table()

        state = self._load_state(dest_path)
        state_key = self._state_key(csv_path, dest)
        completed_keys = set((state.get("runs", {}).get(state_key, {}) or {}).get("completed", []))
        if completed_keys:
            if messagebox.askyesno(
                "Download già completati",
                "Sono presenti download completati per questo CSV e destinazione. Vuoi saltare quelli già completati?",
            ):
                for job in self.jobs:
                    if self._job_key(job) in completed_keys and job.status != "errore":
                        job.status = "saltato"
                        job.message = (job.message + "; " if job.message else "") + "già completato (state)"
                self._populate_table()
                self._update_progress()

        self.cancel_event.clear()
        self.is_running = True
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.btn_new.configure(state="disabled")
        self.btn_update.configure(state="disabled")
        self.btn_delete.configure(state="disabled")
        self.btn_save.configure(state="disabled")
        self.btn_save_as.configure(state="disabled")
        self.btn_reload.configure(state="disabled")
        self.log("Avvio elaborazione coda...")

        self.worker_thread = threading.Thread(target=self._worker, args=(csv_path, dest_path, ff, cookies), daemon=True)
        self.worker_thread.start()

    def stop_downloads(self) -> None:
        if not self.is_running:
            return
        self.cancel_event.set()
        self.log("Richiesta interruzione... attesa arresto pulito.")
        self.stop_btn.configure(state="disabled")

    def _worker(self, csv_path: str, dest: Path, ffmpeg_location: str | None, cookies_from_browser: str | None = None) -> None:
        try:
            state = self._load_state(dest)
            state_key = self._state_key(csv_path, str(dest))
            state.setdefault("runs", {}).setdefault(state_key, {"completed": []})
            for job in self.jobs:
                if self.cancel_event.is_set():
                    self.ui_queue.put(("log", "Interruzione richiesta: stop della coda."))
                    break
                if job.status in {"saltato", "completato"} and "già completato (state)" in (job.message or ""):
                    continue
                if job.status == "errore":
                    self.ui_queue.put(("job", job.index))
                    continue
                job.status = "in corso"
                job.message = "download in corso..."
                self.ui_queue.put(("job", job.index))
                self.ui_queue.put(("log", f"[{job.index}] Avvio: {job.url} ({job.tipo})"))

                try:
                    res = process_job(
                        job, dest, ffmpeg_location=ffmpeg_location,
                        cancel_event=self.cancel_event, logger=self.logger,
                        cookies_from_browser=cookies_from_browser,
                        progress_cb=lambda j, d: self.ui_queue.put(("progress_hook", j.index, d)),
                    )
                    job.status = res.status
                    job.generated_file = " | ".join(res.generated_files)
                    job.message = res.message
                    if res.status == "completato":
                        completed = set(state["runs"][state_key].get("completed", []))
                        completed.add(self._job_key(job))
                        state["runs"][state_key]["completed"] = sorted(completed)
                        self._save_state(dest, state)
                except DownloadCancelled:
                    job.status = "errore"
                    job.message = "interrotto dall'utente"
                    self.ui_queue.put(("job", job.index))
                    self.ui_queue.put(("log", f"[{job.index}] Interrotto dall'utente"))
                    break
                except Exception as e:
                    job.status = "errore"
                    job.message = f"errore: {e}"
                self.ui_queue.put(("job", job.index))
                self.ui_queue.put(("log", f"[{job.index}] Esito: {job.status} - {job.message}"))
                if is_rate_limit_error(job.message or ""):
                    self.ui_queue.put(("log", "Rate limit YouTube rilevato: coda fermata. Attendi circa 1 ora prima di riprovare."))
                    break

            self.ui_queue.put(("done", None))
        except Exception as e:
            self.ui_queue.put(("log", f"Errore worker: {e}"))
            self.ui_queue.put(("done", None))

    def _job_key(self, job: DownloadJob) -> str:
        return f"{job.row_number}|{job.url}|{job.tipo}|{job.nome_traccia}|{job.testo}"

    def _state_key(self, csv_path: str, dest: str) -> str:
        return f"{str(Path(csv_path).resolve())}::{str(Path(dest).resolve())}"

    def _load_state(self, dest: Path) -> dict:
        return load_json(get_state_path(dest), {"runs": {}})

    def _save_state(self, dest: Path, state: dict) -> None:
        try:
            save_json(get_state_path(dest), state)
        except Exception as e:
            self.ui_queue.put(("log", f"Impossibile salvare download_state.json: {e}"))

    def _poll_ui_queue(self) -> None:
        try:
            while True:
                item = self.ui_queue.get_nowait()
                kind = item[0]
                if kind == "job":
                    idx = item[1]
                    for j in self.jobs:
                        if j.index == idx:
                            self._update_job_row(j)
                            break
                    self._update_progress()
                elif kind == "log":
                    self.log(str(item[1]))
                elif kind == "progress_hook":
                    pass
                elif kind == "done":
                    self._on_worker_done()
        except queue.Empty:
            pass
        finally:
            self.root.after(150, self._poll_ui_queue)

    def _on_worker_done(self) -> None:
        self.is_running = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.btn_new.configure(state="normal")
        self.btn_update.configure(state="normal")
        self.btn_delete.configure(state="normal")
        self.btn_save.configure(state="normal")
        self.btn_save_as.configure(state="normal")
        self.btn_reload.configure(state="normal")
        self._update_progress()
        total = len(self.jobs)
        completed = sum(1 for j in self.jobs if j.status == "completato")
        skipped = sum(1 for j in self.jobs if j.status == "saltato")
        errors = sum(1 for j in self.jobs if j.status == "errore")
        summary = f"Riepilogo: completati={completed}, saltati={skipped}, errori={errors}, totale={total}"
        self.log(summary)
        messagebox.showinfo("Riepilogo", summary)


def run_app() -> None:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    DownloadApp(root)
    root.mainloop()
