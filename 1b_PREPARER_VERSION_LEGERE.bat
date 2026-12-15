@echo off
title Preparation du kit de marquage IA (version legere) / AI marking kit setup (light)
echo Version legere : IPTC + C2PA sans filigrane TrustMark (environ 100 Mo)...
echo Light version: IPTC + C2PA without TrustMark watermark (about 100 MB)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\preparer.ps1" -SansFiligrane
echo.
pause
