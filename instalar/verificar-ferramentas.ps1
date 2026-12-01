# STL Navigator — verificador de ferramentas (Windows).
# Confere o que o STL Navigator precisa e o que e recomendado; oferece instalar o que faltar pelo winget.
#   powershell -ExecutionPolicy Bypass -File verificar-ferramentas.ps1            interativo
#   powershell -ExecutionPolicy Bypass -File verificar-ferramentas.ps1 -SoVer     so mostra a lista
# Codigo de saida: 0 = tudo o que e obrigatorio esta ok; 1 = falta algo obrigatorio.
param([switch]$SoVer)
if ($env:STLNAV_TESTE) { $SoVer = $true }
$faltaObrig = $false
$temWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

function Linha($sim, $nome, $txt) { Write-Host ("  {0} {1,-26} {2}" -f $sim, $nome, $txt) }
function Pergunta($txt) { if ($SoVer) { return $false }; $r = Read-Host "   -> $txt (S/N)"; return ($r -match '^[sS]') }
function Recarrega-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') }
function Winget-Instala($id, $nome) {
  if (-not $temWinget) { return $false }
  if (Pergunta "Instalar $nome agora pelo winget?") {
    winget install -e --id $id --scope user --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { winget install -e --id $id --accept-package-agreements --accept-source-agreements }
    Recarrega-Path; return $true
  }
  return $false
}
function Python-Ok {
  # ignora o "python" de fachada da Microsoft Store (WindowsApps), que abre a loja em vez de rodar
  foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
    $cmd = Get-Command $c[0] -ErrorAction SilentlyContinue
    if (-not $cmd -or $cmd.Source -like '*WindowsApps*') { continue }
    try {
      $v = & $c[0] @($c | Select-Object -Skip 1) -c "import sys; print('%d.%d.%d' % sys.version_info[:3]); sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) { return @{ cmd = $c; versao = $v } }
    } catch { }
  }
  return $null
}

$win = try { (Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).Caption } catch { 'Windows' }
Write-Host ""
Write-Host "== Ferramentas para o STL Navigator ($win, PowerShell $($PSVersionTable.PSVersion))"
Write-Host ""
Write-Host "Obrigatorias"

$py = Python-Ok
if (-not $py) {
  Linha 'X' 'Python 3.10+' 'nao encontrado'
  if (Winget-Instala 'Python.Python.3.12' 'o Python 3.12') { $py = Python-Ok }
  elseif (Pergunta 'Abrir a pagina de download do Python (marque "Add python.exe to PATH")?') { Start-Process 'https://www.python.org/downloads/windows/' }
}
if ($py) {
  Linha 'OK' 'Python 3.10+' "$($py.versao) ($($py.cmd -join ' '))"
  & $py.cmd[0] @($py.cmd | Select-Object -Skip 1) -m venv --help *> $null
  if ($LASTEXITCODE -eq 0) { Linha 'OK' 'Python venv/pip' 'ok' } else { Linha 'X' 'Python venv/pip' 'modulo venv indisponivel'; $faltaObrig = $true }
} else { $faltaObrig = $true }

try { Invoke-WebRequest -Uri 'https://pypi.org/simple/pip/' -Method Head -TimeoutSec 8 -UseBasicParsing | Out-Null; Linha 'OK' 'Internet (pypi.org)' 'ok' }
catch { Linha 'X' 'Internet (pypi.org)' 'sem acesso - necessaria para instalar as dependencias'; $faltaObrig = $true }

$tar = Join-Path $env:WINDIR 'System32\tar.exe'
if (Test-Path $tar) { Linha 'OK' 'tar.exe (ZIP/RAR/7Z)' 'do Windows' } else { Linha 'X' 'tar.exe (ZIP/RAR/7Z)' 'nao encontrado (vem no Windows 10 1803+)'; $faltaObrig = $true }
if ($PSVersionTable.PSVersion.Major -ge 5) { Linha 'OK' 'PowerShell 5+' "$($PSVersionTable.PSVersion)" } else { Linha 'X' 'PowerShell 5+' 'atualize o Windows'; $faltaObrig = $true }

Write-Host ""
Write-Host "Recomendadas"
if ($temWinget) { Linha 'OK' 'winget' 'instalador de programas do Windows' } else { Linha 'o' 'winget' 'nao encontrado - instale o "Instalador de Aplicativo" pela Microsoft Store' }
if (Get-Command git -ErrorAction SilentlyContinue) { Linha 'OK' 'git' ((git --version) -replace 'git version ', '') }
else {
  Linha 'o' 'git' 'nao encontrado - usado para atualizar pelo painel quando instalado com git clone'
  if (-not (Winget-Instala 'Git.Git' 'o git')) { if (Pergunta 'Abrir a pagina de download do git?') { Start-Process 'https://git-scm.com/download/win' } }
}
$pf = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, (Join-Path $env:LOCALAPPDATA 'Programs')) | Where-Object { $_ }
$fats = @()
foreach ($n in @('Snapmaker_Orca', 'Snapmaker Orca', 'OrcaSlicer', 'Bambu Studio', 'Creality', 'ElegooSlicer', 'Prusa3D\PrusaSlicer', 'AnycubicSlicerNext')) {
  foreach ($b in $pf) { if (Test-Path (Join-Path $b $n)) { $fats += ($n -replace '.*\\', ''); break } }
}
if (Get-ChildItem -Path $pf -Filter 'UltiMaker Cura*' -Directory -ErrorAction SilentlyContinue) { $fats += 'UltiMaker Cura' }
if ($fats.Count) { Linha 'OK' 'Fatiador' ($fats -join ', ') }
else {
  Linha 'o' 'Fatiador' 'nenhum encontrado - instale o da sua impressora (Snapmaker Orca, OrcaSlicer, Bambu Studio...)'
  if (-not (Winget-Instala 'SoftFever.OrcaSlicer' 'o OrcaSlicer (fatiador gratuito)')) { }
}

Write-Host ""
Write-Host "Opcionais"
$scad = (Get-Command openscad -ErrorAction SilentlyContinue) -or ($pf | Where-Object { Test-Path (Join-Path $_ 'OpenSCAD\openscad.exe') })
if ($scad) { Linha 'OK' 'OpenSCAD' 'miniaturas de STL sem foto' }
else {
  Linha 'o' 'OpenSCAD' 'nao encontrado - gera miniaturas de STL sem foto (as capas 3D do painel tambem servem)'
  if (-not (Winget-Instala 'OpenSCAD.OpenSCAD' 'o OpenSCAD')) { }
}

Write-Host ""
if ($faltaObrig) { Write-Host 'Falta algo obrigatorio (X). Resolva e rode de novo.' } else { Write-Host 'Tudo o que e obrigatorio esta pronto.' }
Write-Host 'Legenda: OK = ok, X = obrigatorio faltando, o = recomendado/opcional faltando'
if ($faltaObrig) { exit 1 } else { exit 0 }
