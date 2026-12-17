@echo off
cd /d "%~dp0\.."
python desktop\aria_desktop\main.py
if errorlevel 1 pause
