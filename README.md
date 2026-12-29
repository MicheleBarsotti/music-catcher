# yt-music-downloader

Applicazione desktop Python (GUI Tkinter) per scaricare audio/video da **YouTube e altri siti supportati da `yt-dlp`**, a partire da un file CSV oppure incollando direttamente un link. Supporto opzionale a testi/LRC, coda con log/stati e ripresa dei download completati.

> **Avviso legale/copyright**: usa questo strumento **solo** per contenuti di cui possiedi i diritti, contenuti con licenza libera o per i quali hai esplicita autorizzazione. Scaricare o distribuire musica/video/testi protetti senza permesso può violare il copyright e i termini di servizio delle piattaforme. Anche i testi (LRC/TXT) sono soggetti a copyright: usa e conserva solo testi di cui hai diritto.

## Caratteristiche

- GUI desktop (Tkinter/ttk), esecuzione download in thread separato (UI non bloccante) con interruzione pulita.
- Input da CSV con intestazione: `url,tipo,nome_traccia,testo` oppure **link diretto incollato** nella barra "Incolla link" (Accoda / Accoda e scarica).
- Supporto multi-sito tramite `yt-dlp` (YouTube, YouTube Music, Vimeo e molti altri). Per YouTube, se il client di default non espone stream, l'app riprova automaticamente con client alternativi (es. `android`) per aumentare la compatibilità.
- `audioonly` → miglior audio convertito in **MP3** (FFmpeg, qualità alta), con metadati e thumbnail/cover quando disponibili (embed cover via `mutagen`, incluso nelle dipendenze).
- `video` → **MP4** (video+audio, qualità ragionevole).
- Nomi file sanitizzati per Linux, preservando gli accenti italiani quando possibile; niente sovrascritture (file esistente → saltato/"già presente").
- Supporto playlist: incollando un link di playlist si apre una finestra per selezionare gli elementi e generare automaticamente un CSV (poi caricabile nell'app).
- `testo=si` (per audio): tenta recupero via [LRCLIB](https://lrclib.net) (fonte pubblica, senza login/API key) e salva `<nome_traccia>.lrc` sincronizzato se disponibile, altrimenti `<nome_traccia>.txt` con testo semplice, altrimenti segnala "testo non trovato". Nessun testo inventato.
- Persistenza stato `download_state.json` nella cartella di destinazione (salta i già completati per stessa coppia CSV+destinazione, su conferma).
- Log con timestamp in UI e su file `yt_music_downloader.log` (nella cartella di destinazione, se nota).
- CSV recenti/rilanciabili (preferenze salvate in `app_config.json` nella cartella progetto).
- FFmpeg rilevato automaticamente dal `PATH`, con percorso configurabile dalla GUI.

## Struttura del progetto

Il progetto è autonomo: codice, test, documentazione e dipendenze sono versionati; download, log e configurazione locale restano fuori dal repository.

```
yt-music-downloader/
  pyproject.toml  uv.lock  README.md  RESEARCH.md  VERIFICATION.md
  .gitignore  .gitattributes  .editorconfig  .python-version
  run.sh  install-global-command.sh
  examples/
    brani_esempio.csv
  src/yt_music_downloader/
    __init__.py  main.py  gui.py  downloader.py  csv_handler.py
    playlist_dialog.py  lyrics.py  file_utils.py  config.py
  tests/
    test_csv_handler.py  test_file_utils.py  test_downloader.py  test_cli.py
```

## Prerequisiti (Ubuntu)

- **Python** 3.10+ (testato con 3.12).
- **uv** (gestione ambiente, dipendenze, esecuzione).
- **FFmpeg** (richiesto da `yt-dlp` per merge/conversione/estrazione audio e metadati).
- **Tkinter** (`python3-tk`) per la GUI, se non già presente.
- **JavaScript runtime** per YouTube EJS (`deno` consigliato, oppure `node`): rilevato automaticamente dal `PATH`. `yt-dlp-ejs` è incluso nelle dipendenze Python.

Installazione pacchetti di sistema (se necessari):

```bash
sudo apt update
sudo apt install -y ffmpeg python3-tk nodejs
```

### Installare `uv` (se non presente)

Vedi https://docs.astral.sh/uv/ — esempio:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Assicurati che `~/.local/bin` sia nel `PATH` (vedi sotto), poi verifica:

```bash
uv --version
```

## Pubblicazione iniziale sul repository privato

Il repository Git locale è già inizializzato sul branch `main`; `.gitignore` esclude media, cache, log, configurazione locale e segreti.

```bash
git add .
git commit -m "Initial commit"
git remote add origin <URL_DEL_TUO_REPO_PRIVATO>
git push -u origin main
```

## Portare il progetto su un altro PC

```bash
git clone <URL_DEL_TUO_REPO_PRIVATO> yt-music-downloader
cd yt-music-downloader
uv sync
uv run ytdl-run --check
uv run ytdl-run
```

Al primo avvio reimposta dalla GUI la cartella di destinazione, l'eventuale percorso FFmpeg e il browser per i cookie. Nessun file scaricato o dato locale viene trasferito dal repository.

## Installazione e setup (dentro la cartella progetto)

```bash
cd yt-music-downloader
uv sync
```

`uv sync` crea/aggiorna il virtual environment in `.venv` e installa le dipendenze dichiarate in `pyproject.toml` (lock in `uv.lock`). Non viene usato `pip` globale e non è richiesta l'attivazione manuale del venv per l'uso normale.

Verifica rapida:

```bash
uv run python -c "import yt_dlp; print('yt-dlp OK')"
uv run ytdl-run --help
uv run ytdl-run --check
```

## Avvio dell'app

Dalla cartella del progetto (senza attivare manualmente il venv):

```bash
uv run ytdl-run
# oppure
./run.sh
```

`ytdl-run` (anche `ytdl-gui` / `yt-music-downloader`) avvia l'interfaccia grafica.

### Uso rapido senza CSV (stile "catcher")

1. Incolla un link nel campo **Incolla link** (o premi **Incolla** per usare gli appunti).
2. Scegli `video` o `audioonly`.
3. Premi **Accoda** per aggiungerlo alla coda, oppure **Accoda e scarica** per avviare subito.
4. Se non hai ancora scelto una destinazione, l'app la chiede; senza CSV viene creato `download_rapidi.csv` nella cartella di destinazione.
5. Se il link è una playlist (o contiene `list=`), si apre la finestra **Playlist → CSV**: seleziona gli elementi, scegli `tipo`/`testo`, premi **Crea CSV e carica** per usare subito la coda.

### Comando globale (alias verso `.venv`, opzionale)

Per avere `ytdl-run` disponibile da qualsiasi terminale senza attivare il venv, è fornito `install-global-command.sh` che **non modifica file fuori dal progetto**: genera lo snippet `bashrc-snippet-ytdl.txt` nella cartella e lo stampa a schermo.

```bash
cd yt-music-downloader
./install-global-command.sh
```

Lo snippet aggiunge nel blocco `# YTDL CONFIG ... # END YTDL CONFIG`:
- `YTDL_VENV` puntato al `.venv` del progetto
- alias per ogni entry point `ytdl-*` (e `yt-music-downloader`) esposto in `.venv/bin` (i nuovi comandi appaiono al prossimo shell dopo `uv sync`)
- `alias ytdl-env="source $YTDL_VENV/bin/activate && echo 'ytdl env activated'"`

**Applicazione (richiede autorizzazione dell'utente, path esterno al progetto):** aggiungi/sostituisci quel blocco in `~/.bashrc`, poi apri un nuovo terminale o esegui `source ~/.bashrc`. Verifica con `ytdl-run --help` da una directory qualsiasi.

Se `~/.local/bin` non è nel `PATH`, aggiungi a `~/.bashrc` o `~/.profile`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

poi ricarica la shell (`source ~/.bashrc`).

## Formato CSV

Intestazione esatta:

```
url,tipo,nome_traccia,testo
```

- `url`: URL completo video/playlist. Qualsiasi sito supportato da `yt-dlp` (YouTube, Vimeo, ...).
- `tipo`: `audioonly` oppure `video`.
- `nome_traccia`: nome desiderato del file (senza estensione). Se vuoto, viene usato il titolo del video (sanitizzato).
- `testo`: `si` oppure `no`.

Esempio (`examples/brani_esempio.csv` incluso):

```csv
url,tipo,nome_traccia,testo
https://www.youtube.com/watch?v=VIDEO_ID,audioonly,Canzone bella,si
https://www.youtube.com/watch?v=VIDEO_ID,video,Video canzone,no
```

Regole: righe vuote ignorate; spazi/UTF-8/accenti gestiti; URL o campi non validi → errore per riga senza bloccare le altre.

## Comportamento download

- **audioonly**: miglior traccia audio → convertita in MP3, metadati e thumbnail/cover se disponibili. File: `<nome_traccia>.mp3`.
- **video**: video+audio migliore qualità ragionevole, merge MP4. File: `<nome_traccia>.mp4`.
- **testo=si** (audio): cerca testi via LRCLIB; salva `<nome_traccia>.lrc` (sincronizzato, stesso basename dell'audio) se disponibile, altrimenti `<nome_traccia>.txt` ("testo semplice salvato"), altrimenti "testo non trovato". Nessun testo inventato, nessun tag testo incorporato automaticamente.
- **File già esistente** nella destinazione: non sovrascritto, stato "saltato/già presente".
- **Playlist**: il link può essere convertito in CSV dalla finestra dedicata; ogni elemento viene poi scaricato nella stessa cartella di destinazione (naming sicuro/deterministico).
- **Errori/URL non valido/tipo invalido**: segnalati per riga, gli altri download proseguono.
- **Stato e ripresa**: `download_state.json` nella destinazione; al riavvio con stesso CSV+destinazione l'app propone di saltare i già completati.
- **Interruzione**: pulsante "Interrompi" ferma la coda in modo pulito.

## Test

I test non eseguono download reali da YouTube (uso di mock):

```bash
cd yt-music-downloader
uv run pytest
```

## Note su testi e copyright (LRC/LRCLIB)

- I testi e la loro sincronizzazione possono essere protetti da copyright; salva e usa solo materiale per cui hai diritto.
- LRCLIB è un servizio pubblico/community: la disponibilità/accuratezza non è garantita. Il client invia un `User-Agent` identificativo e rispetta un uso responsabile.

## Limitazioni note

- La qualità/disponibilità dipende dal sito, da `yt-dlp` e FFmpeg. Alcuni contenuti (DRM, region-lock, membri, SABR-only) possono restare non scaricabili.
- Il fallback multi-client YouTube aiuta ma non garantisce ogni link; aggiorna `yt-dlp` (`uv lock --upgrade-package yt-dlp && uv sync`) quando YouTube cambia.
- Per ridurre il rate limiting l'app applica un piccolo delay tra richieste/download e ferma la coda se rileva un blocco per rate limit: in quel caso attendi circa un'ora prima di riprovare.
- Il recupero LRC non è garantito per ogni brano; in assenza di sync viene salvato testo semplice se disponibile.
- La verifica GUI/end-to-end reale richiede un ambiente grafico e URL di test autorizzati.


## Cosa viene versionato

Versionati: codice sorgente, test, documentazione, `pyproject.toml`, `uv.lock`, script di avvio e file di esempio in `examples/`.

Esclusi da `.gitignore`: `.venv/`, `.uv-cache/`, cache Python/pytest, `e2e_output/`, media scaricati (`.mp3`, `.mp4`, `.m4a`, `.webm`, ...), testi `.lrc`/`.srt`, log, `app_config.json`, `download_state.json`, CSV locali e file sensibili come `cookies.txt`.
