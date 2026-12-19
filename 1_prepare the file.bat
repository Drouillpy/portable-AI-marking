@echo off
title Preparation du kit de marquage IA / AI marking kit setup
echo Preparation du kit (Internet requis, environ 1,2 Go, 10 a 30 minutes)...
echo Preparing the kit (Internet required, about 1.2 GB, 10 to 30 minutes)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\preparer.ps1"
echo.
pause
