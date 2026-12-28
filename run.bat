@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem Pick a Python that already has the dependencies; otherwise pip install -r requirements.txt
set "PY_EXE="
set "PY_ARGS="
set "FALLBACK_EXE="
set "FALLBACK_ARGS="

rem Order: project venv -> python on PATH -> py launcher -> WorkBuddy runtime -> common install dirs
if exist ".venv\Scripts\python.exe" call :probe ".venv\Scripts\python.exe" ""
call :probe "python" ""
call :probe "py" "-3"
for /d %%D in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do if exist "%%~D\python.exe" call :probe "%%~D\python.exe" ""
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%~D\python.exe" call :probe "%%~D\python.exe" ""
for /d %%D in ("%ProgramFiles%\Python3*") do if exist "%%~D\python.exe" call :probe "%%~D\python.exe" ""
for /d %%D in ("C:\Python3*") do if exist "%%~D\python.exe" call :probe "%%~D\python.exe" ""

if defined PY_EXE goto run

rem Python found but dependencies missing: install requirements.txt first
if not defined FALLBACK_EXE (
    echo [ERROR] Python not found.
    echo Searched: .venv, PATH, py launcher, WorkBuddy runtime, standard install folders.
    echo Install Python 3.10 or newer and tick "Add Python to PATH" during setup.
    goto done
)

set "PY_EXE=%FALLBACK_EXE%"
set "PY_ARGS=%FALLBACK_ARGS%"
echo Using Python: %PY_EXE% %PY_ARGS%
echo [INFO] Dependencies missing for this Python; installing requirements.txt ...
"%PY_EXE%" %PY_ARGS% -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Dependency install failed. Check the network and retry, or run manually:
    echo         "%PY_EXE%" %PY_ARGS% -m pip install -r requirements.txt
    goto done
)
"%PY_EXE%" %PY_ARGS% -c "import uvicorn, fastapi, jinja2, PIL, mutagen, httpx, pydantic, multipart, imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] Dependencies installed but still cannot be imported; run the pip command above manually.
    goto done
)
goto run

:probe
rem %1 = interpreter, %2 = extra args (for example -3 for the py launcher)
if defined PY_EXE goto :eof
"%~1" %~2 -c "import sys" >nul 2>nul
if errorlevel 1 goto :eof
rem Remember the first runnable Python for the auto-install fallback
if not defined FALLBACK_EXE (
    set "FALLBACK_EXE=%~1"
    set "FALLBACK_ARGS=%~2"
)
rem Select it only when every dependency imports
"%~1" %~2 -c "import uvicorn, fastapi, jinja2, PIL, mutagen, httpx, pydantic, multipart, imageio_ffmpeg" >nul 2>nul
if not errorlevel 1 (
    set "PY_EXE=%~1"
    set "PY_ARGS=%~2"
)
goto :eof

:run
echo Using Python: %PY_EXE% %PY_ARGS%
"%PY_EXE%" %PY_ARGS% run.py %*
goto done

:done
pause
