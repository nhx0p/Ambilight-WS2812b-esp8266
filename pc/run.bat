@echo off
rem Premiere installation puis lancement. Double-clic suffit.
cd /d "%~dp0"

if not exist ".venv" (
    echo Creation de l'environnement Python...
    py -3 -m venv .venv || python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)

pythonw main.py %*
