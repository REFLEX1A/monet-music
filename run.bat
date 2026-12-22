@echo off
cd /d "%~dp0"

set "PY_EXE="
set "PY_ARGS="

rem 1) python on PATH (must actually run, skip Windows Store stubs)
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_EXE=python"
if defined PY_EXE goto run

rem 2) py launcher
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_EXE=py"
if defined PY_EXE set "PY_ARGS=-3"
if defined PY_EXE goto run

rem 3) project venv
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"
if defined PY_EXE goto run

rem 4) WorkBuddy bundled Python
for /d %%D in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do if not defined PY_EXE if exist "%%~D\python.exe" set "PY_EXE=%%~D\python.exe"
if defined PY_EXE goto run

rem 5) common install locations
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if not defined PY_EXE if exist "%%~D\python.exe" set "PY_EXE=%%~D\python.exe"
if defined PY_EXE goto run
for /d %%D in ("%ProgramFiles%\Python3*") do if not defined PY_EXE if exist "%%~D\python.exe" set "PY_EXE=%%~D\python.exe"
if defined PY_EXE goto run
for /d %%D in ("C:/Python3*") do if not defined PY_EXE if exist "%%~D\python.exe" set "PY_EXE=%%~D\python.exe"
if defined PY_EXE goto run

echo [ERROR] Python not found.
echo Searched: PATH, py launcher, .venv, WorkBuddy runtime, standard install folders.
echo Install Python 3.10 or newer and tick "Add Python to PATH" during setup.
goto done

:run
echo Using Python: %PY_EXE% %PY_ARGS%
"%PY_EXE%" %PY_ARGS% run.py %*
goto done

:done
pause
