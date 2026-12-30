@echo off
cd /d "%~dp0"
title Jarvis
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "config.json" goto missing
start "" /min cmd /c "timeout /t 5 /nobreak >nul & start chrome http://localhost:8340"
".venv\Scripts\python.exe" server.py
echo.
echo Jarvis wurde beendet.
pause
exit /b 0

:missing
echo Bitte zuerst 1_installieren.bat ausfuehren.
pause
exit /b 1
