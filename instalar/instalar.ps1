# STL Navigator — instalador para Windows (rodado por "Instalar STL Navigator.bat").
# Confere o Python 3.10+ (oferece instalar pelo winget), cria o ambiente (.venv) com as dependências, gera o ícone,
# cria atalhos no Menu Iniciar e na Área de Trabalho e (se quiser) inicia junto com o Windows. No fim abre o assistente.
# Não mexe nos seus modelos. Para remover: "Desinstalar STL Navigator.bat".
$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Cod = Join-Path $Raiz 'stlnavigator'
$Versao = (Get-Content (Join-Path $Raiz 'VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)
Write-Host ""
Write-Host "== STL Navigator $Versao - instalacao"
Write-Host ""

function Testa-Python($exe, $args0) {
  try { & $exe @args0 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}
function Acha-Python {
  if ((Get-Command py -ErrorAction SilentlyContinue) -and (Testa-Python 'py' @('-3'))) { return @('py', @('-3')) }
  foreach ($c in @('python', 'python3')) { if ((Get-Command $c -ErrorAction SilentlyContinue) -and (Testa-Python $c @())) { return @($c, @()) } }
  return $null
}

# programa dentro de Downloads: funciona, mas some se a pasta for limpa
if ($Raiz -like (Join-Path $env:USERPROFILE 'Downloads') + '*') {
  Write-Host 'AVISO: o STL Navigator esta dentro de Downloads. Recomendado: mova a pasta para Documentos antes de instalar'
  Write-Host '(se Downloads for limpo, o programa e a configuracao somem junto). Continuando mesmo assim.'; Write-Host ''
}

# 0. Ferramentas (Python, internet, git, fatiador...): mostra a lista e oferece instalar o que faltar
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'verificar-ferramentas.ps1')
if ($LASTEXITCODE -ne 0) { Write-Host ''; Write-Host 'Instalacao interrompida: falta algo obrigatorio (veja a lista acima).'; exit 1 }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
Write-Host ''

# 1. Python
$py = Acha-Python
if (-not $py) {
  Write-Host "Python 3.10 ou mais novo nao encontrado."
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    $r = Read-Host "Instalar o Python 3.12 agora pelo winget? (S/N)"
    if ($r -match '^[sS]') {
      winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
      $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
      $py = Acha-Python
    }
  }
  if (-not $py) {
    Write-Host "Instale o Python pelo site e rode este instalador de novo (marque 'Add python.exe to PATH')."
    Start-Process 'https://www.python.org/downloads/windows/'
    exit 1
  }
}
$exe, $pyArgs = $py
Write-Host "OK Python: $exe $pyArgs"

# 2. Ambiente e dependencias
$venv = Join-Path $Cod '.venv'
$vpy = Join-Path $venv 'Scripts\python.exe'
$vpyw = Join-Path $venv 'Scripts\pythonw.exe'
if (-not (Test-Path $vpy)) { Write-Host '... criando o ambiente (.venv)'; & $exe @pyArgs -m venv $venv }
Write-Host '... instalando dependencias (precisa de internet; pode levar 1-2 minutos na primeira vez)'
& $vpy -m pip install -q --disable-pip-version-check --upgrade pip
& $vpy -m pip install -q --disable-pip-version-check -r (Join-Path $Raiz 'requirements.txt')
Write-Host 'OK Dependencias instaladas'

# 3. Icone
& $vpy (Join-Path $Raiz 'instalar\icone.py') (Join-Path $Cod '.icone') | Out-Null
$ico = Join-Path $Cod '.icone\icone.ico'
Write-Host 'OK Icone'

# 4. Atalhos (pythonw = sem janela preta; o servidor abre o navegador sozinho)
$ws = New-Object -ComObject WScript.Shell
function Cria-Atalho($pasta, $extra) {
  $l = $ws.CreateShortcut((Join-Path $pasta 'STL Navigator.lnk'))
  $l.TargetPath = $vpyw
  $l.Arguments = "-I -X utf8 `"$(Join-Path $Cod 'servidor.py')`" $extra"
  $l.WorkingDirectory = $Cod
  $l.IconLocation = $ico
  $l.Description = 'STL Navigator - biblioteca de modelos 3D'
  $l.Save()
}
Cria-Atalho ([Environment]::GetFolderPath('Programs')) ''
Cria-Atalho ([Environment]::GetFolderPath('Desktop')) ''
Write-Host 'OK Atalhos no Menu Iniciar e na Area de Trabalho'

# 5. Iniciar com o Windows (opcional)
$r = Read-Host 'Iniciar o STL Navigator (em segundo plano) sempre que ligar o computador? (S/N)'
if ($r -match '^[sS]') { Cria-Atalho ([Environment]::GetFolderPath('Startup')) '--sem-abrir'; Write-Host 'OK Vai iniciar junto com o Windows' }

Write-Host ''
Write-Host 'Pronto! Abrindo o STL Navigator (na primeira vez aparece o assistente de configuracao)...'
Start-Process -FilePath $vpyw -ArgumentList "-I -X utf8 `"$(Join-Path $Cod 'servidor.py')`"" -WorkingDirectory $Cod
