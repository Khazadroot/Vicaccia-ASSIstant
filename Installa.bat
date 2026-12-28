@echo off
cd /d "%~dp0"
python -m venv .venv
if errorlevel 1 (
    echo Python non trovato. Installa Python 3.11-3.15 spuntando "Add python.exe to PATH".
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -m pip install -r requirements.txt
echo Installazione completata. Ora apri avvia.bat.
pause