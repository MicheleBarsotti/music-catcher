# RESEARCH.md — Ricerca preliminare per `yt-music-downloader`

Data ricerca: 2026-11-18 (sintesi basata su consultazione web di repository, documentazione e pagine tecniche).  
Vincoli considerati: Ubuntu Linux, Python, `uv`, GUI desktop, `yt-dlp`+FFmpeg, CSV batch, testi/LRC senza API a pagamento/login/cloud, nessuna copia di codice di terzi.

## 1. Progetti e riferimenti analizzati

### 1.1 `yt-dlp/yt-dlp`
- **Repository**: https://github.com/yt-dlp/yt-dlp
- **Funzionalità principali**: downloader CLI molto completo per YouTube e molti altri siti; selezione formati audio/video, estrazione audio, post-processing via FFmpeg, gestione playlist, metadati, thumbnail/sottotitoli, retry/opzioni avanzate, progress hooks (libreria Python `yt_dlp`).
- **Tecnologie**: Python, integrazione con `ffmpeg`/`ffprobe`, plugin/EJS opzionali; ampia matrice di opzioni.
- **Punti di forza**: progetto maturo e aggiornato, copre tutti i requisiti core (audio-only, video+audio, conversione, metadati/thumbnail, playlist, error handling); API Python embeddabile con hook di progresso e logger custom; comportamento configurabile (output template, overwrite/continue, `ffmpeg_location`).
- **Limiti / aspetti da evitare**: superficie di opzioni enorme (rischio complessità/config errate); dipendenza forte da FFmpeg per post-processing; cambiamenti lato piattaforme possono rompere estrazioni; output e naming vanno controllati con cura (playlist/collisioni); esecuzione bloccante se non isolata in thread/processo.
- **Idee utili da adattare**: usare `yt_dlp.YoutubeDL` come motore unico; opzioni distinte per `audioonly` (M4A + metadata + thumbnail convertita per compatibilità embed) e `video` (merge MP4); `progress_hooks` e `logger` per alimentare UI/log; `extract_flat` per enumerare playlist prima del download; `ffmpeg_location` esplicito se configurato; gestione errori per entry.

### 1.2 `aliencaocao/ytdlp-gui` (Tkinter)
- **Repository**: https://github.com/aliencaocao/ytdlp-gui
- **Funzionalità principali**: GUI semplice per `yt-dlp` (download video/audio, scelta/combinazione formati, transcodifica audio, coda con progress/stato), orientata a uso desktop; README cita embedding di ffmpeg in build distribuite e pagine dedicate (home/customize).
- **Tecnologie**: Python + Tkinter, `yt-dlp`, FFmpeg/ffprobe (spesso bundled nelle release binarie).
- **Punti di forza**: dimostra pattern leggero Tkinter + coda task; separazione concettuale tra opzioni video/audio; feedback di progresso per task; semplicità d’uso.
- **Limiti / aspetti da evitare**: focus su selezione formati manuale più che su flussi CSV rigidi; gestione packaging/binari ffmpeg embedded aumenta complessità e dimensioni (non necessaria qui, FFmpeg è di sistema su Ubuntu); possibili semplificazioni eccessive su errori/playlist a seconda della versione.
- **Idee utili da adattare**: coda visiva con stato per elemento e progress bar; esecuzione asincrona rispetto alla UI; separare configurazione opzioni dal layer GUI.

### 1.3 `Fune5ti/video-downloader` (Tkinter, coda/thread)
- **Repository**: https://github.com/Fune5ti/video-downloader
- **Funzionalità principali**: GUI Tkinter per `yt-dlp` con coda multi-URL, progress real-time (percentuale/velocità/ETA), gestione coda (add/remove/clear), download concorrenti opzionali, retry, log attività, dialog impostazioni (qualità, sottotitoli, thumbnail, template nomi), tracking stato (waiting/downloading/completed/error/cancelled).
- **Tecnologie**: Python 3.8+, Tkinter, `yt-dlp`, threading.
- **Punti di forza**: buona copertura UX per stato/progresso/log e controllo concorrenza; attenzione a UI responsive (thread-safe) e retry; pattern chiari per cancellazione/stati.
- **Limiti / aspetti da evitare**: concorrenza multipla può complicare gestione risorse/FFmpeg e rendere i log confusi; feature set ampio (subtitle/thumb/templates) oltre lo scope richiesto; dipendenze/tooling extra (es. poetry nel README) non necessari qui.
- **Idee utili da adattare**: macchina a stati per riga, logging con timestamp, pannello log dedicato, impostazioni persistenti; mantenere però **un worker/coda sequenziale** semplice e robusta (evitando race su stato/FFmpeg) salvo necessità.

