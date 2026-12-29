@echo off
cd /d "%~dp0"
if exist "%~dp0GlowDeck.exe" (
    start "" "%~dp0GlowDeck.exe"
) else (
    start "" ".venv\Scripts\pythonw.exe" -W ignore "%~dp0control.py"
)
