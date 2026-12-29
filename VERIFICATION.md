# VERIFICATION.md

Documento di verifica del progetto `yt-music-downloader`.

- **Data:** 2026-11-18 (aggiornato dopo E2E reale parziale)
- **Ambiente:** Ubuntu Linux, `python3 3.12.3`, `uv 0.11.2`, `ffmpeg 6.1.1`
- **Percorso progetto:** `/home/mbarsotti/Documents/opencode/yt-music-downloader/`
- **Vincolo rispettato:** tutte le letture/scritture eseguite solo dentro `~/Documents/opencode/` e sottocartelle. Nessuna modifica a `~/.bashrc` o altri path esterni. Per il comando globale è stato generato in progetto lo snippet `bashrc-snippet-ytdl.txt` (applicazione esterna solo su autorizzazione esplicita).

## 1) Ambiente

**Comandi eseguiti:**
- `uv --version` → `uv 0.11.2 (x86_64-unknown-linux-gnu)`
- `UV_CACHE_DIR="$PWD/.uv-cache" uv sync` (da cartella progetto)
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run python -c "import yt_dlp; print('yt_dlp_ok')"` → `yt_dlp_ok`

**Risultato:** **PASS**
- `.venv` creato in progetto, dipendenze risolte/installate (`yt-dlp 2026.10.26`, `pytest 9.2.0` e transitive), pacchetto installato in editable, `uv.lock` generato.
- Nota: cache uv forzata in `.uv-cache/` dentro il progetto per rispettare il vincolo di scrittura.

## 2) FFmpeg

**Comandi/verifiche:**
- `ffmpeg -version` (sistema): `ffmpeg version 6.1.1-3ubuntu5 ...` presente in `/usr/bin`
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run ytdl-run --check`

**Output rilevante:**
- `yt-dlp: OK`
- `ffmpeg: OK (/usr/bin)`

**Risultato:** **PASS**
- Rilevamento automatico dal PATH funzionante (e percorso configurabile previsto in app/config).
- Se assente, l’app mostra messaggio chiaro e il README include istruzioni Ubuntu: `sudo apt update && sudo apt install -y ffmpeg`.

## 3) Lettura CSV

**Comandi/verifiche:**
- Lettura `brani.csv` e `brani_test.csv` con `csv_handler.read_jobs(...)`
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run pytest tests/test_csv_handler.py`

**Output rilevante (lettura):** intestazione esatta rispettata (`url,tipo,nome_traccia,testo`), normalizzazione spazi/case, stati iniziali corretti. `brani_test.csv` (input utente, righe unite senza duplicare header): 2 job validi.

**Risultato:** **PASS**
- Validazione URL YouTube, `tipo` (`audioonly|video`) e `testo` (`si|no`), gestione righe vuote, spazi superflui, encoding UTF-8 e caratteri accentati italiani; righe invalide segnalate come errore senza bloccare le altre.

## 4) Nomi file

**Comandi/verifiche:**
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run pytest tests/test_file_utils.py`

**Risultato:** **PASS**
- Sanitizzazione nomi per Linux (caratteri problematici rimossi/sostituiti), preservazione accenti italiani quando possibile, fallback per nomi vuoti, costruzione path corretta.
- Logica applicativa: nessuna sovrascrittura (target esistente → "già presente"/saltato), verificata nei test con mock e coerente con check su file esistente nel downloader.

## 5) Comando globale e avvio