### 1.4 `TeeZeeSak/ytbatch` (batch, CSV, resume) — e `taisan11/yt-dlp-gui` (liste/CSV)
- **Repository**: https://github.com/TeeZeeSak/ytbatch (e confronto con https://github.com/taisan11/yt-dlp-gui)
- **Funzionalità principali**: `ytbatch` genera un `output.csv` riproducibile da query/lista, supporta resume/skip, modalità audio/video, GUI+CLI; `taisan11/yt-dlp-gui` supporta download continuo da file lista/CSV/playlist con selezione colonna/formato, progress e stop.
- **Tecnologie**: Python (`yt-dlp`); `ytbatch` usa PySide6 per GUI e packaging PyInstaller con ffmpeg bundled (Windows); `taisan11` usa TkEasyGUI e logging con rotazione.
- **Punti di forza**: il **CSV come artefatto di stato/riesecuzione** è molto pratico per batch affidabili; modalità resume/skip riduce rilavorazioni; separazione build/run e gestione input strutturato.
- **Limiti / aspetti da evitare**: `ytbatch` è orientato a *search query → primo risultato* (diverso da URL espliciti richiesti) e a packaging con ffmpeg bundled; schema CSV e semantica diversi dai requisiti; dipendenze GUI (PySide6) più pesanti di Tkinter stdlib; attenzione a encoding CSV (UTF-8 BOM) e a throttling/concorrenza.
- **Idee utili da adattare**: usare CSV come input deterministico e mantenere uno **stato persistente** (`download_state.json`) per “già completati”; leggere CSV in modo robusto (`utf-8-sig`), saltare righe vuote; permettere rilancio/riuso di CSV (lista recenti). Evitare ricerca automatica di contenuti: gli URL sono forniti dall’utente.

### 1.5 `LRCLIB` (testi/LRC) — API e client
- **Riferimenti**: https://lrclib.net/docs (e https://lrclib.net/docs.txt), client/ wrapper di esempio come `Dr-Blank/lrclibapi`, `Enulix/lrclib-python`
- **Funzionalità principali**: database pubblico di testi con endpoint `GET /api/get` (match per firma traccia: `track_name`, `artist_name`, opz. `album_name`, `duration`) e `GET /api/search` (ricerca keyword/strutturata); record con `plainLyrics`, `syncedLyrics` (LRC) e metadati/durata; CORS abilitato.
- **Tecnologie**: API HTTP JSON, nessuna API key richiesta; limiti di rate e policy di identificazione client (`User-Agent` raccomandato/utile; limiti più stringenti per client generici).
- **Punti di forza**: soluzione **gratuita, senza login/cloud proprietario** adatta al vincolo; fornisce direttamente LRC sincronizzato quando presente; API semplice (stdlib `urllib` sufficiente) e verificabile.
- **Limiti / aspetti da evitare**: copertura non completa (testo/LRC potrebbe mancare); match può fallire senza metadati/durata accurati (±2s raccomandato per `duration`); rate limiting (429/Retry-After) se troppe richieste; licenze/copyright dei testi non garantiti dal trasporto tecnico; risultati di ricerca multipli richiedono scelta euristica.
- **Idee utili da adattare**: tentare `get` con metadati disponibili e fallback `search`; preferire record con `syncedLyrics`, altrimenti salvare `plainLyrics` come `.txt`; inviare `User-Agent` identificativo e gestire errori/rete senza bloccare il download; **non inventare** testi e non usare fonti non verificabili.

## 2. `yt-dlp`: comportamento e opzioni rilevanti (per progettazione)

- **Download audio-only**: `-f bestaudio/best -x --audio-format m4a` (post-processor `FFmpegExtractAudio`) per ottenere M4A; `--audio-quality 0` (best VBR) quando applicabile. Richiede FFmpeg.
- **Download video**: selezione formato con merge video+audio (es. `bv*+ba/b` con preferenza contenitori compatibili) e `--merge-output-format mp4` per produrre MP4 finale; FFmpeg necessario per mux/merge.
- **Conversione/FFmpeg**: `--ffmpeg-location` accetta directory (contenente `ffmpeg`/`ffprobe`) o binario; utile per override configurabile pur mantenendo auto-rilevamento da PATH.
- **Metadati e thumbnail**: `--embed-metadata` per tag; `--embed-thumbnail` + `--write-thumbnail` (temporanea) per cover art; su M4A spesso serve conversione thumbnail in JPG (`FFmpegThumbnailsConvertor` / opzioni equivalenti) per compatibilità di embedding. Verificare post-processori disponibili e fallire in modo non bloccante se thumbnail assente.
- **Playlist**: per URL playlist, `yt-dlp` può estrarre più entry; usare `extract_info(..., download=False)` con estrazione “flat” per enumerare elementi e poi scaricare per-entry con `noplaylist=True` e naming deterministico (indice/titolo) per evitare collisioni, salvando tutto nella stessa destinazione.
- **Ripresa/salto file già presenti**: opzioni come `--no-overwrites`/`-w` e `--continue/-c` aiutano, ma per requisito “non sovrascrivere + segnalare già presente” è preferibile un **check esplicito sul target previsto** e stato applicativo (`download_state.json`) per decisioni coerenti e messaggistica chiara; evitare sovrascritture accidentali.
- **URL/entry non validi ed errori**: validare URL (dominio YouTube) lato CSV; gestire `DownloadError`/eccezioni per singola riga/entry senza interrompere il batch; marcare stato errore con messaggio leggibile. Usare hook/logger per propagare progresso e diagnosi.
- **Integrazione Python**: `YoutubeDL(opts)` come context manager, `progress_hooks` (callback con dict di stato: downloading/finished/error), `logger` custom; eseguire in thread worker per non bloccare la GUI e supportare interruzione (evento di cancellazione che solleva eccezione nel hook e/o termina processo).

