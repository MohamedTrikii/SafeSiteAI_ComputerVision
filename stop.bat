@echo off
rem SafeSiteAI: stops the light mode and the Docker stack. See scripts\stop.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop.ps1"
pause
