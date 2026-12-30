@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "config.json" goto missing
start "Jarvis" /min cmd /c "".venv\Scripts\python.exe" server.py --fenster || pause"
exit /b 0

:missing
echo Bitte zuerst 1_installieren.bat ausfuehren.
pause
exit /b 1
