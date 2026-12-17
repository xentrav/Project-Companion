@echo off
title Project Companion - Verify files
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Verify-ProjectCompanion.ps1"
echo.
pause
