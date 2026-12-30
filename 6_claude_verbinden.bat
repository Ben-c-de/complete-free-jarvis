@echo off
cd /d "%~dp0"
title Jarvis mit Claude verbinden
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "config.json" goto missing
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
".venv\Scripts\python.exe" -c "import openpyxl" >nul 2>&1 || ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
where claude >nul 2>&1 && goto connect
echo Ich lade Claude Code von claude.ai, das dauert ein bis zwei Minuten...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
where claude >nul 2>&1 || goto failed

:connect
".venv\Scripts\python.exe" einrichten.py --claude
pause
exit /b 0

:missing
echo Bitte zuerst 1_installieren.bat ausfuehren.
pause
exit /b 1

:failed
echo Claude Code liess sich nicht installieren. Kopiere den Text oben und schicke ihn Claude.
pause
exit /b 1