## 3. Testi e file LRC sincronizzati

- **Fonte scelta (primaria)**: **LRCLIB** (`https://lrclib.net`), API pubblica gratuita senza login/API key e senza servizi cloud a pagamento. Endpoint: `GET /api/get` e `GET /api/search`; campi utili `syncedLyrics` (LRC) e `plainLyrics`.
- **Affidabilità e limiti**: dipende dalla copertura del database e dalla qualità del match (titolo/artista/durata). `get` richiede firma traccia; `search` può restituire più candidati → serve euristica prudente (preferenza synced, coerenza durata/titolo). Gestire 404/429 (`Retry-After`)/errori rete.
- **Licenze e copyright**: i testi musicali sono generalmente protetti; LRCLIB aggrega contributi ma la liceità d’uso/redistribuzione del singolo testo può variare. Il progetto **non verifica automaticamente i diritti**: nel README e nel comportamento si avvisa l’utente di usare solo contenuti/testi autorizzati o liberamente concessi e di non ridistribuire materiale protetto.
- **Comportamento implementato**: se `testo=si` (audio), tentare `syncedLyrics` → salvare `<nome_traccia>.lrc` (stesso basename dell’audio); se solo `plainLyrics` → `<nome_traccia>.txt` con stato “testo semplice salvato”; se assente/errore → “testo non trovato/errore testo” senza inventare contenuti. Nessuna fonte non verificabile, nessun login, nessun costo.

## 4. Scelte progettuali derivate

- **Motore**: `yt-dlp` come libreria + FFmpeg di sistema; rilevamento automatico FFmpeg con override configurabile.
- **GUI**: Tkinter/ttk (stdlib) per ridurre dipendenze; coda eseguita in thread worker con aggiornamenti thread-safe; tabella stati, log con timestamp, progress complessivo e riepilogo finale.
- **Batch/CSV**: parsing rigoroso dell’intestazione richiesta, validazioni per riga, tolleranza errori (un errore non blocca gli altri), supporto UTF-8/accenti e nomi file sanitizzati.
- **Stato**: `download_state.json` per skip dei completati (stessa CSV+destinazione) e `app_config.json` in progetto per preferenze/CSV recenti rilanciabili.
- **Packaging**: progetto `uv` completo (`pyproject.toml`, `uv.lock`, `.venv` in cartella), entry point `ytdl-run` e avvio senza attivazione manuale (`uv run`/script venv); comando globale tramite snippet alias verso `.venv` (applicabile esternamente solo con autorizzazione).
- **Sicurezza/correctness**: niente path hardcoded, niente comandi/shell injection, niente sovrascritture silenziose, niente download/testi in test automatici (mock).

## 5. Riferimenti consultati (principali)
- yt-dlp repository e README/opzioni: https://github.com/yt-dlp/yt-dlp
- Guide/uso FFmpeg con yt-dlp e estrazione audio: https://www.rendi.dev/blog/using-ffmpeg-with-yt-dlp , https://yt-dlp.net/guides/audio-mp3 , https://ytdlp.dev/guides/yt-dlp-mp3
- Esempi GUI/downloader: https://github.com/aliencaocao/ytdlp-gui , https://github.com/Fune5ti/video-downloader , https://github.com/Har-Kuun/Youtube-Music-Downloader , https://github.com/taisan11/yt-dlp-gui
- Esempi batch/CSV/resume: https://github.com/TeeZeeSak/ytbatch , https://github.com/akrk1986/youtube-download
- LRCLIB API/docs e client: https://lrclib.net/docs , https://lrclib.net/docs.txt , https://github.com/Dr-Blank/lrclibapi , https://github.com/Enulix/lrclib-python
