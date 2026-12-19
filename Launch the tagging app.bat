@echo off
rem Ouvre la fenetre de marquage. Vous pouvez aussi glisser des fichiers sur ce .bat.
rem Opens the marking window. You can also drop files onto this .bat.
start "" powershell -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0app\marquage.ps1" %*
