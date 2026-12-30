@echo off
cd /d "%~dp0"
title Jarvis Klatschen
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "config.json" goto missing
".venv\Scripts\python.exe" scripts\clap-trigger.py
pause
exit /b

:missing
echo Bitte zuerst 1_installieren.bat ausfuehren.
pause
exit /b 1
