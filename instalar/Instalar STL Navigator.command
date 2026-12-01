#!/bin/bash
# STL Navigator — instalador para macOS (duplo clique).
# O que faz: confere o Python 3.10+, cria o ambiente (.venv) com as dependências, gera o ícone, cria o app
# "STL Navigator" em ~/Aplicativos e (se você quiser) abre o servidor ao iniciar o Mac. No fim abre o assistente.
# Não mexe nos seus modelos. Para remover: "Desinstalar STL Navigator.command".
# Modo teste (desenvolvimento): STLNAV_TESTE=1 STLNAV_APPS=/pasta/qualquer ./Instalar...  (não cria login item nem abre nada)
set -e
cd "$(dirname "$0")/.." || exit 1
RAIZ="$PWD"; COD="$RAIZ/stlnavigator"
APPS="${STLNAV_APPS:-$HOME/Applications}"
TESTE="${STLNAV_TESTE:-}"
ID="com.luizhomero.stlnavigator"
VERSAO="$(cat "$RAIZ/VERSION" 2>/dev/null || echo '?')"
echo ""
echo "== STL Navigator $VERSAO — instalação"
echo ""

# programa dentro de Downloads: funciona, mas some se a pasta for limpa
case "$RAIZ" in "$HOME/Downloads"*) echo "⚠ O STL Navigator está dentro de Downloads. Recomendado: mova a pasta para Documentos antes de instalar"
  echo "  (se Downloads for limpo, o programa e a configuração somem junto). Continuando mesmo assim."; echo "";; esac

# 0. Ferramentas (Python, internet, git, fatiador…): mostra a lista e oferece instalar o que faltar
if ! bash "$RAIZ/instalar/verificar-ferramentas.sh" ${TESTE:+--so-ver}; then
  echo ""; echo "Instalação interrompida: falta algo obrigatório (veja a lista acima)."
  [ -z "$TESTE" ] && { read -n1 -r -p "Tecle algo para fechar…" || true; }
  exit 1
fi
echo ""

# 1. Python 3.10 ou mais novo
PY=""
for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 "$(command -v python3)"; do
  if [ -n "$c" ] && [ -x "$c" ] && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "✗ Python 3.10 ou mais novo não encontrado."
  if [ -z "$TESTE" ]; then
    osascript -e 'display dialog "O STL Navigator precisa do Python 3.10 ou mais novo.\n\nVou abrir a página de download do python.org. Instale e rode este instalador de novo." buttons {"OK"} default button 1 with icon caution' >/dev/null 2>&1 || true
    open "https://www.python.org/downloads/macos/"
  fi
  exit 1
fi
echo "✓ Python: $PY ($("$PY" -c 'import platform; print(platform.python_version())'))"

# 2. Ambiente e dependências
if [ ! -x "$COD/.venv/bin/python" ]; then
  echo "… criando o ambiente (.venv)"; "$PY" -m venv "$COD/.venv"
fi
VPY="$COD/.venv/bin/python"
echo "… instalando dependências (precisa de internet; pode levar 1–2 minutos na primeira vez)"
"$VPY" -m pip install -q --disable-pip-version-check --upgrade pip
"$VPY" -m pip install -q --disable-pip-version-check -r "$RAIZ/requirements.txt"
echo "✓ Dependências instaladas"

# 3. Ícone
"$VPY" "$RAIZ/instalar/icone.py" "$COD/.icone" >/dev/null && echo "✓ Ícone"

# 4. App "STL Navigator" (um app mínimo: inicia o servidor ou só abre a página se ele já estiver rodando)
APP="$APPS/STL Navigator.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$COD/.icone/icone.icns" "$APP/Contents/Resources/icone.icns"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>STL Navigator</string>
  <key>CFBundleDisplayName</key><string>STL Navigator</string>
  <key>CFBundleIdentifier</key><string>$ID</string>
  <key>CFBundleVersion</key><string>$VERSAO</string>
  <key>CFBundleShortVersionString</key><string>$VERSAO</string>
  <key>CFBundleExecutable</key><string>stlnavigator</string>
  <key>CFBundleIconFile</key><string>icone</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
</dict></plist>
PLIST
cat > "$APP/Contents/MacOS/stlnavigator" <<SCRIPT
#!/bin/bash
# Gerado pelo instalador do STL Navigator.
COD="$COD"
PORTA=\$("$VPY" -I -c "import json,sys;print(json.load(open(sys.argv[1])).get('porta') or 8765)" "\$COD/config.json" 2>/dev/null || echo 8765)
if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:\$PORTA/"; then
  open "http://127.0.0.1:\$PORTA/"
else
  nohup "$VPY" -I "\$COD/servidor.py" > "\$HOME/Library/Logs/STL Navigator.log" 2>&1 &
fi
SCRIPT
chmod +x "$APP/Contents/MacOS/stlnavigator"
touch "$APP"
echo "✓ App criado: $APP"

# 5. Abrir ao iniciar o Mac (opcional)
PLA="$HOME/Library/LaunchAgents/$ID.plist"
if [ -z "$TESTE" ]; then
  read -r -p "Iniciar o STL Navigator (em segundo plano) sempre que ligar o Mac? [s/N] " R || R=""
  if [[ "$R" =~ ^[sS] ]]; then
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLA" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$ID</string>
  <key>ProgramArguments</key><array><string>$VPY</string><string>-I</string><string>$COD/servidor.py</string><string>--sem-abrir</string></array>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/STL Navigator.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/STL Navigator.log</string>
</dict></plist>
PLIST
    launchctl bootout "gui/$(id -u)/$ID" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLA" 2>/dev/null || launchctl load -w "$PLA"
    echo "✓ Vai iniciar junto com o Mac (para desligar: Desinstalar ou apague $PLA)"
  fi
fi

echo ""
echo "Pronto! Abra o STL Navigator pelo app em $APPS (ou pelo Launchpad/Spotlight)."
if [ -z "$TESTE" ]; then
  echo "Abrindo agora… (na primeira vez aparece o assistente de configuração)"
  open "$APP"
  echo ""; read -n1 -r -p "Tecle algo para fechar esta janela…" || true
fi
