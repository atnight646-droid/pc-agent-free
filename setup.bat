@echo off
title PC Agent - setup
echo ============================================
echo   PC Agent setup (ekbar-i chalate hobe)
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [X] Python pai ni. https://python.org theke Python 3.11+ install koro
  echo     install er somoy "Add python.exe to PATH" tick koro.
  pause
  exit /b 1
)

echo [1/3] Python packages install hocche...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo [X] pip install fail holo.
  pause
  exit /b 1
)

echo.
echo [2/3] Playwright Chromium download hocche (~150 MB, ektu somoy lagbe)...
python -m playwright install chromium

echo.
echo [3/3] Sesh. Ekhon run.bat double-click koro.
echo     Prothom bar Settings khulbe - sekhane tomar Gemini API key dao
echo     (free key: https://aistudio.google.com/apikey).
pause
