# STL Navigator - gera o instalador do Windows (STL-Navigator-Setup-X.Y.Z.exe) com Python embutido.
# Rode por "Construir instalador.bat" (nesta pasta), num Windows 10/11 64 bits com internet.
# O que faz:
#   1. confere/instala as ferramentas: winget, Python 3.10+ (para baixar as dependencias) e Inno Setup 6
#   2. monta build\windows\STL Navigator\: codigo (stlnavigator\) + Python embutido oficial (python.org) + dependencias
#   3. testa o Python embutido (imports e configuracao fora da pasta do programa)
#   4. gera dist\STL-Navigator-Setup-X.Y.Z.exe com o Inno Setup
# Nada e instalado no seu computador alem das ferramentas do passo 1 (e so com a sua confirmacao no winget).
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest fica muito lento com a barra no PowerShell 5
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Versao = (Get-Content (Join-Path $Raiz 'VERSION') -Raw).Trim()
$Build = Join-Path $Raiz 'build\windows'
$Est = Join-Path $Build 'STL Navigator'
$Dist = Join-Path $Raiz 'dist'
function Passo($t) { Write-Host ''; Write-Host "== $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "OK $t" -ForegroundColor Green }
function Falha($t) { Write-Host "X  $t" -ForegroundColor Red; exit 1 }
function Recarrega-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }

Write-Host "== STL Navigator $Versao - construir o instalador do Windows ($Raiz)"
if (-not [Environment]::Is64BitOperatingSystem) { Falha 'precisa de Windows 64 bits' }

# ---------------------------------------------------------------- 1. ferramentas
Passo '1/4 Ferramentas'
$winget = Get-Command winget -ErrorAction SilentlyContinue
if ($winget) { Ok 'winget' } else { Write-Host 'o  winget nao encontrado (instale o "Instalador de Aplicativo" pela Microsoft Store se faltar algo abaixo)' }

function Acha-Python {
  foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
    try {
      $exe = $c[0]; $a = @(); if ($c.Count -gt 1) { $a = $c[1..($c.Count - 1)] }
      $v = & $exe @a -c "import sys,struct;print('%d.%d.%d %d' % (sys.version_info[:3] + (struct.calcsize('P')*8,)))" 2>$null
      if ($LASTEXITCODE -eq 0 -and $v) {
        $ver, $bits = $v.Trim().Split(' ')
        $p = $ver.Split('.')
        if ([int]$p[0] -eq 3 -and [int]$p[1] -ge 10 -and $bits -eq '64') { return @{ exe = $exe; args = $a; versao = $ver } }
      }
    } catch { }
  }
  return $null
}
$Py = Acha-Python
if (-not $Py) {
  if (-not $winget) { Falha 'Python 3.10+ (64 bits) nao encontrado. Instale de https://www.python.org/downloads/ e rode de novo.' }
  Write-Host '... instalando Python 3.13 (winget)'
  winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
  Recarrega-Path
  $Py = Acha-Python
  if (-not $Py) { Falha 'Python instalado, mas nao encontrado. Feche esta janela e rode de novo.' }
}
Ok "Python $($Py.versao) ($($Py.exe) $($Py.args -join ' '))"
function RodaPy { & $Py.exe @($Py.args) @args; if ($LASTEXITCODE -ne 0) { Falha "python $($args -join ' ')" } }

$IsccCands = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe")
$Iscc = $IsccCands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $Iscc) {
  if (-not $winget) { Falha 'Inno Setup 6 nao encontrado. Instale de https://jrsoftware.org/isdl.php e rode de novo.' }
  Write-Host '... instalando Inno Setup 6 (winget; pode pedir permissao de administrador)'
  winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
  $Iscc = $IsccCands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
  if (-not $Iscc) { Falha 'Inno Setup instalado, mas ISCC.exe nao encontrado. Rode de novo.' }
}
Ok "Inno Setup ($Iscc)"

# ---------------------------------------------------------------- 2. montar a pasta do programa
Passo '2/4 Montando o programa com Python embutido'
if (Test-Path $Est) { Remove-Item -Recurse -Force $Est }
New-Item -ItemType Directory -Force -Path $Est, (Join-Path $Build 'cache'), $Dist | Out-Null
robocopy (Join-Path $Raiz 'stlnavigator') (Join-Path $Est 'stlnavigator') /E /XD .venv .icone __pycache__ kits /XF config.json config.json.tmp /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Falha 'copia do codigo' }
foreach ($f in @('LICENSE', 'THIRD_PARTY_NOTICES.md', 'VERSION', 'CHANGELOG.md', 'requirements.txt', 'README.md')) {
  $s = Join-Path $Raiz $f; if (Test-Path $s) { Copy-Item $s $Est }
}
Set-Content -Path (Join-Path $Est 'EMPACOTADO') -Value 'Instalado pelo instalador do Windows: configuracao em %APPDATA%\STL Navigator' -Encoding ASCII
Ok 'codigo copiado'

