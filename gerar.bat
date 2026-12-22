@echo off
cd /d "%~dp0"
if not exist output mkdir output
.venv\Scripts\python.exe -m engine.generate >> output\gerador.log 2>&1
