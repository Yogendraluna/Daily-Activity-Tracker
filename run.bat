@echo off
REM Launch the Daily Activity Tracker (no console window via pythonw).
REM
REM `pythonw` is resolved through PATH, and on a machine with more than one
REM Python that can easily land on an install with none of the dependencies.
REM pythonw also has no console, so that failure is completely silent - the
REM window flashes and nothing happens. Hence the explicit check below: pick an
REM interpreter that can actually import the app, and if none can, say so.
setlocal
cd /d "%~dp0"

set "PYW="

REM 1. Explicit override, for a machine with an unusual layout.
if defined AI_TODO_PYTHON call :try "%AI_TODO_PYTHON%"

REM 2. Whatever PATH offers, in order.
if not defined PYW (
    for /f "delims=" %%I in ('where pythonw 2^>nul') do (
        if not defined PYW call :try "%%I"
    )
)

REM 3. Common install roots, in case PATH has nothing usable.
if not defined PYW (
    for %%R in (
        "%USERPROFILE%\anaconda3"
        "%USERPROFILE%\miniconda3"
        "%ProgramData%\anaconda3"
        "%ProgramData%\miniconda3"
    ) do (
        if not defined PYW call :try "%%~R\pythonw.exe"
    )
)

if not defined PYW goto :nopython

start "" "%PYW%" app.py
exit /b 0


:try
REM %1 = candidate pythonw.exe. Ask its console twin whether the hard
REM dependencies import; pystray and uiautomation are optional (the app
REM degrades to headless / title-only tracking without them).
if not exist "%~1" exit /b
if not exist "%~dp1python.exe" exit /b
"%~dp1python.exe" -c "import flask, psutil, win32gui" >nul 2>&1
if errorlevel 1 exit /b
set "PYW=%~1"
exit /b


:nopython
echo(
echo   Daily Activity Tracker could not start.
echo(
echo   No Python found with the required packages (Flask, psutil, pywin32).
echo   Checked PATH and the usual Anaconda/Miniconda locations.
echo(
echo   Install them into the Python you want to use:
echo(
echo       python -m pip install -r requirements.txt
echo(
echo   Or point the launcher at a specific interpreter:
echo(
echo       set AI_TODO_PYTHON=C:\path\to\pythonw.exe
echo(
pause
exit /b 1
