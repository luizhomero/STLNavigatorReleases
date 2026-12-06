# STL Navigator - controle do servidor local no Windows: iniciar, ver se esta ligado, parar, log.
# Usado por "Controle STL Navigator.bat" (duplo clique). Le a biblioteca e a porta da configuracao em uso.
# Parar: so o processo que escuta na porta E roda stlnavigator\servidor.py (pelo PID; nunca por nome).
param([string]$Acao = '', [string]$Biblioteca = '', [int]$Porta = 0, [switch]$SemAbrir)
$ErrorActionPreference = 'Stop'
$Raiz = Split-Path $PSScriptRoot -Parent
$Cod = Join-Path $Raiz 'stlnavigator'
$Servidor = Join-Path $Cod 'servidor.py'
if (-not (Test-Path $Servidor)) { Write-Host "[ERRO] Nao achei $Servidor" -ForegroundColor Red; exit 1 }

function Python-Do-Programa {
  foreach ($p in @((Join-Path $Raiz 'python\python.exe'), (Join-Path $Cod '.venv\Scripts\python.exe'))) { if (Test-Path $p) { return @($p) } }
  if (Get-Command py -ErrorAction SilentlyContinue) { return @('py', '-3') }
  if (Get-Command python -ErrorAction SilentlyContinue) { return @('python') }
  Write-Host '[ERRO] Python nao encontrado. Rode instalar\Instalar STL Navigator.bat' -ForegroundColor Red; exit 1
}
$PY = Python-Do-Programa
function Py { param([string[]]$a) if ($PY.Count -gt 1) { & $PY[0] $PY[1..($PY.Count-1)] @a } else { & $PY[0] @a } }

function Ler-Config([string]$chave) {
  $codigo = 'import sys' + "`n" + 'sys.path.insert(0, sys.argv[1])' + "`n" + 'try:' + "`n" + '    import plataforma as P; v = P.CFG.get(sys.argv[2])' + "`n" + 'except Exception:' + "`n" + '    v = None' + "`n" + 'print("" if v is None else v)'
  try { return ((Py @('-I', '-c', $codigo, $Cod, $chave)) | Select-Object -Last 1) } catch { return '' }
}
if (-not $Biblioteca) { $Biblioteca = Ler-Config 'biblioteca' }
if (-not $Porta) { $c = Ler-Config 'porta'; $Porta = if ($c -match '^\d+$') { [int]$c } else { 8765 } }
function Url { "http://127.0.0.1:$Porta" }
function Pasta-Logs { if ($Biblioteca -and (Test-Path $Biblioteca)) { Join-Path $Biblioteca '_stlnavigator\logs' } else { Join-Path $env:TEMP 'stlnavigator-logs' } }

function Pid-Na-Porta {
  try { (Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction Stop | Select-Object -First 1).OwningProcess } catch { $null }
}
function Eh-Nosso($id) {
  try { $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$id").CommandLine } catch { return $false }
  return ($cmd -and $cmd -match 'stlnavigator[\\/]servidor\.py')
}
function Responde { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "$(Url)/api/versao" | Out-Null; $true } catch { $false } }
function Abrir { Start-Process (Url) }

function Status {
  Write-Host "`n==> Status"
  Write-Host "Programa:   $Raiz"
  Write-Host "Versao:     $(Get-Content (Join-Path $Raiz 'VERSION') -ErrorAction SilentlyContinue)"
  Write-Host "Biblioteca: $(if ($Biblioteca) { $Biblioteca } else { '(nao configurada)' })"
  Write-Host "Endereco:   $(Url)"
  $id = Pid-Na-Porta
  if (-not $id) { Write-Host '! Servidor parado.' -ForegroundColor Yellow; return }
  if (Eh-Nosso $id) { Write-Host "OK Rodando (PID $id)$(if (Responde) { ', respondendo' } else { ', ainda nao respondeu' })" -ForegroundColor Green }
  else { Write-Host "! A porta $Porta esta ocupada por outro programa (PID $id)." -ForegroundColor Yellow }
}

