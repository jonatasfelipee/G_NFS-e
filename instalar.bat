@echo off
cd /d "%~dp0"
python -m venv .venv || goto erro
.venv\Scripts\python -m pip install -r requirements.txt || goto erro
.venv\Scripts\python -m playwright install chromium || goto erro
echo Instalacao concluida. Edite o config.ini.
pause
exit /b 0
:erro
echo Falhou. Confira se o Python 3.10+ esta instalado e no PATH.
pause
exit /b 1
