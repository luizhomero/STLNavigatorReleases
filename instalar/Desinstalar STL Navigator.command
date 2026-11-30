#!/bin/bash
# STL Navigator — desinstalar no macOS.
# Remove: o app, o início automático, o ambiente (.venv) e o ícone gerado. Pergunta antes de apagar a configuração.
# NÃO apaga sua biblioteca, os modelos, _meus_dados (avaliações, vendas, custos) nem _stlnavigator.
cd "$(dirname "$0")/.." || exit 1
RAIZ="$PWD"; COD="$RAIZ/stlnavigator"; ID="com.luizhomero.stlnavigator"
APPS="${STLNAV_APPS:-$HOME/Applications}"
echo "== Desinstalar STL Navigator"
read -r -p "Continuar? [s/N] " R; [[ "$R" =~ ^[sS] ]] || { echo "Nada foi feito."; exit 0; }

# servidor deste STL Navigator (pelo caminho do código; não mexe em outros programas)
for P in $(pgrep -f "$COD/servidor.py"); do kill "$P" 2>/dev/null && echo "✓ Servidor parado (PID $P)"; done
launchctl bootout "gui/$(id -u)/$ID" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$ID.plist" && echo "✓ Início automático removido"
rm -rf "$APPS/STL Navigator.app" && echo "✓ App removido"
rm -rf "$COD/.venv" "$COD/.icone" && echo "✓ Ambiente Python removido"
if [ -f "$COD/config.json" ]; then
  read -r -p "Apagar também a configuração (pasta da biblioteca, fatiador, perfil)? [s/N] " R
  [[ "$R" =~ ^[sS] ]] && rm -f "$COD/config.json" && echo "✓ Configuração apagada"
fi
echo ""
echo "Pronto. Sua biblioteca e seus dados (_meus_dados) continuam onde estão."
echo "Para apagar o programa de vez, apague a pasta: $RAIZ"
read -n1 -r -p "Tecle algo para fechar…" || true
