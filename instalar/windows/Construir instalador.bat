@echo off
rem STL Navigator - gera o instalador .exe do Windows (Python embutido + Inno Setup).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0construir-instalador.ps1"
pause
