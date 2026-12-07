@echo off
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
if exist "%LOCALAPPDATA%\Python_Capstone\venv\Scripts\python.exe" (
  "%LOCALAPPDATA%\Python_Capstone\venv\Scripts\python.exe" main.py
) else (
  python main.py
)
if errorlevel 1 pause
