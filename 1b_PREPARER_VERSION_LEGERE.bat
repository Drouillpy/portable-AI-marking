@echo off
title Preparation du kit de marquage IA (version legere)
echo Version legere : IPTC + C2PA sans filigrane TrustMark (environ 100 Mo)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\preparer.ps1" -SansFiligrane
echo.
pause
