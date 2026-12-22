@echo off
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 goto nopython

python run.py %*
goto done

:nopython
echo [ERROR] Python not found.
echo Install Python 3.10 or newer and tick "Add Python to PATH" during setup.

:done
pause
