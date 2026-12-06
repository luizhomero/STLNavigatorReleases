#!/usr/bin/env bash
# STL Navigator — controle do servidor local (macOS e Linux): iniciar, parar, status, log.
#
# Usado por "launchers/Controle STL Navigator.command" (duplo clique) e por "Scripts/stlnavigator.sh" (repositório).
# Independente: acha o programa pela pasta deste script e lê a biblioteca e a porta da configuração em uso
# (stlnavigator/config.json ou, instalado, a pasta do usuário). Sem argumentos abre um menu; veja --help.
#
# Parar o servidor: só o processo que escuta na porta E cuja linha de comando é o stlnavigator/servidor.py
# (pelo PID; nunca por nome).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$SCRIPT_DIR/.." && pwd)"
CODIGO="$RAIZ/stlnavigator"
SERVIDOR="$CODIGO/servidor.py"
LOGS=""   # definido depois: <biblioteca>/_stlnavigator/logs (ou a pasta temporária)

BIBLIOTECA=""
PORTA=""
ACAO=""
ABRIR=1

# ---------- utilidades
if [[ -t 1 ]]; then V=$'\033[32m'; A=$'\033[33m'; R=$'\033[31m'; N=$'\033[1m'; X=$'\033[0m'; else V=""; A=""; R=""; N=""; X=""; fi
write_step() { printf '\n%s==> %s%s\n' "$N" "$1" "$X"; }
ok()   { printf '%s✓ %s%s\n' "$V" "$1" "$X"; }
aviso(){ printf '%s! %s%s\n' "$A" "$1" "$X"; }
die()  { printf '\n%s[ERRO] %s%s\n' "$R" "$1" "$X" >&2; exit 1; }

usage() {
  cat <<'EOF'
Uso:
  controle.sh                 Menu interativo
  controle.sh [ação] [opções]

Ações:
  --iniciar          Inicia o servidor nesta janela e abre o navegador (Ctrl+C para parar)
  --fundo            Inicia em segundo plano (log em <biblioteca>/_stlnavigator/logs) e abre o navegador
  --status           Mostra se está rodando, porta, PID, biblioteca e versão
  --parar            Para o servidor que está rodando na porta (pede confirmação)
  --abrir            Só abre o endereço no navegador
  --log              Mostra o fim do último log do modo segundo plano

Opções:
  --biblioteca <pasta>   Pasta da biblioteca (padrão: a da configuração)
  --porta <n>            Porta (padrão: a da configuração, ou 8765)
  --sem-abrir            Não abre o navegador ao iniciar
  -h, --help             Mostra esta ajuda
EOF
}

python_do_projeto() {
  if [[ -x "$CODIGO/.venv/bin/python" ]]; then echo "$CODIGO/.venv/bin/python"; return; fi
  command -v python3 >/dev/null 2>&1 || die "python3 não encontrado. Instale o Python 3 (python.org) ou rode instalar/Instalar STL Navigator.command"
  echo python3
}

ler_config() {   # valor de uma chave da configuração em uso (plataforma.py sabe onde ela fica); vazio se não houver
  "$PY" -I -c 'import sys
sys.path.insert(0, sys.argv[1])
try:
    import plataforma as P; v = P.CFG.get(sys.argv[2])
except Exception:
    v = None
print("" if v is None else v)' "$CODIGO" "$1" 2>/dev/null || true
}

url() { echo "http://127.0.0.1:$PORTA"; }

pid_na_porta() {   # PID que escuta na porta (vazio se nenhum)
  command -v lsof >/dev/null 2>&1 || { echo ""; return; }
  lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN -t 2>/dev/null | head -1 || true
}

eh_nosso() {   # o PID roda o stlnavigator/servidor.py?
  local cmd; cmd="$(ps -o command= -p "$1" 2>/dev/null || true)"
  [[ "$cmd" == *"stlnavigator/servidor.py"* ]]
}

responde() { curl -s -o /dev/null --max-time 2 "$(url)/api/versao"; }

