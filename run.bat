@echo off
REM Launch the Daily Activity Tracker (no console window via pythonw).
cd /d "%~dp0"
start "" pythonw app.py
