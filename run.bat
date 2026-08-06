@echo off
setlocal EnableExtensions EnableDelayedExpansion

chcp 65001 >nul 2>&1
title phone-test-assistant

cd /d "%~dp0" || (
    echo [ERROR] Cannot cd to: %~dp0
    goto fail
)

echo ========================================
echo   phone-test-assistant launcher
echo ========================================
echo Workdir: %CD%
echo.

rem --- read .python-version ---
set "EXPECTED_PY="
if exist ".python-version" (
    set /p EXPECTED_PY=<.python-version
    echo [INFO] Required Python: !EXPECTED_PY! from .python-version
) else (
    echo [WARN] .python-version not found, using pyenv local.
)
echo.

rem --- pyenv ---
where pyenv >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pyenv-win not found.
    echo Install pyenv-win, then run:
    echo   pyenv install 3.12.10
    echo   pyenv local 3.12.10
    echo   python -m pip install -r requirements.txt
    goto fail
)

echo [INFO] pyenv found.
for /f "delims=" %%i in ('pyenv version 2^>^&1') do echo [INFO] pyenv: %%i
echo.

rem --- ffmpeg (optional) ---
if exist "D:\ffmpeg\bin\ffmpeg.exe" (
    set "PATH=!PATH!;D:\ffmpeg\bin"
    echo [INFO] ffmpeg found: D:\ffmpeg\bin\ffmpeg.exe
) else (
    echo [INFO] ffmpeg not found. Video will use direct playback.
    echo       Install: winget install --id Gyan.FFmpeg
)
echo.

rem --- resolve python ---
set "PYTHON="
for /f "delims=" %%i in ('pyenv which python 2^>^&1') do set "PYTHON=%%i"

if not defined PYTHON (
    echo [ERROR] pyenv cannot resolve python.
    goto fail
)

if not exist "!PYTHON!" (
    echo [ERROR] Python not found: !PYTHON!
    echo Run: pyenv install !EXPECTED_PY!
    goto fail
)

echo [INFO] Python: !PYTHON!

rem --- version check ---
set "ACTUAL_PY="
for /f "tokens=2" %%v in ('"!PYTHON!" --version 2^>^&1') do set "ACTUAL_PY=%%v"
echo [INFO] Version: !ACTUAL_PY!

if defined EXPECTED_PY (
    if /i not "!ACTUAL_PY!"=="!EXPECTED_PY!" (
        echo [ERROR] Version mismatch. Need !EXPECTED_PY!, got !ACTUAL_PY!
        echo Run: pyenv local !EXPECTED_PY!
        goto fail
    )
)
echo.

rem --- dependencies ---
echo [INFO] Checking dependencies...
"!PYTHON!" -c "import PySide6; print('[INFO] PySide6', PySide6.__version__)" 2>nul
if errorlevel 1 (
    echo [ERROR] PySide6 missing.
    echo Run: pyenv exec python -m pip install -r requirements.txt
    goto fail
)

"!PYTHON!" -c "import pymobiledevice3; print('[INFO] pymobiledevice3 OK')" 2>nul
if errorlevel 1 (
    echo [ERROR] pymobiledevice3 missing.
    echo Run: pyenv exec python -m pip install -r requirements.txt
    goto fail
)
echo.

rem --- launch ---
echo [INFO] Starting main.py ...
echo ----------------------------------------
"!PYTHON!" main.py
set "EXIT_CODE=!ERRORLEVEL!"

if not "!EXIT_CODE!"=="0" (
    echo ----------------------------------------
    echo [ERROR] Exit code: !EXIT_CODE!
    goto fail
)

echo ----------------------------------------
echo [INFO] Exited normally.
pause
exit /b 0

:fail
echo.
echo ========================================
echo   Launch failed. See messages above.
echo   Guide: docs\setup.md
echo ========================================
pause
exit /b 1
