#!/usr/bin/env bash
set -euo pipefail

# Genera lo snippet per i comandi globali ytdl-* (alias verso .venv del progetto).
# IMPORTANTE: questo script NON modifica file fuori dalla cartella del progetto.
# Per applicarlo a ~/.bashrc serve autorizzazione esplicita dell'utente.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR"
YTDL_VENV="$PROJECT_DIR/.venv"
MARK_START="# YTDL CONFIG"
MARK_END="# END YTDL CONFIG"
SNIPPET_FILE="$PROJECT_DIR/bashrc-snippet-ytdl.txt"

read -r -d '' BLOCK <<BLOCK_EOF || true
$MARK_START
YTDL_VENV="$YTDL_VENV"
# alias per ogni entry point esposto dal venv (nuovi comandi disponibili al prossimo shell)
for _ytdl_cmd in "\$YTDL_VENV"/bin/ytdl-*; do
    [ -x "\$_ytdl_cmd" ] && alias "\$(basename "\$_ytdl_cmd")"="\$_ytdl_cmd"
done
for _ytdl_cmd in "\$YTDL_VENV"/bin/yt-music-downloader; do
    [ -x "\$_ytdl_cmd" ] && alias "\$(basename "\$_ytdl_cmd")"="\$_ytdl_cmd"
done
unset _ytdl_cmd
alias ytdl-env="source \$YTDL_VENV/bin/activate && echo 'ytdl env activated'"
$MARK_END
BLOCK_EOF

printf "%s\n" "$BLOCK" > "$SNIPPET_FILE"

echo "Snippet generato in: $SNIPPET_FILE"
echo
echo "---- INIZIO SNIPPET ----"
printf "%s\n" "$BLOCK"
echo "---- FINE SNIPPET ----"
echo
echo "Per abilitarlo globalmente (solo se autorizzato), aggiungi/sostituisci il blocco tra"
echo "  $MARK_START e $MARK_END nel tuo ~/.bashrc con il contenuto sopra,"
echo "poi apri un nuovo terminale oppure esegui: source ~/.bashrc"
echo "Comandi attesi (se presenti nel venv): ytdl-run, ytdl-gui, yt-music-downloader, ytdl-env"
