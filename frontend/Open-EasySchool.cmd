@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Frontend.ps1"
if errorlevel 1 exit /b 1
start "" "http://127.0.0.1:5173/"
