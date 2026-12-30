#!/usr/bin/env bash
# Lance Athena (Linux). Ses messages vont dans athena.log, dans ce dossier.
#   bash Athena.sh             : normal, sans console
#   bash Athena.sh --console   : messages affichés en direct dans ce terminal (pour comprendre un problème)
R="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$R/venv/bin/python"
if [ ! -x "$PY" ]; then
    echo "Athena n'est pas installée (venv introuvable) : lance d'abord  bash install.sh"
    exit 1
fi
cd "$R/app" || exit 1
if [ "${1:-}" = "--console" ]; then
    exec "$PY" ui_qt.py
fi
"$PY" Athena.pyw "$@" &
