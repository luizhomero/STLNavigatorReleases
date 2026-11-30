@echo off
REM Windows: confere as ferramentas que o STL Navigator usa e oferece instalar o que faltar.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verificar-ferramentas.ps1"
echo.
pause
