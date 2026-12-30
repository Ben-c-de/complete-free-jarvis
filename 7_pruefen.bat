@echo off
cd /d "%~dp0"
title Jarvis pruefen
if not exist ".venv\Scripts\python.exe" (echo Bitte zuerst 1_installieren.bat ausfuehren. & pause & exit /b 1)
".venv\Scripts\python.exe" pruefen.py
pause
