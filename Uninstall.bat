@echo off
title Project Companion - Uninstaller
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-ProjectCompanion.ps1" -Uninstall
echo.
pause
