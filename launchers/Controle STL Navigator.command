#!/bin/bash
# macOS: controle do servidor do STL Navigator (duplo clique) — iniciar, ver se está ligado, parar, log.
# Para só abrir o programa, use "STL Navigator.command" (ou o app em Aplicativos).
bash "$(dirname "$0")/controle.sh" "$@"
echo; read -n1 -r -p "Tecle algo para fechar…" || true
