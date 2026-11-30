@echo off
REM Windows: abre o STL Navigator. Instalacao completa: instalar\Instalar STL Navigator.bat
cd /d "%~dp0.."
if exist stlnavigator\.venv\Scripts\python.exe (stlnavigator\.venv\Scripts\python.exe -I stlnavigator\servidor.py %*) else (py -3 -I stlnavigator\servidor.py %*)
pause