abrir_navegador() {
  if command -v open >/dev/null 2>&1; then open "$(url)"; elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$(url)" >/dev/null 2>&1; else echo "Abra no navegador: $(url)"; fi
}

checar_biblioteca() {
  [[ -n "$BIBLIOTECA" ]] || { aviso "Nenhuma biblioteca configurada: o servidor vai abrir o assistente de primeiro uso."; return; }
  [[ -d "$BIBLIOTECA" ]] || die "Pasta da biblioteca não existe: $BIBLIOTECA (disco externo desconectado?)"
}

ja_rodando() {   # 0 = já há um STL Navigator nesta porta
  local pid; pid="$(pid_na_porta)"
  [[ -z "$pid" ]] && return 1
  if eh_nosso "$pid"; then return 0; fi
  die "A porta $PORTA está ocupada por outro programa (PID $pid: $(ps -o comm= -p "$pid" 2>/dev/null)). Use --porta com outro número."
}

# ---------- ações
status() {
  write_step "Status"
  echo "Projeto:    $RAIZ"
  echo "Versão:     $(cat "$RAIZ/VERSION" 2>/dev/null || echo '?')"
  echo "Biblioteca: ${BIBLIOTECA:-(não configurada)}"
  echo "Endereço:   $(url)"
  local pid; pid="$(pid_na_porta)"
  if [[ -z "$pid" ]]; then aviso "Servidor parado."; return 0; fi
  if eh_nosso "$pid"; then
    ok "Rodando (PID $pid)$(responde && echo ', respondendo' || echo ', mas ainda não respondeu')"
    ps -o etime= -p "$pid" | sed 's/^ */Ligado há:  /'
  else
    aviso "A porta $PORTA está ocupada por outro programa (PID $pid)."
  fi
}

iniciar() {   # $1 = "fundo" ou vazio
  checar_biblioteca
  if ja_rodando; then ok "O STL Navigator já está rodando em $(url) (PID $(pid_na_porta))."; if [[ $ABRIR == 1 ]]; then abrir_navegador; fi; return 0; fi
  local args=(-I -X utf8 "$SERVIDOR"); [[ -n "$BIBLIOTECA" ]] && args+=("$BIBLIOTECA"); args+=(--porta "$PORTA" --sem-abrir)
  if [[ "${1:-}" == "fundo" ]]; then
    mkdir -p "$LOGS"; local log; log="$LOGS/servidor-$(date +%Y%m%d-%H%M%S).log"
    write_step "Iniciando em segundo plano"
    # solto do Terminal: sessão própria, sem herdar a janela (fechar o Terminal não derruba o servidor)
    "$PY" -I -c 'import subprocess, sys
log = open(sys.argv[1], "ab")
subprocess.Popen(sys.argv[3:], cwd=sys.argv[2], stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, start_new_session=True)' "$log" "$RAIZ" "$PY" "${args[@]}"
    for _ in $(seq 1 30); do responde && break; sleep 0.5; done
    if responde; then ok "Rodando em $(url) (PID $(pid_na_porta)). Log: $log"; if [[ $ABRIR == 1 ]]; then abrir_navegador; fi
    else aviso "Não respondeu em 15 s. Últimas linhas do log:"; tail -20 "$log"; return 1; fi
  else
    write_step "Iniciando em $(url)  (Ctrl+C para parar)"
    if [[ $ABRIR == 1 ]]; then ( for _ in $(seq 1 30); do responde && { abrir_navegador; break; }; sleep 0.5; done ) & fi
    cd "$RAIZ" && exec "$PY" "${args[@]}"
  fi
}

parar() {
  local pid; pid="$(pid_na_porta)"
  [[ -n "$pid" ]] || { aviso "Nenhum servidor na porta $PORTA."; return 0; }
  eh_nosso "$pid" || die "A porta $PORTA é de outro programa (PID $pid); não vou mexer nele."
  if [[ -t 0 && "${SIM:-}" != 1 ]]; then
    read -r -p "Parar o STL Navigator (PID $pid)? Tarefas em andamento (ex.: fatiamento) também param. [s/N]: " r
    [[ "$r" =~ ^[sSyY]$ ]] || { echo "Nada feito."; return 0; }
  fi
  kill "$pid"
  for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || { ok "Servidor parado."; return 0; }; sleep 0.25; done
  aviso "Ainda rodando após 5 s (PID $pid). Para forçar: kill -9 $pid"
}

