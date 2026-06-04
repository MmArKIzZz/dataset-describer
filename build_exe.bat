@echo off
REM One-click build of dataset-describer.exe on Windows.
REM Requires Python 3.10+ (python.org, tick "Add Python to PATH").
cd /d "%~dp0"

echo ============================================================
echo   Building dataset-describer.exe
echo ============================================================
echo.

echo [0/4] Looking for Python...
set "PY="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    python --version >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"

if not defined PY (
    echo.
    echo [ERROR] Python not found on this computer.
    echo Install Python 3.10+ from https://www.python.org/downloads/
    echo and tick "Add Python to PATH" during installation, then re-run.
    echo.
    pause
    exit /b 1
)
echo       Using: %PY%
echo.

echo [1/4] Creating virtual environment...
%PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)

echo [2/4] Installing dependencies (may take a few minutes)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Could not install dependencies. Check your internet.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 (
    echo [ERROR] Could not install PyInstaller.
    pause
    exit /b 1
)

echo [3/4] Building executable...
".venv\Scripts\python.exe" build_exe.py
if errorlevel 1 (
    echo [ERROR] Build failed. See messages above.
    pause
    exit /b 1
)

echo [4/4] Checking result...
if exist "dist\dataset-describer.exe" (
    echo.
    echo ============================================================
    echo   DONE. Executable created:
    echo   %CD%\dist\dataset-describer.exe
    echo   Double-click it to launch ^(a browser tab will open^).
    echo ============================================================
) else (
    echo.
    echo [ERROR] dist\dataset-describer.exe was not created.
    echo Scroll up and look for lines containing "Error".
)
echo.
pause
