@echo off
title PC Agent
cd /d "%~dp0"
python main.py
if errorlevel 1 pause
