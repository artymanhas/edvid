@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" "helpers\soundza_audio.py" connect
if errorlevel 1 pause
