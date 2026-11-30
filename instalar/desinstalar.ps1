# STL Navigator — desinstalar no Windows (rodado por "Desinstalar STL Navigator.bat").
# Remove atalhos, inicio automatico, ambiente (.venv) e icone. Pergunta antes de apagar a configuracao.
# NAO apaga sua biblioteca, os modelos, _meus_dados nem _stlnavigator.
$Raiz = Split-Path -Parent $PSScriptRoot
$Cod = Join-Path $Raiz 'stlnavigator'
Write-Host '== Desinstalar STL Navigator'
$r = Read-Host 'Continuar? (S/N)'
if ($r -notmatch '^[sS]') { Write-Host 'Nada foi feito.'; exit 0 }

# servidor deste STL Navigator (pelo caminho do codigo; nao mexe em outros programas)
$alvo = (Join-Path $Cod 'servidor.py')
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like "*$alvo*" } | ForEach-Object {
  Stop-Process -Id $_.ProcessId -Force; Write-Host "OK Servidor parado (PID $($_.ProcessId))" }

foreach ($p in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) {
  $l = Join-Path $p 'STL Navigator.lnk'; if (Test-Path $l) { Remove-Item $l; Write-Host "OK Atalho removido: $l" }
}
Remove-Item -Recurse -Force (Join-Path $Cod '.venv'), (Join-Path $Cod '.icone') -ErrorAction SilentlyContinue
Write-Host 'OK Ambiente Python removido'
$cfg = Join-Path $Cod 'config.json'
if (Test-Path $cfg) {
  $r = Read-Host 'Apagar tambem a configuracao (pasta da biblioteca, fatiador, perfil)? (S/N)'
  if ($r -match '^[sS]') { Remove-Item $cfg; Write-Host 'OK Configuracao apagada' }
}
Write-Host ''
Write-Host 'Pronto. Sua biblioteca e seus dados (_meus_dados) continuam onde estao.'
Write-Host "Para apagar o programa de vez, apague a pasta: $Raiz"
