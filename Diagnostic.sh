#!/usr/bin/env bash
# Diagnostic d'Athena (Linux) : vérifie l'installation sans rien modifier et écrit diagnostic.txt dans ce dossier.
R="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$R/venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
if [ -z "$PY" ]; then echo "Python introuvable : lance d'abord  bash install.sh"; exit 1; fi
cd "$R/app" || exit 1
exec "$PY" diagnostic.py "$@"
