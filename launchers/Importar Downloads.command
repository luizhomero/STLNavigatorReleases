#!/bin/bash
# macOS: importa os STL/3MF novos das pastas de config.json › "importar_de" e atualiza o navegador.
cd "$(dirname "$0")/.." || exit 1
PY=stlnavigator/.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" -I -X utf8 stlnavigator/importar_e_atualizar.py "$@"
echo; read -n1 -p "Tecle algo para fechar…"
