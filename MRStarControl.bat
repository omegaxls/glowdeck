@echo off
cd /d "%~dp0"
if exist "%~dp0MRStarControl.exe" (
    start "" "%~dp0MRStarControl.exe"
) else (
    start "" ".venv\Scripts\pythonw.exe" -W ignore "%~dp0control.py"
)