$pv = $Py.versao
$zipNome = "python-$pv-embed-amd64.zip"
$zip = Join-Path (Join-Path $Build 'cache') $zipNome
if (-not (Test-Path $zip)) {
  Write-Host "... baixando $zipNome (python.org)"
  try { Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/$pv/$zipNome" -OutFile $zip }
  catch { Remove-Item $zip -ErrorAction SilentlyContinue; Falha "nao consegui baixar https://www.python.org/ftp/python/$pv/$zipNome ($_)" }
}
Expand-Archive -Path $zip -DestinationPath (Join-Path $Est 'python') -Force
$pth = Get-ChildItem (Join-Path $Est 'python') -Filter 'python*._pth' | Select-Object -First 1
if (-not $pth) { Falha 'arquivo ._pth do Python embutido nao encontrado' }
$zipStd = (Get-ChildItem (Join-Path $Est 'python') -Filter 'python*.zip' | Select-Object -First 1).Name
# caminhos do Python embutido: biblioteca padrao, dependencias e o codigo do STL Navigator
Set-Content -Path $pth.FullName -Encoding ASCII -Value @($zipStd, '.', 'Lib\site-packages', '..\stlnavigator', 'import site')
Ok "Python $pv embutido"

Write-Host '... instalando as dependencias dentro do Python embutido (precisa de internet)'
$req = Join-Path $Build 'requirements-instalador.txt'
Get-Content (Join-Path $Raiz 'requirements.txt') | Where-Object { $_ -notmatch '^\s*gdown' } | Set-Content -Encoding ASCII $req
RodaPy -m pip install --disable-pip-version-check --no-warn-script-location --only-binary=:all: --target (Join-Path $Est 'python\Lib\site-packages') -r $req
Ok 'dependencias'

# icone (gerado pelo proprio Python embutido, que ja tem o Pillow)
$EmbPy = Join-Path $Est 'python\python.exe'
& $EmbPy -I -X utf8 (Join-Path $Raiz 'instalar\icone.py') (Join-Path $Build 'icone') | Out-Null
if ($LASTEXITCODE -ne 0) { Falha 'icone' }
Copy-Item (Join-Path $Build 'icone\icone.ico') (Join-Path $Est 'stlnavigator\icone.ico') -Force
Ok 'icone'

# ---------------------------------------------------------------- 3. teste do Python embutido
Passo '3/4 Testando o Python embutido'
$appdataReal = $env:APPDATA
$env:APPDATA = Join-Path $Build 'teste-appdata'   # o teste nao mexe na sua configuracao
try {
  $saida = & $EmbPy -I -X utf8 -c "import plataforma as P, psutil, numpy, trimesh, PIL, json, sys; print(json.dumps({'empacotado': P.EMPACOTADO, 'config': P.CFG_P, 'python': sys.version.split()[0]}))"
  if ($LASTEXITCODE -ne 0) { Falha 'o Python embutido nao carregou o STL Navigator e as dependencias' }
  $r = $saida | ConvertFrom-Json
  if (-not $r.empacotado -or -not $r.config.StartsWith($env:APPDATA)) { Falha "configuracao no lugar errado: $saida" }
  Ok "imports e configuracao em %APPDATA%\STL Navigator (Python $($r.python))"
} finally { $env:APPDATA = $appdataReal }

# ---------------------------------------------------------------- 4. instalador
Passo '4/4 Gerando o instalador (Inno Setup)'
& $Iscc /Q "/DVersao=$Versao" "/DFonte=$Est" "/DSaida=$Dist" (Join-Path $PSScriptRoot 'stlnavigator.iss')
if ($LASTEXITCODE -ne 0) { Falha 'Inno Setup' }
$exe = Join-Path $Dist "STL-Navigator-Setup-$Versao.exe"
$mb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Ok "$exe ($mb MB)"
Write-Host ''
Write-Host 'Pronto. Para testar: rode o .exe (o Windows pode avisar "O Windows protegeu o computador" ->'
Write-Host '"Mais informacoes" -> "Executar assim mesmo"; o instalador ainda nao e assinado).'
Start-Process explorer.exe -ArgumentList "/select,`"$exe`""