function Iniciar {
  if ($Biblioteca -and -not (Test-Path $Biblioteca)) { Write-Host "[ERRO] Pasta da biblioteca nao existe: $Biblioteca (disco externo desconectado?)" -ForegroundColor Red; return }
  $id = Pid-Na-Porta
  if ($id) {
    if (Eh-Nosso $id) { Write-Host "OK O STL Navigator ja esta rodando em $(Url) (PID $id)." -ForegroundColor Green; if (-not $SemAbrir) { Abrir }; return }
    Write-Host "[ERRO] A porta $Porta esta ocupada por outro programa (PID $id)." -ForegroundColor Red; return
  }
  $logs = Pasta-Logs; New-Item -ItemType Directory -Force -Path $logs | Out-Null
  $log = Join-Path $logs ("servidor-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
  $exe = $PY[0] -replace 'python\.exe$', 'pythonw.exe'; if (-not (Test-Path $exe)) { $exe = $PY[0] }
  $argv = @(); if ($PY.Count -gt 1) { $argv += $PY[1..($PY.Count-1)] }
  $argv += @('-I', '-X', 'utf8', "`"$Servidor`""); if ($Biblioteca) { $argv += "`"$Biblioteca`"" }; $argv += @('--porta', "$Porta", '--sem-abrir')
  Write-Host "`n==> Iniciando em segundo plano"
  Start-Process -FilePath $exe -ArgumentList $argv -WorkingDirectory $Raiz -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError "$log.erro" | Out-Null
  for ($i = 0; $i -lt 30 -and -not (Responde); $i++) { Start-Sleep -Milliseconds 500 }
  if (Responde) { Write-Host "OK Rodando em $(Url) (PID $(Pid-Na-Porta)). Log: $log" -ForegroundColor Green; if (-not $SemAbrir) { Abrir } }
  else { Write-Host '! Nao respondeu em 15 s. Ultimas linhas do log:' -ForegroundColor Yellow; Get-Content "$log.erro", $log -Tail 20 -ErrorAction SilentlyContinue }
}

function Parar([switch]$Sim) {
  $id = Pid-Na-Porta
  if (-not $id) { Write-Host "! Nenhum servidor na porta $Porta." -ForegroundColor Yellow; return }
  if (-not (Eh-Nosso $id)) { Write-Host "[ERRO] A porta $Porta e de outro programa (PID $id); nao vou mexer nele." -ForegroundColor Red; return }
  if (-not $Sim) { $r = Read-Host "Parar o STL Navigator (PID $id)? Tarefas em andamento tambem param. [s/N]"; if ($r -notmatch '^[sSyY]$') { Write-Host 'Nada feito.'; return } }
  Stop-Process -Id $id
  for ($i = 0; $i -lt 20; $i++) { if (-not (Get-Process -Id $id -ErrorAction SilentlyContinue)) { Write-Host 'OK Servidor parado.' -ForegroundColor Green; return }; Start-Sleep -Milliseconds 250 }
  Write-Host "! Ainda rodando apos 5 s (PID $id)." -ForegroundColor Yellow
}

function Ver-Log {
  $ult = Get-ChildItem (Pasta-Logs) -Filter 'servidor-*.log*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 2
  if (-not $ult) { Write-Host "! Nenhum log em $(Pasta-Logs) (o log so existe quando o servidor e iniciado por aqui)." -ForegroundColor Yellow; return }
  foreach ($f in $ult) { Write-Host "`n==> $($f.FullName)"; Get-Content $f.FullName -Tail 40 }
}

function Menu {
  while ($true) {
    Write-Host "`nSTL Navigator $(Get-Content (Join-Path $Raiz 'VERSION') -ErrorAction SilentlyContinue) - $(Url)"
    $id = Pid-Na-Porta
    if ($id -and (Eh-Nosso $id)) { Write-Host "OK rodando (PID $id)" -ForegroundColor Green } else { Write-Host 'parado' }
    Write-Host "Biblioteca: $(if ($Biblioteca) { $Biblioteca } else { '(nao configurada)' })"
    Write-Host "`n  1) Iniciar e abrir o navegador`n  2) Abrir o navegador`n  3) Status`n  4) Parar o servidor`n  5) Ver o log`n  0) Sair"
    switch (Read-Host 'Escolha') {
      '1' { Iniciar } '2' { Abrir } '3' { Status } '4' { Parar } '5' { Ver-Log }
      { $_ -in @('0', 'q', '') } { return }
      default { Write-Host '! Opcao invalida.' -ForegroundColor Yellow }
    }
  }
}

switch ($Acao) {
  ''        { Menu }
  'iniciar' { Iniciar }
  'status'  { Status }
  'parar'   { Parar }
  'abrir'   { Abrir }
  'log'     { Ver-Log }
  default   { Write-Host "Uso: controle.ps1 [-Acao iniciar|status|parar|abrir|log] [-Biblioteca <pasta>] [-Porta <n>] [-SemAbrir]" }
}
