@echo off
title Project Companion - Installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-ProjectCompanion.ps1" %*
echo.
pause
