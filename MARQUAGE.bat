@echo off
rem Ouvre la fenetre de marquage. Vous pouvez aussi glisser des fichiers sur ce .bat.
start "" powershell -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0app\marquage.ps1" %*
