@echo off
cd /d "%~dp0"
title Jarvis installieren

set PY=
py -3 --version >nul 2>&1 && set PY=py -3
if not defined PY (python --version >nul 2>&1 && set PY=python)
if not defined PY goto nopython

%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 goto nopython

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto failed
echo Installiere Pakete, das dauert ein paar Minuten...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" stoppwort.py
".venv\Scripts\python.exe" einrichten.py
if errorlevel 1 goto failed
pause
exit /b 0

:nopython
echo Python 3.10 oder neuer fehlt. Ich installiere es jetzt.
winget install -e --id Python.Python.3.13
echo.
echo Schliesse dieses Fenster und starte 1_installieren.bat noch einmal.
pause
exit /b 1

:failed
echo.
echo Es gab einen Fehler. Kopiere den Text oben und schicke ihn Claude.
pause
exit /b 1
