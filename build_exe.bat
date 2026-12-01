@echo off
title PC Agent - build a single .exe
cd /d "%~dp0"
echo ============================================
echo   Building pc-agent.exe (one file)
echo ============================================
echo.

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail

python -m PyInstaller --noconfirm --clean ^
  --onefile ^
  --windowed ^
  --name pc-agent ^
  --collect-all pystray ^
  --hidden-import PIL._tkinter_finder ^
  --add-data "pc_agent;pc_agent" ^
  main.py
if errorlevel 1 goto fail

echo.
echo Done: dist\pc-agent.exe
echo.
echo Note: the exe still needs Playwright's Chromium for the browser tools.
echo Run once:  python -m playwright install chromium
echo (or install Google Chrome and keep "browser_channel": "chrome").
pause
exit /b 0

:fail
echo.
echo Build fail holo. Python 3.11+ ar pyinstaller check koro.
pause
exit /b 1