**Comandi/verifiche:**
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run ytdl-run --help` (dalla cartella progetto) → **OK**
- `/home/mbarsotti/Documents/opencode/yt-music-downloader/.venv/bin/ytdl-run --help` eseguito da `/tmp` → **OK**
- `/home/mbarsotti/Documents/opencode/yt-music-downloader/.venv/bin/yt-music-downloader --help` eseguito da `/tmp` → **OK** (entry point compatibile)
- `./install-global-command.sh` → genera `bashrc-snippet-ytdl.txt` **dentro il progetto** e lo stampa (nessuna scrittura esterna)
- `python3 -m py_compile src/yt_music_downloader/*.py tests/*.py` → **OK**

**Risultato:** **PASS (con vincolo su applicazione esterna)**
- Avvio/CLI funzionanti via `uv run` e via script del venv anche da altra directory (meccanismo equivalente agli alias verso `.venv/bin` richiesti).
- `install-global-command.sh` prepara lo snippet in stile richiesto (`# YTDL CONFIG` / `# END YTDL CONFIG`, `YTDL_VENV` reale, alias per entry point `ytdl-*` e `yt-music-downloader`, `ytdl-env`) ma **non modifica `~/.bashrc`** per rispettare il vincolo "solo dentro ~/Documents/opencode/". L’utente può applicarlo esternamente solo previa autorizzazione: aggiungere/sostituire il blocco in `~/.bashrc` e poi `source ~/.bashrc` o nuovo terminale.
- Apertura reale della finestra GUI non osservata su display grafico in questa esecuzione; import/compilazione moduli e wiring entry point verificati.

## 6) Test

**Comando:**
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run pytest`

**Output rilevante:** `15 passed in 0.14s` (dopo correzione path handling downloader)

**Risultato:** **PASS**
- Test eseguiti: `tests/test_cli.py`, `tests/test_csv_handler.py`, `tests/test_file_utils.py`, `tests/test_downloader.py`.
- Nessun download reale da YouTube nei test: uso di mock per `yt_dlp`/subprocess/flussi di rete.

## 7) Verifica end-to-end (reale)

**Input utente (URL forniti):**
- `https://www.youtube.com/watch?v=PVGeM40dABA` , `tipo=video`, `nome_traccia="Coffee Run Blender Open Movie"`, `testo=no` (Blender Open Movie / Blender Studio)
- `https://www.youtube.com/watch?v=AnsQF9HXtGI` , `tipo=audioonly`, `nome_traccia="ABC Song Test"`, `testo=si`

**Esecuzione reale (in progetto):** `process_job` con `destination=e2e_output/` tramite `uv run python ...` (yt-dlp+FFmpeg reali). CSV usato: `brani_test.csv`.

**Risultati:**
1. **Video (Coffee Run, Blender Open Movie)** — **PASS**
   - Download completato: `e2e_output/Coffee Run Blender Open Movie.mp4` (30.507.387 byte).
   - Nome/estensione corretti (`.mp4`). `ffprobe`: 2 stream (video av1 2048x858 + audio aac stereo 44100 Hz), container MP4, durata ~184.69s; merge video+audio riuscito.
   - Metadati/thumbnail: post-processing metadati previsto; nessun errore bloccante osservato (thumbnail/cover dipende dalla disponibilità sorgente/postprocessor).
2. **Audio-only + testo=si (ABC Song Test, AnsQF9HXtGI)** — **NON VERIFICABILE (URL non disponibile)**
   - `yt-dlp` segnala: `ERROR: [youtube] AnsQF9HXtGI: This video is not available` (stato `errore`, "URL non valido o non accessibile"). Impossibile verificare estrazione M4A, metadati/thumbnail e salvataggio `.lrc`/`.txt` su questo URL.
3. **Secondo avvio / skip file già presente** — **PASS (parziale, su video riuscito)**
   - Rieseguendo il job video con file `e2e_output/Coffee Run Blender Open Movie.mp4` già presente, il downloader rileva il target esistente e restituisce stato `saltato` con messaggio "già presente" (nessuna sovrascrittura). (Il flusso GUI usa inoltre `download_state.json` per proporre skip dei completati per stessa coppia CSV+destinazione.)
4. **Interruzione senza processi orfani** — **NON OSSERVATA in E2E reale automatizzata**
   - Meccanismo implementato: `cancel_event` + eccezione nel `progress_hook` e stop coda worker (thread UI-safe). Richiede verifica manuale dalla GUI durante un download attivo (`ps`/assenza processi `yt-dlp/ffmpeg` residui).

**Bug corretto durante E2E (in progetto):** normalizzazione path destinazione a percorso assoluto risolto e `outtmpl` con chiave `default` in `downloader.py` per evitare output annidati (`e2e_output/e2e_output/...`) in alcuni casi; test rieseguiti con esito positivo.

**Stato complessivo 7:** **PARZIALE** — video reale scaricato correttamente (nome/MP4/merge) e skip su file esistente verificato; manca prova audio-only+LRC/TXT reale perché l’URL fornito non è disponibile. **Serve un URL YouTube audio (musica) liberamente utilizzabile/autorizzato** per completare verifica M4A, metadati/thumbnail se disponibili e testo LRC/TXT.

## 8) Interfaccia

**Verifiche eseguite (codice/struttura):**
- GUI Tkinter/ttk con: selezione CSV e cartella destinazione (campi non modificabili), pulsanti **Avvia download** / **Interrompi**, tabella con colonne `URL, tipo, nome_traccia, testo, stato, file generato, messaggio`, area log con timestamp, indicatore avanzamento `X/Y completati`, riepilogo finale.
- Download in thread separato con aggiornamenti thread-safe alla UI (coda + polling), interruzione cooperativa (`cancel_event`) e gestione errori per riga.
- Persistenza: `download_state.json` in destinazione (skip completati per stessa coppia CSV+destinazione, con conferma), `app_config.json` in progetto per preferenze e **CSV recenti/rilanciabili**.
- Log file `yt_music_downloader.log` (destinazione se nota, fallback progetto).

**Risultato:** **PARZIALE**
- Implementazione presente e compilabile; **verifica visuale/runtime interattiva** (apertura finestra, click, aggiornamento live, interruzione reale, riepilogo a schermo) non eseguita in assenza di sessione grafica osservata in questo contesto. Da confermare su desktop Ubuntu: `cd ~/Documents/opencode/yt-music-downloader && uv run ytdl-run` (o `./run.sh`).

## Riepilogo finale

| # | Verifica | Esito |
|---|---|---|
| 1 | Ambiente (`uv`, `uv sync`, import `yt_dlp`) | PASS |
| 2 | FFmpeg (rilevamento/PATH, messaggio se assente) | PASS |
| 3 | Lettura CSV (validazioni, UTF-8/accenti, righe vuote) | PASS |
| 4 | Nomi file (sanitizzazione, accenti, no overwrite) | PASS |
| 5 | Comando/avvio (`--help`, script venv, snippet globale in-progetto) | PASS (vincolo: applicazione `~/.bashrc` non eseguita) |
| 6 | Test (`uv run pytest`, mock, no download reali) | PASS (15/15) |
| 7 | End-to-end reale (audio+video, metadati/thumb, LRC/TXT, skip, stop) | PARZIALE (video OK+skip; URL audio non disponibile) |
| 8 | Interfaccia (elementi, log, progress, riepilogo, CSV recenti) | PARZIALE (runtime GUI non osservato) |

## Artefatti generati/verificati in progetto
- `pyproject.toml`, `uv.lock`, `.venv/`, `.uv-cache/`
- `README.md`, `RESEARCH.md`, `VERIFICATION.md`, `brani.csv`, `brani_test.csv`, `run.sh`
- `install-global-command.sh`, `bashrc-snippet-ytdl.txt`
- `src/yt_music_downloader/{__init__,main,gui,downloader,csv_handler,lyrics,file_utils,config}.py`
- `tests/{test_csv_handler,test_file_utils,test_downloader,test_cli}.py`
- `e2e_output/Coffee Run Blender Open Movie.mp4` (output verifica reale)

## Aggiornamento 2026-12-01 — uso "stile catcher" (multi-sito + link diretto + fallback YouTube)

**Obiettivo:** rendere l'app utilizzabile come un catcher generico: incollare un link e scaricare, anche da siti diversi da YouTube, aumentando la compatibilità dei link YouTube che con il solo client di default risultano "This video is not available".

**Modifiche implementate:**
- Validazione URL estesa a qualsiasi `http(s)://` (non solo YouTube) in `file_utils.is_supported_url` e `csv_handler.validate_job_fields`.
- Barra **Incolla link** nella GUI con scelta `video`/`audioonly` e pulsanti **Accoda** / **Accoda e scarica**; se non esiste un CSV viene creato `download_rapidi.csv` nella destinazione.
- Fallback automatico multi-client per YouTube (`default`, `android`, `ios`, `web_safari`, `mweb`, `web_embedded`, `tv`) su probe e download (`downloader._YOUTUBE_FALLBACK_CLIENTS`).
- Dipendenze progetti aggiunte per cookie Chrome su Linux: `secretstorage`, `pycryptodomex`.
- Versione progetto portata a `0.2.0`.

**Test automatici:**
- `uv run pytest -q` → **17 passed** (aggiunti test per URL non-YouTube accettati e per il retry con client YouTube alternativi).

**Verifica E2E reale del link critico:**
- URL: `https://www.youtube.com/watch?v=QFsih87e_z8` (prima non scaricabile: "This video is not available").
- Esecuzione reale `process_job(destination=e2e_output/fallback_test3)`: **PASS**
  - File: `e2e_output/fallback_test3/Prova fallback.mp4` (~20 MB, formato 360p mp4 con audio).
  - Il primo tentativo con client di default fallisce; il retry con client alternativi (`android`/altri) riesce. Warning `n challenge`/SABR non bloccanti.

**Nota:** `js_runtimes` (node/deno) è stato volutamente **non** forzato: nei test su questo link peggiorava l'estrazione (richiedeva il componente EJS remoto e falliva). Il warning "No supported JavaScript runtime" resta innocuo.

**Esito aggiornato:** supporto multi-sito e link diretto **PASS**; fallback YouTube **PASS** sul link critico. Restano non garantiti contenuti DRM/region-locked/members-only.

## Aggiornamento 2026-12-01 (2) — audio M4A con cover e robustezza post-processing

- Aggiunta dipendenza `mutagen`: l'embed della thumbnail nei file M4A ora riesce (prima falliva con il solo FFmpeg: `Unable to embed using ffprobe & ffmpeg`).
- Rimossi `postprocessor_args`/convertitore thumbnail manuale superflui; flusso audio allineato a `yt-dlp -x --audio-format m4a --embed-thumbnail --embed-metadata`.
- Se il post-processing fallisce ma il file media esiste, il job viene considerato completato con messaggio "post-processing parziale" invece di errore.
- Se il probe iniziale fallisce su un URL non-playlist, l'app tenta comunque il download diretto (utile per variabilità SABR/client di YouTube).

**Verifica E2E audio reale (stesso link critico):**
- `process_job(tipo=audioonly, destination=e2e_output/fallback_audio3)` → **PASS**
- File: `e2e_output/fallback_audio3/Prova audio fallback.m4a` (~4,5 MB) con cover/thumbnail incorporata.
- Test automatici: **17 passed**.

## Aggiornamento 2026-12-03 — solo MP3, conversione archivio e playlist → CSV

**Obiettivo:** eliminare i file audio M4A, scaricare solo MP3 e aggiungere una finestra per trasformare una playlist in CSV.

**Modifiche implementate:**
- `audioonly` ora usa `FFmpegExtractAudio` con `preferredcodec="mp3"` e `preferredquality="0"`; estensione target `.mp3` e testi `.mp3`.
- Aggiunta `is_playlist_url` e `fetch_playlist_entries` (playlist/canali/elementi singoli, con fallback YouTube).
- Nuova finestra `playlist_dialog.py`: tabella elementi, inclusione/esclusione, modifica `nome_traccia`, scelta `tipo`/`testo`, creazione CSV e caricamento immediato.
- La GUI apre la finestra quando si incolla/accoda un link playlist e include il pulsante **Playlist → CSV**.
- Conversione di tutti i 40 file `.m4a` presenti in `e2e_output/` (incluso `disney/`) in `.mp3` con FFmpeg, mantenendo metadati/cover; originali rimossi dopo verifica.

**Test automatici:**
- `UV_CACHE_DIR="$PWD/.uv-cache" uv run pytest -q` → **21 passed**.
- Aggiunti test per `is_playlist_url`, normalizzazione ID YouTube nel fetch playlist, retry fallback e codec MP3.

**Conversione archivio:**
- `40/40` file convertiti; verifica `ffprobe` codec audio `mp3`; residui `.m4a` in `e2e_output/`: `0`.

**Nota:** i test GUI interattivi (apertura finestra playlist, click, salvataggio CSV) restano da confermare su desktop con display attivo.

## Aggiornamento 2026-12-28 — EJS/JS runtime, yt-dlp aggiornato, anti-rate-limit

**Problema:** playlist Disney (`e2e_output/descendants/playlist_Disney Descendants Playlist - All Descendants Songs Playlist.csv`) con tutti i video in errore `This video is not available`, warning `SABR-only streaming`, `Signature solving failed`, `n challenge solving failed`, `No supported JavaScript runtime could be found`.

**Causa:** `yt-dlp 2026.10.26` senza `yt-dlp-ejs` e senza runtime JS abilitato (solo `deno` è attivo di default, ma sul sistema è presente `node`).

**Fix applicati:**
- `yt-dlp` aggiornato a `2026.12.12`; aggiunta dipendenza `yt-dlp-ejs>=0.8.0` (risolto `0.9.0`).
- `detect_js_runtime()` in `config.py`: rileva automaticamente `deno`, `node`, `quickjs`, `bun` e abilita il primo disponibile via `js_runtimes` nelle opzioni `yt-dlp`.
- `cache_dir` impostato in progetto (`.yt-dlp-cache/`, ignorato da Git).
- Delay anti-rate-limit (`sleep_requests=0.75`, `sleep_interval=3`, `max_sleep_interval=6`) e rilevamento `rate-limited`/`429`: si interrompono i retry del singolo job e si ferma la coda invece di insistere su tutti i video.
- `ytdl-run --check` verifica anche il JS runtime; GUI avvisa se assente.
- Versione `0.2.1`.

**Verifiche:**
- `--simulate` sui due URL critici della playlist (`sdxARQoF_C4`, `32kRlB59zqQ`) con `js_runtimes.node`: **PASS**.
- `process_job(audioonly)` reale su `sdxARQoF_C4` → `e2e_output/ejs_test/Test EJS.mp3`: **PASS** (cartella di test rimossa dopo verifica).
- `uv run pytest -q` → **24 passed**; `uv lock --check` → **OK**; `ytdl-run --check` → `yt-dlp/ffmpeg/js runtime: OK`.
