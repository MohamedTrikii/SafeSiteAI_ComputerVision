@echo off
rem SafeSiteAI: start.bat (light, no Docker) or start.bat docker (full stack). See scripts\start.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
pause
