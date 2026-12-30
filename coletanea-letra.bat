@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -m engine.coletanea_letra %*
pause
