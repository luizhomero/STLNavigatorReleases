@echo off
REM Windows: importa os arquivos novos e atualiza o navegador.
cd /d "%~dp0.."
if exist stlnavigator\.venv\Scripts\python.exe (stlnavigator\.venv\Scripts\python.exe -I stlnavigator\importar_e_atualizar.py %*) else (py -3 -I stlnavigator\importar_e_atualizar.py %*)
pause
