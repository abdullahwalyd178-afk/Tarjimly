@echo off
REM ============================================================
REM  Tarjimly — Install-And-Run
REM  Checks Python, creates a virtual environment, installs the
REM  Python dependencies, checks Tesseract OCR (installs it with
REM  winget if possible), makes sure the Arabic OCR data file
REM  exists, then runs the app.
REM ============================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo  ================= Tarjimly — Setup =================
echo.

REM --- 1. Check Python -------------------------------------------------
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on PATH.
    echo Please install Python 3.10 or newer from https://www.python.org/downloads/
    echo IMPORTANT: tick "Add python.exe to PATH" during installation,
    echo then run this file again.
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] Python %PYVER% found.

REM --- 2. Virtual environment ------------------------------------------
if not exist ".venv\Scripts\activate.bat" (
    echo [..] Creating virtual environment (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
)
call .venv\Scripts\activate.bat

REM --- 3. Python dependencies ------------------------------------------
echo [..] Installing Python dependencies (this may take a minute)...
python -m pip install --upgrade pip >nul 2>nul
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install the Python dependencies.
    echo Check your internet connection and run this file again.
    pause
    exit /b 1
)
echo [OK] Python dependencies installed.

REM --- 4. Tesseract OCR -------------------------------------------------
where tesseract >nul 2>nul
if not errorlevel 1 goto :tesseract_ok
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
    set "PATH=C:\Program Files\Tesseract-OCR;%PATH%"
    goto :tesseract_ok
)

echo [..] Tesseract OCR not found. Trying to install it with winget...
where winget >nul 2>nul
if errorlevel 1 (
    echo [WARN] winget is not available on this system.
    goto :tesseract_manual
)
winget install --id UB-Mannheim.TesseractOCR -e --accept-source-agreements --accept-package-agreements
if errorlevel 1 (
    echo [WARN] winget install did not succeed.
    goto :tesseract_manual
)
REM winget installs to Program Files; pick it up for this session.
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
    set "PATH=C:\Program Files\Tesseract-OCR;%PATH%"
)
where tesseract >nul 2>nul
if errorlevel 1 (
    echo [WARN] Tesseract was installed but is still not on PATH.
    echo Close this window, open a NEW Command Prompt and run this file again.
    goto :tesseract_manual
)
goto :tesseract_ok

:tesseract_manual
echo.
echo ============================================================
echo  Tesseract OCR is required and could not be installed
echo  automatically. Please install it manually:
echo.
echo    1. Download the installer from:
echo       https://github.com/UB-Mannheim/tesseract/wiki
echo    2. During setup, tick "Additional language data" and
echo       make sure Arabic is selected (or install ara.traineddata
echo       later — see the README Troubleshooting section).
echo    3. Run this file again.
echo ============================================================
echo.
pause
exit /b 1

:tesseract_ok
for /f "tokens=*" %%v in ('tesseract --version 2^>^&1') do (
    echo [OK] %%v
    goto :tesseract_version_done
)
:tesseract_version_done

REM --- 5. Arabic language data (ara.traineddata) ------------------------
REM Find the tessdata folder: next to tesseract.exe, or via --list-langs.
set TESSDATA=
for /f "tokens=*" %%p in ('where tesseract') do set TESSDIR=%%~dpp
if exist "%TESSDIR%tessdata\eng.traineddata" set TESSDATA=%TESSDIR%tessdata
if not defined TESSDATA (
    if exist "C:\Program Files\Tesseract-OCR\tessdata\eng.traineddata" (
        set TESSDATA=C:\Program Files\Tesseract-OCR\tessdata
    )
)
if not defined TESSDATA (
    echo [WARN] Could not locate the tessdata folder, skipping Arabic data check.
    goto :run_app
)
if exist "%TESSDATA%\ara.traineddata" (
    echo [OK] Arabic OCR data (ara.traineddata) found.
    goto :run_app
)
echo [..] Arabic OCR data missing — downloading ara.traineddata...
echo      (This writes into Program Files; if the download fails,
echo       run this file as Administrator and try again.)
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'https://github.com/tesseract-ocr/tessdata/raw/main/ara.traineddata' -OutFile '%TESSDATA%\ara.traineddata' -UseBasicParsing; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo [WARN] Could not download ara.traineddata automatically.
    echo Arabic text may not be recognised until you copy ara.traineddata
    echo from https://github.com/tesseract-ocr/tessdata into:
    echo   %TESSDATA%
) else (
    echo [OK] Arabic OCR data installed.
)

:run_app
echo.
echo  ================= Starting Tarjimly =================
echo  Shortcuts:  Ctrl+Alt+T  translate a screen region
echo              Ctrl+Alt+S  translate selected text
echo  Keep this window open while Tarjimly runs.
echo.
python main.py
if errorlevel 1 (
    echo.
    echo [ERROR] Tarjimly exited with an error. See the message above.
    pause
    exit /b 1
)
endlocal
