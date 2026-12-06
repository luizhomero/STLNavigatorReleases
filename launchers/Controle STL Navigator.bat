@echo off
REM Windows: controle do servidor do STL Navigator (iniciar, ver se esta ligado, parar, log).
REM Para so abrir o programa, use "STL Navigator.bat" (ou o atalho do Menu Iniciar).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0controle.ps1" %*
pause
