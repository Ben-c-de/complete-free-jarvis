@echo off
cd /d "%~dp0"
title Jarvis aktualisieren
if not exist ".venv\Scripts\python.exe" (echo Bitte zuerst 1_installieren.bat ausfuehren. & pause & exit /b 1)
".venv\Scripts\python.exe" aktualisieren.py & pause & exit /b
