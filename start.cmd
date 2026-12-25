@echo off
cd /d "%~dp0"
echo http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn backend.main:app --port 8000
if errorlevel 1 pause
