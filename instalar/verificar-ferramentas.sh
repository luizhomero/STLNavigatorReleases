#!/bin/bash
# STL Navigator — verificador de ferramentas (macOS).
# Confere o que o STL Navigator precisa e o que é recomendado; oferece instalar o que faltar.
#   bash verificar-ferramentas.sh            interativo (pergunta antes de instalar cada item)
#   bash verificar-ferramentas.sh --so-ver   só mostra a lista (não instala nada)
# Código de saída: 0 = tudo o que é obrigatório está ok; 1 = falta algo obrigatório.
SO_VER=""; [ "$1" = "--so-ver" ] || [ -n "$STLNAV_TESTE" ] && SO_VER=1
OK="✓"; NAO="✗"; OPC="○"
falta_obrig=0
tem_clt() { xcode-select -p >/dev/null 2>&1; }
tem_brew() { command -v brew >/dev/null 2>&1 || [ -x /opt/homebrew/bin/brew ] || [ -x /usr/local/bin/brew ]; }
BREW="$(command -v brew || ls /opt/homebrew/bin/brew /usr/local/bin/brew 2>/dev/null | head -1)"
pergunta() { [ -n "$SO_VER" ] && return 1; read -r -p "   → $1 [s/N] " R; [[ "$R" =~ ^[sS] ]]; }
linha() { printf "  %s %-26s %s\n" "$1" "$2" "$3"; }

echo ""
echo "== Ferramentas para o STL Navigator (macOS $(sw_vers -productVersion 2>/dev/null))"
echo ""
echo "Obrigatórias"

# Python 3.10+ (ignora o /usr/bin/python3 de "fachada" quando as Ferramentas de Linha de Comando não estão instaladas,
# porque chamá-lo abre a janela de instalação da Apple)
PY=""
for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 "$(command -v python3)"; do
  [ -z "$c" ] || [ ! -x "$c" ] && continue
  [ "$c" = "/usr/bin/python3" ] && ! tem_clt && continue
  if "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -n "$PY" ]; then
  linha "$OK" "Python 3.10+" "$("$PY" -c 'import platform; print(platform.python_version())') ($PY)"
  if "$PY" -m venv --help >/dev/null 2>&1; then linha "$OK" "Python venv/pip" "ok"; else linha "$NAO" "Python venv/pip" "módulo venv indisponível"; falta_obrig=1; fi
else
  linha "$NAO" "Python 3.10+" "não encontrado"
  if tem_brew && pergunta "Instalar o Python 3.12 pelo Homebrew?"; then "$BREW" install python@3.12
  elif pergunta "Abrir a página de download do Python (python.org)?"; then open "https://www.python.org/downloads/macos/"; echo "   Instale e rode de novo."
  fi
  falta_obrig=1
fi
if curl -sI --max-time 6 https://pypi.org/simple/pip/ >/dev/null 2>&1; then linha "$OK" "Internet (pypi.org)" "ok"
else linha "$NAO" "Internet (pypi.org)" "sem acesso — necessária para instalar as dependências"; falta_obrig=1; fi
for t in curl bsdtar sips; do
  if command -v $t >/dev/null 2>&1; then linha "$OK" "$t" "do sistema"; else linha "$NAO" "$t" "não encontrado (vem com o macOS)"; falta_obrig=1; fi
done

echo ""
echo "Recomendadas"
# git: atualizações pelo painel (modo git) e para baixar o projeto com git clone
GIT="$(command -v git)"
if [ -n "$GIT" ] && { [ "$GIT" != "/usr/bin/git" ] || tem_clt; }; then
  linha "$OK" "git" "$("$GIT" --version | cut -d' ' -f3)"
else
  linha "$OPC" "git" "não encontrado — usado para atualizar pelo painel quando instalado com git clone"
  if tem_brew && pergunta "Instalar o git pelo Homebrew?"; then "$BREW" install git
  elif pergunta "Instalar as Ferramentas de Linha de Comando da Apple (trazem o git)?"; then xcode-select --install
  fi
fi
if tem_brew; then linha "$OK" "Homebrew" "$BREW"; else linha "$OPC" "Homebrew" "opcional — facilita instalar Python/git/OpenSCAD (brew.sh)"; fi

# fatiador (cálculo de tempo/peso e "Abrir no fatiador")
FAT=""
for a in "Snapmaker Orca" OrcaSlicer BambuStudio "Bambu Studio" "Creality Print" ElegooSlicer PrusaSlicer "UltiMaker Cura"; do
  [ -d "/Applications/$a.app" ] || [ -d "$HOME/Applications/$a.app" ] && FAT="${FAT:+$FAT, }$a"
done
if [ -n "$FAT" ]; then linha "$OK" "Fatiador" "$FAT"
else
  linha "$OPC" "Fatiador" "nenhum encontrado — instale o da sua impressora (Snapmaker Orca, OrcaSlicer, Bambu Studio…)"
  pergunta "Abrir a página do OrcaSlicer (fatiador gratuito)?" && open "https://github.com/SoftFever/OrcaSlicer/releases"
fi

echo ""
echo "Opcionais"
if [ -d /Applications/OpenSCAD.app ] || command -v openscad >/dev/null 2>&1; then linha "$OK" "OpenSCAD" "miniaturas de STL sem foto"
else
  linha "$OPC" "OpenSCAD" "não encontrado — gera miniaturas de STL sem foto (as capas 3D do painel também servem)"
  if tem_brew && pergunta "Instalar o OpenSCAD pelo Homebrew?"; then "$BREW" install --cask openscad
  elif pergunta "Abrir a página do OpenSCAD?"; then open "https://openscad.org/downloads.html"; fi
fi

echo ""
if [ $falta_obrig -eq 0 ]; then echo "Tudo o que é obrigatório está pronto."; else echo "Falta algo obrigatório (✗). Resolva e rode de novo."; fi
echo "Legenda: $OK ok · $NAO obrigatório faltando · $OPC recomendado/opcional faltando"
exit $falta_obrig
