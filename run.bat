@echo off
setlocal
cd /d "%~dp0"
title ASSYAREF.DEV ^| GITHUB RECON v2.0.0
chcp 65001 >nul

set "PY=python"
where py >nul 2>nul
if %errorlevel%==0 set "PY=py -3"

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail
)
if not exist ".venv\.deps-installed" (
    echo [*] Installing dependencies...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
    if errorlevel 1 goto :fail
    echo ok> ".venv\.deps-installed"
)
if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul

".venv\Scripts\python.exe" main.py %*
exit /b %errorlevel%

:fail
echo.
echo [x] Setup failed. Install Python 3.11+ from https://www.python.org and make sure it is on PATH.
echo     If pip reports a "Long Path" error, extract the project to a shorter folder such as C:\github-recon
pause
exit /b 1
