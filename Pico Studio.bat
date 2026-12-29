@echo off
rem Double-click this to start Pico Studio on Windows. The first time, it sets itself up.
title Pico Studio
cd /d "%~dp0"
if exist ".venv\ready" goto start
if not exist "picostudio\app.py" (
    echo Unzip the whole folder first: right-click the zip file and choose Extract All.
    goto trouble
)
echo Looking for Python...

set PYTHON=
py -3 -c "" >nul 2>nul && set PYTHON=py -3
if not defined PYTHON python -c "" >nul 2>nul && set PYTHON=python
if not defined PYTHON (
    echo Pico Studio needs Python, which isn't on this computer yet.
    echo Get it from https://www.python.org/downloads/ and then open this file again.
    goto trouble
)
%PYTHON% pico-studio --set-up
if errorlevel 1 goto trouble

:start
start "" ".venv\Scripts\pythonw.exe" pico-studio
exit /b 0

:trouble
echo.
pause
exit /b 1
