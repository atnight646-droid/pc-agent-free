@echo off
rem Sakha one-click install (batch fallback for the PowerShell script)
title Sakha - install
echo ============================================
echo   Sakha - one-click install
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [X] Python pai ni. Microsoft Store theke Python 3.12 install koro.
  start ms-windows-store://search/?query=Python%%203.12
  pause
  exit /b 1
)

set TARGET=%LOCALAPPDATA%\Sakha
set ZIP=%TEMP%\sakha.zip
set URL=https://github.com/atnight646-droid/pc-agent-free/archive/refs/heads/main.zip

echo [1/4] Download hocche...
powershell -NoProfile -Command "Invoke-WebRequest -Uri '%URL%' -OutFile '%ZIP%' -UseBasicParsing"
if errorlevel 1 ( echo [X] Download fail & pause & exit /b 1 )

echo [2/4] Extract hocche...
if exist "%TARGET%-old" rmdir /s /q "%TARGET%-old" 2>nul
if exist "%TARGET%" move "%TARGET%" "%TARGET%-old" >nul 2>nul
powershell -NoProfile -Command "Expand-Archive -Path '%ZIP%' -DestinationPath '%TEMP%\sakha-x' -Force; Get-ChildItem '%TEMP%\sakha-x' -Directory | Select-Object -First 1 | Copy-Item -Destination '%TARGET%' -Recurse -Force"
if errorlevel 1 ( echo [X] Extract fail & pause & exit /b 1 )

echo [3/4] Packages install hocche...
cd /d "%TARGET%"
python -m pip install --upgrade pip --quiet
python -m pip install --quiet .
python -m playwright install chromium

echo [4/4] Shortcut banachchi...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Sakha.lnk'); $s.TargetPath='python'; $s.Arguments='-m sakha'; $s.WorkingDirectory='%TARGET%'; $s.Save()"

echo.
echo Done. Sakha cholche...
start "" python -m sakha
pause
