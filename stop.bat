@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ambience.pid goto son
set /p PID=<ambience.pid
if not "%PID%"=="" taskkill /PID %PID% /T /F >nul 2>&1
del /q ambience.pid >nul 2>&1
:son
if /i not "%~1"=="sessiz" (
  echo GlowDeck ambiyansi durduruldu.
  timeout /t 2 >nul
)