mostrar_log() {
  local ult; ult="$(ls -t "$LOGS"/servidor-*.log 2>/dev/null | head -1 || true)"
  [[ -n "$ult" ]] || { aviso "Nenhum log em $LOGS (o log só existe quando o servidor é iniciado em segundo plano por aqui)."; return 0; }
  write_step "$ult"; tail -40 "$ult"
}

menu() {
  while true; do
    printf '\n%sSTL Navigator %s%s — %s\n' "$N" "$(cat "$RAIZ/VERSION" 2>/dev/null)" "$X" "$(url)"
    local pid; pid="$(pid_na_porta)"
    if [[ -n "$pid" ]] && eh_nosso "$pid"; then ok "rodando (PID $pid)"; else echo "parado"; fi
    echo "Biblioteca: ${BIBLIOTECA:-(não configurada)}"
    cat <<'EOF'

  1) Iniciar nesta janela e abrir o navegador
  2) Iniciar em segundo plano e abrir o navegador
  3) Abrir o navegador
  4) Status
  5) Parar o servidor
  6) Ver o log (segundo plano)
  7) Trocar a porta
  8) Trocar a biblioteca
  0) Sair
EOF
    read -r -p "Escolha: " op || exit 0
    case "$op" in
      1) iniciar ;;
      2) iniciar fundo || true ;;
      3) abrir_navegador ;;
      4) status ;;
      5) parar ;;
      6) mostrar_log ;;
      7) read -r -p "Nova porta [$PORTA]: " p; [[ "$p" =~ ^[0-9]{2,5}$ ]] && PORTA="$p" || [[ -z "$p" ]] || aviso "Porta inválida." ;;
      8) read -r -p "Pasta da biblioteca [$BIBLIOTECA]: " b; b="${b%/}"; b="${b//\\ / }"; b="${b#\'}"; b="${b%\'}"
         if [[ -z "$b" ]]; then :; elif [[ -d "$b" ]]; then BIBLIOTECA="$b"; LOGS="$b/_stlnavigator/logs"; ok "Biblioteca: $b (só para esta execução)"; else aviso "Pasta não encontrada: $b"; fi ;;
      0|q|Q|"") exit 0 ;;
      *) aviso "Opção inválida." ;;
    esac
  done
}

# ---------- argumentos
while [[ $# -gt 0 ]]; do
  case "$1" in
    --iniciar|--fundo|--status|--parar|--abrir|--log) ACAO="${1#--}" ;;
    --biblioteca) BIBLIOTECA="${2:?informe a pasta}"; shift ;;
    --porta) PORTA="${2:?informe a porta}"; shift ;;
    --sem-abrir) ABRIR=0 ;;
    -h|--help) usage; exit 0 ;;
    *) usage; die "Opção desconhecida: $1" ;;
  esac
  shift
done

[[ -f "$SERVIDOR" ]] || die "Não achei $SERVIDOR — este script precisa ficar em <programa>/launchers/."
PY="$(python_do_projeto)"
[[ -n "$BIBLIOTECA" ]] || BIBLIOTECA="$(ler_config biblioteca)"
[[ -n "$PORTA" ]] || PORTA="$(ler_config porta)"; PORTA="${PORTA:-8765}"
[[ "$PORTA" =~ ^[0-9]+$ ]] || die "Porta inválida: $PORTA"
if [[ -n "$BIBLIOTECA" && -d "$BIBLIOTECA" ]]; then LOGS="$BIBLIOTECA/_stlnavigator/logs"; else LOGS="${TMPDIR:-/tmp}/stlnavigator-logs"; fi

case "$ACAO" in
  "") menu ;;
  iniciar) iniciar ;;
  fundo) iniciar fundo ;;
  status) status ;;
  parar) parar ;;
  abrir) abrir_navegador ;;
  log) mostrar_log ;;
esac
