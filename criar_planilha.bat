@echo off
cd /d "%~dp0"
.venv\Scripts\python emissor_web.py --criar-modelo
pause
