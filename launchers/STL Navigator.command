#!/bin/bash
# macOS: abre o STL Navigator (servidor local + navegador). Sem biblioteca configurada, abre o assistente.
# Opcional: passe a pasta da biblioteca como argumento. Instalação completa: instalar/Instalar STL Navigator.command
cd "$(dirname "$0")/.." || exit 1
PY=stlnavigator/.venv/bin/python; [ -x "$PY" ] || PY=python3
exec "$PY" -I -X utf8 stlnavigator/servidor.py "$@"
