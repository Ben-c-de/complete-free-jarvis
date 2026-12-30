@echo off
cd /d "%~dp0"
title Jarvis - besseres Modell
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "config.json" goto missing
where ollama >nul 2>&1 || goto noollama
echo Ich lade gemma4:e2b, das sind mehrere GB. Dein altes Modell bleibt erhalten.
ollama pull gemma4:e2b
if errorlevel 1 goto failed
".venv\Scripts\python.exe" einrichten.py --modell gemma4:e2b
echo Schliesse Jarvis und starte ihn neu.
pause
exit /b 0

:missing
echo Bitte zuerst 1_installieren.bat ausfuehren.
pause
exit /b 1

:noollama
echo Ollama ist nicht installiert: https://ollama.com/download
pause
exit /b 1

:failed
echo Das Laden hat nicht geklappt. Ist Ollama aktuell und genug Speicher frei?
pause
exit /b 1
