@echo off
"%~dp0.venv\Scripts\python.exe" "%~dp0helpers\open_editor.py"
if errorlevel 1 pause
