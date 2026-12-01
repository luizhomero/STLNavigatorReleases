# STL Navigator — desinstalar no Windows (rodado por "Desinstalar STL Navigator.bat").
# Basico: atalhos, inicio automatico, ambiente Python (.venv) e icone.
# Remocao completa (para testar a instalacao do zero): tambem pergunta, item a item, sobre configuracao, dados gerados
# na biblioteca, modelos importados, seus dados (_meus_dados) e a propria pasta do programa.
# Seus modelos originais NUNCA sao apagados.
$Raiz = Split-Path -Parent $PSScriptRoot
$Cod = Join-Path $Raiz 'stlnavigator'
function Sim($txt) { $r = Read-Host "$txt (S/N)"; return ($r -match '^[sS]') }

Write-Host "== Desinstalar STL Navigator ($Raiz)"
Write-Host ''
Write-Host '  1) Basico   - atalhos, inicio automatico e ambiente Python (mantem configuracao e todos os dados)'
Write-Host '  2) Completo - tambem configuracao, dados gerados e (se quiser) modelos importados e seus dados'
Write-Host '                (use para testar a instalacao do zero)'
$modo = Read-Host 'Escolha 1, 2 ou Enter para cancelar'
if ($modo -ne '1' -and $modo -ne '2') { Write-Host 'Nada foi feito.'; exit 0 }

# biblioteca configurada (lida antes de apagar a configuracao)
$cfg = Join-Path $Cod 'config.json'
$bib = ''
if (Test-Path $cfg) { try { $bib = (Get-Content $cfg -Raw -Encoding UTF8 | ConvertFrom-Json).biblioteca } catch { } }

# 1. servidores: o desta pasta sempre; no modo completo, qualquer STL Navigator (ex.: uma copia baixada antes)
$procs = Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*servidor.py*' }
# o pythonw do .venv abre um processo filho com a mesma linha de comando: uma pergunta por servidor, nao por processo
foreach ($g in ($procs | Group-Object CommandLine)) {
  $deste = $g.Name -like "*$Cod*"
  if ($deste -or ($modo -eq '2' -and -not $env:STLNAV_TESTE -and (Sim "  Parar tambem o STL Navigator de outra pasta? ($($g.Name))"))) {
    $ids = @($g.Group | ForEach-Object { $_.ProcessId })
    $ids | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
    Write-Host "OK Servidor parado (PID $($ids -join ', '))"
  }
}
foreach ($pasta in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) {
  $l = Join-Path $pasta 'STL Navigator.lnk'; if (Test-Path $l) { Remove-Item $l -Force; Write-Host "OK Atalho removido: $l" }
}
Remove-Item -Recurse -Force (Join-Path $Cod '.venv'), (Join-Path $Cod '.icone'), (Join-Path $Cod '__pycache__') -ErrorAction SilentlyContinue
Write-Host 'OK Ambiente Python removido'

if ($modo -eq '1') {
  if ((Test-Path $cfg) -and (Sim 'Apagar tambem a configuracao (pasta da biblioteca, fatiador, perfil)?')) { Remove-Item $cfg -Force; Write-Host 'OK Configuracao apagada' }
} else {
  Write-Host ''; Write-Host '-- Remocao completa --'
  if (Test-Path $cfg) { Remove-Item $cfg -Force; Write-Host 'OK Configuracao apagada (o assistente volta a aparecer)' }
  # trava: nunca a raiz de um disco nem a pasta do usuario
  if ($bib -and ($bib -eq $env:USERPROFILE -or $bib -match '^[A-Za-z]:\\?$')) { $bib = '' }
  if ($bib -and (Test-Path $bib)) {
    Write-Host "Biblioteca: $bib"
    if (Sim 'Apagar os dados GERADOS na biblioteca (_stlnavigator, Navegador, INDICE.md)? Sao refeitos sozinhos.') {
      foreach ($n in @('_stlnavigator', 'Navegador', 'INDICE.md')) { Remove-Item -Recurse -Force (Join-Path $bib $n) -ErrorAction SilentlyContinue }
      Write-Host 'OK Dados gerados apagados'
    }
    $pes = Join-Path $bib 'Pessoais'
    if ((Test-Path $pes) -and (Sim 'Apagar os modelos IMPORTADOS (pasta Pessoais - copias; os originais em Downloads continuam)?')) {
      Remove-Item -Recurse -Force $pes; Write-Host 'OK Pessoais apagada'
    }
    $md = Join-Path $bib '_meus_dados'
    if (Test-Path $md) {
      Write-Host 'ATENCAO: _meus_dados tem suas avaliacoes, vendas, custos, menu e capas. Apagar NAO TEM VOLTA.'
      $r = Read-Host 'Para apagar, digite APAGAR (ou Enter para manter)'
      if ($r -ceq 'APAGAR') { Remove-Item -Recurse -Force $md; Write-Host 'OK _meus_dados apagada' } else { Write-Host '  _meus_dados mantida' }
    }
  }
  if (Test-Path (Join-Path $Raiz '.git')) { Write-Host '(A pasta do programa e um repositorio git - copia de desenvolvimento; nao e apagada.)' }
  elseif (Sim "Apagar a pasta do programa ($Raiz)?") {
    Write-Host 'A pasta sera apagada alguns segundos depois de fechar esta janela.'
    Start-Process -WindowStyle Hidden cmd -ArgumentList '/c', "timeout /t 4 /nobreak >nul & rmdir /s /q `"$Raiz`""
  }
}
Write-Host ''
Write-Host 'Pronto. Seus modelos originais nao foram tocados.'
