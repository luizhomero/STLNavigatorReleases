#!/bin/bash
# macOS: confere as ferramentas que o STL Navigator usa (Python, git, fatiador…) e oferece instalar o que faltar.
bash "$(dirname "$0")/verificar-ferramentas.sh"
echo; read -n1 -r -p "Tecle algo para fechar…" || true
