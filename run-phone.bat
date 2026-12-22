@echo off
rem Same as run.bat --lan: allow phones on the same Wi-Fi to open this app.
cd /d "%~dp0"
call run.bat --lan %*
