#!/bin/bash
# STL Navigator — desinstalar no macOS.
# Básico: remove o app, o início automático, o ambiente Python (.venv) e o ícone gerado.
# Remoção completa (para testar a instalação do zero): também pergunta, item a item, sobre configuração,
# dados gerados na biblioteca, modelos importados, seus dados (_meus_dados) e a própria pasta do programa.
# Seus modelos originais NUNCA são apagados.
# Modo teste: STLNAV_APPS=/pasta (onde está o app) e respostas pela entrada padrão.
cd "$(dirname "$0")/.." || exit 1
RAIZ="$PWD"; COD="$RAIZ/stlnavigator"; ID="com.luizhomero.stlnavigator"
APPS="${STLNAV_APPS:-$HOME/Applications}"
sim() { read -r -p "$1 [s/N] " R; [[ "$R" =~ ^[sS] ]]; }

echo "== Desinstalar STL Navigator ($RAIZ)"
echo ""
echo "  1) Básico   — app, início automático e ambiente Python (mantém configuração e todos os dados)"
echo "  2) Completo — também configuração, dados gerados e (se quiser) modelos importados e seus dados"
echo "                (use para testar a instalação do zero)"
read -r -p "Escolha 1, 2 ou Enter para cancelar: " MODO
[[ "$MODO" == "1" || "$MODO" == "2" ]] || { echo "Nada foi feito."; exit 0; }

# biblioteca configurada (lida antes de apagar a configuração)
BIB=""
[ -f "$COD/config.json" ] && BIB="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("biblioteca") or "")' "$COD/config.json" 2>/dev/null)"

# 1. servidores: o desta pasta sempre; no modo completo, qualquer STL Navigator (ex.: outra cópia baixada antes)
for P in $(pgrep -f "$COD/servidor.py"); do kill "$P" 2>/dev/null && echo "✓ Servidor parado (PID $P)"; done
if [ "$MODO" = "2" ] && [ -z "$STLNAV_TESTE" ]; then   # modo teste: nunca mexe em servidores de outras pastas
  for P in $(pgrep -f "stlnavigator/servidor.py"); do
    C="$(ps -o command= -p "$P")"
    if sim "  Parar também o STL Navigator de outra pasta? ($C)"; then kill "$P" 2>/dev/null && echo "✓ Parado (PID $P)"; fi
  done
fi
launchctl bootout "gui/$(id -u)/$ID" 2>/dev/null || true
[ -f "$HOME/Library/LaunchAgents/$ID.plist" ] && rm -f "$HOME/Library/LaunchAgents/$ID.plist" && echo "✓ Início automático removido"
[ -d "$APPS/STL Navigator.app" ] && rm -rf "$APPS/STL Navigator.app" && echo "✓ App removido ($APPS)"
[ -d "/Applications/STL Navigator.app" ] && sim "Remover também /Applications/STL Navigator.app?" && rm -rf "/Applications/STL Navigator.app" && echo "✓ App removido (/Applications)"
rm -rf "$COD/.venv" "$COD/.icone" "$COD/__pycache__" && echo "✓ Ambiente Python removido"

if [ "$MODO" = "1" ]; then
  if [ -f "$COD/config.json" ] && sim "Apagar também a configuração (pasta da biblioteca, fatiador, perfil)?"; then rm -f "$COD/config.json"; echo "✓ Configuração apagada"; fi
else
  echo ""
  echo "-- Remoção completa --"
  [ -f "$COD/config.json" ] && rm -f "$COD/config.json" && echo "✓ Configuração apagada (o assistente volta a aparecer)"
  case "$BIB" in "/"|"$HOME"|"$HOME/"|"") BIB="";; esac   # trava: nunca a raiz nem a pasta do usuário
  if [ -n "$BIB" ] && [ -d "$BIB" ]; then
    echo "Biblioteca: $BIB"
    if sim "Apagar os dados GERADOS na biblioteca (_stlnavigator, Navegador, INDICE.md)? São refeitos sozinhos."; then
      rm -rf "$BIB/_stlnavigator" "$BIB/Navegador" "$BIB/INDICE.md" && echo "✓ Dados gerados apagados"
    fi
    if [ -d "$BIB/Pessoais" ] && sim "Apagar os modelos IMPORTADOS (pasta Pessoais — cópias; os originais em Downloads continuam)?"; then
      rm -rf "$BIB/Pessoais" && echo "✓ Pessoais apagada"
    fi
    if [ -d "$BIB/_meus_dados" ]; then
      echo "ATENÇÃO: _meus_dados tem suas avaliações, vendas, custos, menu e capas. Apagar NÃO TEM VOLTA."
      read -r -p "Para apagar, digite APAGAR (ou Enter para manter): " R
      [ "$R" = "APAGAR" ] && rm -rf "$BIB/_meus_dados" && echo "✓ _meus_dados apagada" || echo "  _meus_dados mantida"
    fi
  fi
  if [ -d "$RAIZ/.git" ]; then echo "(A pasta do programa é um repositório git — cópia de desenvolvimento; não é apagada.)"
  elif sim "Apagar a pasta do programa ($RAIZ)?"; then
    echo "A pasta será apagada ao fechar esta janela."
    ( sleep 2; rm -rf "$RAIZ" ) >/dev/null 2>&1 &
  fi
fi
echo ""
echo "Pronto. Seus modelos originais não foram tocados."
read -n1 -r -p "Tecle algo para fechar…" || true
