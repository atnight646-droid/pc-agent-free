@echo off
title Sakha - publish to GitHub
cd /d "%~dp0"
python publish.py %1
pause
